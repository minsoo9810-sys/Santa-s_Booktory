"""React가 요청하는 독서록·삽화·선물·선반 API의 진입점입니다.

urls.py가 주소를 이 파일의 함수에 연결합니다. 뷰는 소유권과 입력을 확인하고,
models.py로 DB를 읽거나 쓴 뒤 serializers.py가 만든 데이터를 응답으로 보냅니다.
삽화의 흐름은 logs → illustration → illustration_image이며, 좌표 검증은 draw_gift에서 합니다.
"""

import json # JSON 문자열을 Python 데이터로 변환하는 라이브러리
import logging
from datetime import timedelta
from io import BytesIO
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import authenticate, login, logout # authenticate : 아이디와 비밀번호 확인
from django.contrib.auth.hashers import make_password # 비밀번호 해시 생성 
from django.contrib.auth.password_validation import validate_password   # 비밀번호가 Django의 보안 조건을 충족하는지 검사
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http import FileResponse, Http404   # FileResponse : 파일을 HTTP 응답으로 전달
from django.middleware.csrf import get_token   # CSRF 토큰 생성 및 조회
from django.shortcuts import get_object_or_404
from django.utils import timezone
# Pillow 라이브러리
# AI로 생성한 이미지 파일을 열고 변환할 때 사용
from PIL import Image
from rest_framework.decorators import api_view      # 특정 HTTP 메서드를 처리하는 DRF API 함수로 지정
from rest_framework.response import Response        # 프론트엔드에 API 응답을 전달하는 DRF 클래스

from .image_generation import image_api_key     #이미지 파일 연결
from .models import Book, Gift, Illustration, Message, ReadingLog, User, Wishlist  # 프로젝트의 7개 데이터베이스 모델

from .santa_segmentation import bounds, contains, detect_santa
from .serializers import (
    BookSerializer, Credentials, GenerateInput, GiftRedrawInput, HitInput, LogInput,
    gift_data, log_data,
)

logger = logging.getLogger(__name__)
# 외부 이미지 요청 중 서버가 꺼지면 pending만 남을 수 있어, 조회 시 정리할 시간을 둡니다.
ILLUSTRATION_TIMEOUT = timedelta(minutes=10)


def actor(request, create=False):
    """로그인 계정을 반환하고, 이전 API를 쓰는 게스트는 세션별 계정으로 매핑합니다."""

    #    create=True:
    #    필요한 경우 게스트 계정을 새로 생성

    #create=False:
    #    기존 게스트 계정만 조회

    if request.user.is_authenticated:
        return request.user
    token = request.session.get("guest_identity")     # 게스트 계정을 생성할 수 있는 요청인지 확인

    if create:
        # or의 왼쪽 값이 있으면 그대로 쓰고, 없을 때만 UUID를 생성합니다.
        token = token or uuid4().hex
        request.session["guest_identity"] = token
        # get_or_create는 (행, 지금 만들었는지)를 반환합니다. '_'는 이 함수에서 쓰지 않을 값입니다.
        user, _ = User.objects.get_or_create(
            username=f"guest-{token}", defaults={"password": make_password(None)},
        )
        return user
    return User.objects.filter(username=f"guest-{token}").first() if token else None


def owned_log(request, log_id):# 4. owned_log() : 독서록 소유권 검사
#    현재 사용자가 소유한 독서록인지 검사합니다.
    """URL의 ID와 요청자의 소유권을 한 번에 검사합니다."""
    # select_related는 삽화와 선물을 JOIN으로 읽어 뒤의 응답 변환에서 반복 조회를 줄입니다.
    # pk는 모델의 기본 키입니다. pk와 user를 같이 넣어 주소의 ID만 알아도 남의 로그는 읽을 수 없게 합니다.
    return get_object_or_404(
        ReadingLog.objects.select_related("illustration", "gift__book", "gift__message"),
        pk=log_id, user=actor(request),
    )


@api_view(["GET", "POST", "DELETE"])
def session(request):
    """브라우저 세션을 조회하거나 로그인·회원가입·로그아웃을 처리합니다."""
    # 위의 @api_view는 허용하는 HTTP 메서드를 지정합니다. request.data에는 DRF가 해석한 JSON이 들어옵니다.
    if request.method == "DELETE":
        # 로그아웃하기 전에 기존 게스트 식별 번호 보관
        guest_identity = request.session.get("guest_identity")
        logout(request)
        # 기존 게스트 식별 번호가 있었다면 복구
        #
        # 로그인하기 전에 사용하던 게스트 계정과
        # 연결될 수 있도록 식별 정보를 유지
        if guest_identity:
            request.session["guest_identity"] = guest_identity
    # 브라우저 세션에 게스트 식별 번호가 없다면
    # 새로운 UUID 생성 후 세션에 저장
    #
    # 최초 서비스 접속 시에도 실행될 수 있음
    if not request.session.get("guest_identity"):
        request.session["guest_identity"] = uuid4().hex


    if request.method == "POST":
        credentials = Credentials(data=request.data)
        # 유효하지 않을 때 DRF가 400 응답을 만듭니다. 그 뒤에는 확인된 필드만 validated_data에서 꺼냅니다.
        credentials.is_valid(raise_exception=True)
        data = credentials.validated_data
        if request.data.get("action") == "register":
            if data["username"].startswith("guest-"):
                return Response({"detail": "다른 아이디를 사용해 주세요."}, status=400)
            user = User(username=data["username"])
            try:
                validate_password(data["password"], user)
                # set_password는 원문 대신 Django가 다시 검증할 수 있는 해시를 모델에 넣습니다.
                user.set_password(data["password"])
                user.save()
            except ValidationError as error:
                return Response({"detail": error.messages[0]}, status=400)
            except IntegrityError:
                return Response({"detail": "이미 사용 중인 아이디예요."}, status=409)
        else:
            # **data는 딕셔너리를 키워드 인자로 풉니다. username=..., password=...를 건네는 것과 같습니다.
            user = authenticate(request, **data)
            if user is None:
                return Response({"detail": "아이디와 비밀번호를 확인해 주세요."}, status=401)
        # Django의 login()은 세션에 사용자 ID를 넣고, 다음 응답부터 세션 쿠키를 사용하게 합니다.
        login(request, user)
    return Response({
        "mode": settings.SANTA_MODE,
        "username": request.user.username if request.user.is_authenticated else None,
        "csrf": get_token(request),  # 초기 GET과 로그인 응답에서 받은 토큰을 React가 다음 쓰기 요청에 사용합니다.
    })


@api_view(["GET", "POST"])
def logs(request):
    """내 독서록을 조회하거나, 요청 UUID를 기준으로 독서록과 삽화 행을 한 번 생성합니다."""
    if request.method == "GET":
        entries = ReadingLog.objects.filter(user=actor(request)).select_related(
            "illustration", "gift__book", "gift__message",
        )
        # 리스트 컴프리헨션으로 QuerySet의 각 모델을 JSON 응답용 딕셔너리로 변환합니다.
        return Response([log_data(entry) for entry in entries])

    serializer = LogInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = actor(request, create=True)
    data = dict(serializer.validated_data)
    # pop은 값을 반환하며 원래 키를 지웁니다. request_id는 조회 조건이고 다른 값은 새 행의 defaults입니다.
    request_id = data.pop("request_id")
    # atomic 블록은 안의 쓰기가 모두 성공했을 때 반영합니다. 동시에 두 번 보내도 유저+UUID는 고유합니다.
    with transaction.atomic():
        entry, created = ReadingLog.objects.get_or_create(user=user, request_id=request_id, defaults=data)
        if created:
            Illustration.objects.create(reading_log=entry, mode=settings.SANTA_MODE)
    return Response(log_data(entry), status=201 if created else 200)


# ├── AI 삽화 관리
# │   ├── expire_if_stale() = 서버 중단 전 그림보존
# │   ├── generate_live() = yoloE를 통해 삽화 채우기
# │   ├── generate_demo() = 데모버전 확인
# │   ├── illustration() = 삽화 생성, 재생성 등
# │   └── illustration_image() #삽화 이미지 제공(소유권 확인하고 이미지를 반환함)

def expire_if_stale(item):
    """서버가 중단되어 오래된 작업을 정리하고 요청 전까지 있던 그림을 보존합니다."""
    if item.status == Illustration.Status.PENDING and item.started_at:
        if timezone.now() - item.started_at > ILLUSTRATION_TIMEOUT:
            Illustration.objects.filter(
                pk=item.pk, status=Illustration.Status.PENDING, revision=item.revision,
            ).update(
                status=Illustration.Status.DONE if item.image else Illustration.Status.FAILED,
                issue="interrupted",
            )
            # QuerySet.update()는 현재 파이썬 객체에 값을 채우지 않으므로 다시 DB에서 읽습니다.
            item.refresh_from_db()


@api_view(["GET"])
def log_detail(request, log_id):
    """화면에서 독서록 한 편과 생성 진행 상태를 다시 조회할 때 사용합니다."""
    entry = owned_log(request, log_id)
    expire_if_stale(entry.illustration)
    return Response(log_data(entry))


def generate_live(item, entry):
    """GMS에서 그림을 받고 YOLO‑E 좌표를 구해 메모리의 삽화 레코드에 채웁니다."""
    from openai import (
        APIConnectionError, APIStatusError, AuthenticationError, BadRequestError,
        NotFoundError, PermissionDeniedError, RateLimitError,
    )

    from .image_generation import MissingImageKey, build_prompt, generate_illustration

    item.prompt = build_prompt(entry)
    try:
        image_bytes = generate_illustration(item.prompt)
        # BytesIO는 메모리의 바이트를 파일처럼 읽게 합니다. RGB 사본은 with가 이미지를 닫은 뒤에도 남습니다.
        with Image.open(BytesIO(image_bytes)) as image:
            rgb = image.convert("RGB")
    except MissingImageKey:
        item.issue = "missing_key"
        return
    except (AuthenticationError, PermissionDeniedError) as error:
        item.issue = "image_authentication" if isinstance(error, AuthenticationError) else "image_permission"
        logger.warning(
            "GMS Images access failed: HTTP %s, code=%s, request_id=%s",
            error.status_code, error.code, error.request_id,
        )
        return
    except RateLimitError as error:
        logger.warning("GMS Images rate limit: code=%s, request_id=%s", error.code, error.request_id)
        item.issue = "image_limit"
        return
    except (BadRequestError, NotFoundError) as error:
        logger.warning(
            "GMS Images request rejected: HTTP %s, code=%s, request_id=%s",
            error.status_code, error.code, error.request_id,
        )
        item.issue = "image_request"
        return
    except APIConnectionError:
        logger.warning("GMS Images connection failed")
        item.issue = "image_connection"
        return
    except APIStatusError as error:
        logger.warning("GMS Images failed: HTTP %s, request_id=%s", error.status_code, error.request_id)
        item.issue = "image_failed"
        return

    # save=False는 파일만 먼저 저장합니다. DB 반영은 현재 요청이 생성권을 갖고 있는지 확인한 뒤 합니다.
    item.image.save(f"{uuid4().hex}.png", ContentFile(image_bytes), save=False)
    # 새 그림을 분석하기 전에 이전 버전의 윤곽을 비웁니다. 기존 좌표는 새 그림에 쓰면 맞지 않습니다.
    item.santa_polygon = None
    item.santa_bbox = None
    try:
        # 후보가 없으면 detect_santa는 빈 배열을 돌려줍니다. DB에는 없는 좌표를 null로 통일합니다.
        item.santa_polygon = detect_santa(rgb) or None
        if item.santa_polygon:
            item.santa_bbox = bounds(item.santa_polygon)
        else:
            item.issue = "santa_missed"
    except Exception:
        logger.exception("YOLOE segmentation failed")
        item.issue = "segmentation_failed"
    # DONE에는 그림이 있는 상태를 담습니다. 산타 탐지 실패는 issue로 따로 남겨 그림은 열 수 있습니다.
    item.status = Illustration.Status.DONE


def generate_demo(item):
    """개발 모드에서 함께 배포한 삽화와 좌표를 읽어 동일한 화면 흐름을 체험하게 합니다."""
    # 데모에서도 다시 받기 동작을 볼 수 있도록 그림·좌표 세트 두 개를 번갈아 사용합니다.
    variant = "hero" if item.image and item.prompt != "demo:hero" else "sample"
    sample = settings.SHARED_DIR / "public" / "art" / f"{variant}.webp"
    mask_path = settings.SHARED_DIR / f"{variant}-mask.json"
    # pathlib의 / 연산자는 경로 조각을 잇습니다. prompt의 접두사는 방금 보여 준 샘플을 기억하는 데 씁니다.
    item.prompt = f"demo:{variant}"
    item.santa_polygon = json.loads(mask_path.read_text(encoding="utf-8"))
    item.santa_bbox = bounds(item.santa_polygon)
    item.image.save(f"{uuid4().hex}.webp", ContentFile(sample.read_bytes()), save=False)
    item.status = Illustration.Status.DONE


@api_view(["POST"])
def illustration(request, log_id):
    """같은 독서록에 삽화를 처음 만들거나 새 버전으로 교체합니다."""
    entry = owned_log(request, log_id)
    item = entry.illustration
    expire_if_stale(item)
    form = GenerateInput(data=request.data)
    form.is_valid(raise_exception=True)
    options = form.validated_data
    # and는 왼쪽 조건이 거짓이면 오른쪽을 보지 않습니다. revision은 regenerate가 참일 때 필수입니다.
    retry = item.can_retry and options["retry"]
    regenerate = item.can_regenerate and options["regenerate"] and options["revision"] == item.revision
    first_attempt = item.status == Illustration.Status.PENDING and item.started_at is None
    if not (retry or regenerate or first_attempt):
        # 202는 이 작업이 이미 진행 중이니 상세 주소에서 상태를 조회하라는 뜻입니다.
        return Response(log_data(entry), status=202 if item.status == Illustration.Status.PENDING else 200)
    if item.mode == "live" and not image_api_key():
        return Response({"detail": "프로젝트의 .env에 GMS_API_KEY를 입력한 뒤 Django를 다시 실행해 주세요."}, status=503)

    # revision은 생성 요청의 세대 번호입니다. UPDATE의 조건에서 상태와 함께 비교해 한 요청만 작업권을 얻습니다.
    # 시간이 오래 걸리는 GMS와 YOLO 호출에서는 DB 트랜잭션을 잡고 기다리지 않습니다.
    revision = item.revision + 1
    claimed = Illustration.objects.filter(
        pk=item.pk, status=item.status, revision=item.revision,
    ).update(status=Illustration.Status.PENDING, started_at=timezone.now(), revision=revision, issue="")
    if not claimed:
        item.refresh_from_db()
        return Response(log_data(entry), status=202 if item.status == Illustration.Status.PENDING else 200)

    previous_image = item.image.name
    # 우선 실패로 가정하고, 생성 함수에서 파일이 준비됐을 때만 DONE으로 바꿉니다.
    item.revision = revision
    item.status = Illustration.Status.FAILED
    item.issue = ""
    try:
        if item.mode == "live":
            generate_live(item, entry)
        else:
            generate_demo(item)
    except Exception:
        logger.exception("Illustration failed for log %s", log_id)
        item.issue = "image_failed"
    completed = item.status == Illustration.Status.DONE
    new_image = item.image.name if item.image.name != previous_image else None
    changes = {"issue": item.issue}
    if completed:
        changes.update(
            status=Illustration.Status.DONE, image=item.image.name, prompt=item.prompt,
            santa_polygon=item.santa_polygon, santa_bbox=item.santa_bbox,
        )
    else:
        # 새 그림 생성이 실패해도 이전 파일과 좌표는 그대로 열 수 있습니다.
        changes["status"] = Illustration.Status.DONE if previous_image else Illustration.Status.FAILED
    # -------------------수정 시작-------------------
    with transaction.atomic():
        updated = Illustration.objects.filter(
            pk=item.pk, status=Illustration.Status.PENDING, revision=revision,
        ).update(**changes)

        # 새 삽화가 정상적으로 저장된 경우에만 기존 가챠 결과를 초기화합니다.
        # 생성에 실패하거나 이전 버전 요청인 경우 기존 선물을 유지합니다.
        if updated and completed and new_image:
            Gift.objects.filter(reading_log_id=entry.pk).delete()
    # -------------------수정 끝---------------------
    # 같은 revision이 여전히 pending일 때만 적용합니다. 타임아웃 뒤에 도착한 구버전 결과를 막습니다.
    # 새 그림을 확정한 뒤에만 이전 파일을 정리합니다. 작업권을 잃은 요청은 자신이 만든 파일만 지웁니다.
    obsolete = previous_image if updated and completed else new_image
    if obsolete:
        try:
            item.image.storage.delete(obsolete)
        except OSError:
            logger.warning("Illustration file cleanup failed for log %s", log_id)
    # -------------------수정 시작-------------------
    # 기존 Gift가 삭제된 최신 DB 정보를 다시 조회합니다.
    entry = owned_log(request, log_id)
    return Response(log_data(entry))
    # -------------------수정 끝---------------------



@api_view(["GET"])
def illustration_image(request, log_id):
    """삽화 파일은 소유권을 확인한 다음 Django 응답으로 전달합니다."""
    item = owned_log(request, log_id).illustration
    if not item.image:
        raise Http404
    try:
        # rb는 파일을 바이너리로 읽습니다. FileResponse가 파일을 응답 스트림으로 전송하고 닫습니다.
        response = FileResponse(item.image.open("rb"))
    except FileNotFoundError as error:
        raise Http404 from error
    response["Cache-Control"] = "private, no-store"
    return response

# ├── 가챠 관리
# │   ├── draw_gift() = 최초 가챠를 실행시킴.. 산타클릭을 하고 좌표 검증 -> 도서나 메세지 랜덤 추출, --> DB저장까지
# │   └── redraw_gift() = 가챠를 다시 뽑도록, 버전확인 후 기존 도서를 제외한 랜덤 추출을 다시 실행 --> Gift갱신까지.

@api_view(["POST"])
@transaction.atomic
def draw_gift(request, log_id):
    """브라우저가 보낸 클릭 위치를 서버에서도 확인한 뒤 첫 추천을 저장합니다."""
    entry = owned_log(request, log_id)
    # OneToOne의 역방향 속성은 없을 때 예외이므로 hasattr로 먼저 확인하고 같은 선물을 다시 돌려줍니다.
    if hasattr(entry, "gift"):
        return Response(gift_data(entry.gift))
    hit = HitInput(data=request.data)
    hit.is_valid(raise_exception=True)
    coordinates = dict(hit.validated_data)
    image = entry.illustration
    if coordinates.pop("revision", image.revision) != image.revision:
        return Response({"detail": "그림이 바뀌었어요. 독서록을 다시 열어 주세요."}, status=409)
    polygons = image.santa_polygon
    # 프론트의 SVG 클릭만 믿지 않고, 동일한 그림 세대의 마스크 안인지 서버에서 다시 검사합니다.
    if image.status != Illustration.Status.DONE or not polygons or not contains(polygons, **coordinates):
        return Response({"detail": "그림 속 산타를 찾아 눌러 주세요."}, status=409)
    # order_by("?")는 작은 추천 카탈로그에서 무작위 순서로 하나를 고른다는 ORM 표현입니다.
    book = Book.objects.order_by("?").first()
    message = Message.objects.order_by("?").first()
    if book is None or message is None:
        return Response({"detail": "추천 도서와 산타의 한마디를 먼저 적재해 주세요."}, status=503)
    gift, _ = Gift.objects.get_or_create(reading_log=entry, defaults={"book": book, "message": message})
    return Response(gift_data(gift))


@api_view(["POST"])
@transaction.atomic
def redraw_gift(request, log_id):
    """이미 받은 선물을 현재 책과 다른 도서로 바꿉니다."""
    entry = owned_log(request, log_id)
    if not hasattr(entry, "gift"):
        return Response({"detail": "그림 속 산타를 먼저 찾아 주세요."}, status=409)
    gift = entry.gift
    form = GiftRedrawInput(data=request.data)
    form.is_valid(raise_exception=True)
    revision = form.validated_data["revision"]
    if revision != gift.revision:
        # 오래된 요청이 도착하면 현재 선물을 반환합니다. 같은 클릭이 여러 번 재실행되지 않습니다.
        return Response(gift_data(gift))

    book = Book.objects.exclude(pk=gift.book_id).order_by("?").first()
    message = Message.objects.order_by("?").first()
    if book is None or message is None:
        return Response({"detail": "다시 추천하려면 다른 도서를 먼저 적재해 주세요."}, status=503)

    # 같은 화면에서 두 번 눌러도 첫 요청만 revision을 바꿉니다. Wishlist는 별도의 보관 기록입니다.
    Gift.objects.filter(pk=gift.pk, revision=revision).update(
        # F(...)는 DB의 현재 칼럼 값을 참조해 업데이트 자체에서 1 증가시킵니다.
        book=book, message=message, revision=F("revision") + 1,
    )
    gift.refresh_from_db()
    return Response(gift_data(gift))

# └── 책장 관리
#     ├── wishlist() = 읽고싶은 책을 조회함. 저장 도서 조회--> 목록반환
#     └── wishlist_book() = 읽고싶은 책을 추가 및 삭제

@api_view(["GET"])
def wishlist(request):
    """로그인 계정의 선반에 담긴 도서를 추가한 순서의 역순으로 읽습니다."""
    entries = Wishlist.objects.filter(user=actor(request)).select_related("book")
    # many=True는 단일 Book 대신 여러 권을 받아 각각 JSON 모양으로 직렬화합니다.
    return Response(BookSerializer([entry.book for entry in entries], many=True).data)


@api_view(["PUT", "DELETE"])
@transaction.atomic
def wishlist_book(request, book_id):
    """받은 도서를 선반에 담거나 사용자가 지정한 도서를 선반에서 뺍니다."""
    user = actor(request)
    if request.method == "DELETE":
        Wishlist.objects.filter(user=user, book_id=book_id).delete()
        return Response(status=204)
    book = get_object_or_404(Book, pk=book_id)
    # 이전 선물이어도 이미 저장했다면 같은 PUT을 다시 보내도 성공합니다.
    if Wishlist.objects.filter(user=user, book=book).exists():
        return Response(BookSerializer(book).data)
    if user is None or not Gift.objects.filter(reading_log__user=user, book=book).exists():
        return Response({"detail": "산타에게 받은 책만 책장에 담을 수 있어요."}, status=409)
    Wishlist.objects.get_or_create(user=user, book=book)
    return Response(BookSerializer(book).data)
