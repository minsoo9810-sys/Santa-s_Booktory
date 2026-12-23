"""React가 요청하는 독서록·삽화·선물·선반 API의 진입점입니다.

urls.py가 주소를 이 파일의 함수에 연결합니다. 뷰는 소유권과 입력을 확인하고,
models.py로 DB를 읽거나 쓴 뒤 serializers.py가 만든 데이터를 응답으로 보냅니다.
삽화의 흐름은 logs → illustration → illustration_image이며, 좌표 검증은 draw_gift에서 합니다.
"""

import json # JSON 문자열을 Python 데이터로 변환하는 라이브러리
import logging
import socket
from datetime import timedelta
from io import BytesIO
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import authenticate, login, logout # authenticate : 아이디와 비밀번호 확인
from django.contrib.auth.hashers import make_password # 비밀번호 해시 생성 
from django.contrib.auth.password_validation import validate_password   # 비밀번호가 Django의 보안 조건을 충족하는지 검사
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, connection, transaction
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
#logging 는 Python의 로그 기록 라이브러리인데 getlogger은 로그를 기록할 객체를 가져오는 함수로 loggerㅣ란 변수에 저장.
#==> 프로그램 실행 중 발생하는 오류나 진행사항을 기록하기위한 객체 만드는 중

# 외부 이미지 요청 중 서버가 꺼지면 pending만 남을 수 있어, 조회 시 정리할 시간을 둡니다.
ILLUSTRATION_TIMEOUT = timedelta(minutes=10)

#######게스트 검토 근데 프론트에는 적용X
def actor(request, create=False): #현재 요청을 보낸 사용자가 누구인지 확인 - 로그인사용자랑 게스트 구분하기위해서 사용
    """로그인 계정을 반환하고, 이전 API를 쓰는 게스트는 세션별 계정으로 매핑합니다."""

    #    create=True:
    #    필요한 경우 게스트 계정을 새로 생성

    #create=False:
    #    기존 게스트 계정만 조회

    if request.user.is_authenticated: #로그인한 사용자는 해당 객체 반환하는거
        return request.user
    token = request.session.get("guest_identity")     # 게스트 계정을 생성할 수 있는 요청인지 확인

    if create: #계정 생성
        # or의 왼쪽 값 토큰이 있으면 그대로 쓰고, 없을 때만 UUID를 생성합니다.
        token = token or uuid4().hex
        request.session["guest_identity"] = token #세션에 식별번호 저장

        #해당 게스트 계정이 DB에 있으면 가져오고, 없으면 새롭게 생성
        user, _ = User.objects.get_or_create(  # 장고ORM문법..조건에 맞는데이터잇으면가져오고 없으면 생성
            username=f"guest-{token}", defaults={"password": make_password(None)},#디폴트는 생성할때 비밀번호를 None으로 해서 게스트용 만들 수 있도록..(근데 사용하지않는 코드인듯)
        )
        return user
    return User.objects.filter(username=f"guest-{token}").first() if token else None


def owned_log(request, log_id):# . owned_log() : 독서록 소유권 검사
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
        # 로그인하기 전에 사용하던 게스트 계정과 연결될 수 있도록 식별 정보를 유지 (안쓰긴함.)
        if guest_identity:
            request.session["guest_identity"] = guest_identity
    # 브라우저 세션에 게스트 식별 번호가 없다면
    # 새로운 UUID 생성 후 세션에 저장
    #
    # 최초 서비스 접속 시에도 실행될 수 있음
    if not request.session.get("guest_identity"):
        request.session["guest_identity"] = uuid4().hex


    if request.method == "POST": #입력값검사--> 회원가입/로그인 --> 세션 생성 및 갱신
        credentials = Credentials(data=request.data)
        # 유효하지 않을 때 DRF가 400 응답을 만듭니다. 그 뒤에는 확인된 필드만 validated_data에서 꺼냅니다.
        credentials.is_valid(raise_exception=True) #입력값이 유효하지 않으면 즉시 예외를 발생시켜라
        data = credentials.validated_data
        if request.data.get("action") == "register":
            if data["username"].startswith("guest-"):
                return Response({"detail": "다른 아이디를 사용해 주세요."}, status=400)
            user = User(username=data["username"])
            try:
                validate_password(data["password"], user)
                # set_password는 원문 대신 Django가 다시 검증할 수 있는 해시를 모델에 넣습니다.
                user.set_password(data["password"])                # 비밀번호를 원문이 아닌 해시 형태로 저장
                user.save()
            except ValidationError as error:#비밀번호 유효성검사에 실패
                return Response({"detail": error.messages[0]}, status=400)
            except IntegrityError:#무결성오류(아이디 중복 등)
                return Response({"detail": "이미 사용 중인 아이디예요."}, status=409)
        else:
            # **data는 딕셔너리를 키워드 인자로 풉니다. username=..., password=...를 건네는 것과 같습니다.
            user = authenticate(request, **data) #아이디랑 비번이 일치하는 사용자를 조회하고
            if user is None:#인증에 실패하면
                return Response({"detail": "아이디와 비밀번호를 확인해 주세요."}, status=401)#이거 리턴
        # Django의 login()은 세션에 사용자 ID를 넣고, 다음 응답부터 세션 쿠키를 사용하게 합니다.
        login(request, user)#회원가입 이나 로그인성공

    #프론트엔드에 현재 세션정보를 반환    
    return Response({
        "mode": settings.SANTA_MODE,
        "username": request.user.username if request.user.is_authenticated else None, #로그인상태면 이름반환 아니면 none반환
        "csrf": get_token(request),  # 초기 GET과 로그인 응답에서 받은 토큰을 React가 다음 쓰기 요청에 사용합니다.
    })


@api_view(["GET", "POST"])
def logs(request): 
    """내 독서록을 조회하거나, 요청 UUID를 기준으로 독서록과 삽화 행을 한 번 생성합니다."""
    if request.method == "GET":#독서록 조회에 GET/ 새로운 독서록 작성,삽화생성에 POST
        #현재사용자가 작성중인 독서록만 필터로 가져오기. select_related를 통해 관련 데이터도 한번에 가져오기
        entries = ReadingLog.objects.filter(user=actor(request)).select_related(
            "illustration", "gift__book", "gift__message",
        )
        # 리스트 컴프리헨션으로 QuerySet의 각 모델을 JSON 응답용 딕셔너리로 변환합니다.
        return Response([log_data(entry) for entry in entries])

    #독서록 작성할건데 serializerㅡ로 전달까지!
    serializer = LogInput(data=request.data) #프론트엔드에서 받은 독서록 데이터를 전달
    serializer.is_valid(raise_exception=True) #잘못된 데이터라면 오류발생 true 
    user = actor(request, create=True) #현재 사용자 가져오기, 비회원이면 create=True
    data = dict(serializer.validated_data)  #유효성검사 통과한 데이터를 딕셔너리로 변환
    # pop은 값을 반환하며 원래 키를 지웁니다. request_id는 조회 조건이고 다른 값은 새 행의 defaults입니다.
    request_id = data.pop("request_id") #request_id값을 꺼내고 기존 data에서는 제거한다. pop이니까.(딕셔너리에서 꺼내서 구분해두는것뿐)
    # atomic 블록은 안의 쓰기가 모두 성공했을 때 반영합니다. 동시에 두 번 보내도 유저+UUID는 고유합니다.
    with transaction.atomic(): #내부작업이 모두 DB작업에 성공해야 반영. (독서록이랑 삽화객체 둘다 성공해야 atomic더 나눌 수 없이 일관성 유지가능)
        entry, created = ReadingLog.objects.get_or_create(user=user, request_id=request_id, defaults=data) #동일한 사용자와 request_id의 독서록이 있는지 확인하고 있으면 기존 독서록을 반환, 없으면 디폴트로 새 독서록 생성
        if created: #새로운 독서록이 생성된 경우에만 
            Illustration.objects.create(reading_log=entry, mode=settings.SANTA_MODE)# 독서록에 연결된 삽화객체를 생성, 아직 AI이미지를 생성하는건 아니고 연결만.
    return Response(log_data(entry), status=201 if created else 200) #독서록 정보를 프론트엔드에 반환하는데
                                    #새롭게 생성햇으면 201이고 기존꺼 반환은 200


# ├── AI 삽화 관리
# │   ├── expire_if_stale() = 서버 중단 전 그림보존
# │   ├── generate_live() = yoloE를 통해 삽화 채우기
# │   ├── generate_demo() = 데모버전 확인
# │   ├── illustration() = 삽화 생성, 재생성 등
# │   └── illustration_image() #삽화 이미지 제공(소유권 확인하고 이미지를 반환함)

def expire_if_stale(item): #삽화생성이 너무 오래걸리거나 서버중단하면 상태정리!!
    """서버가 중단되어 오래된 작업을 정리하고 요청 전까지 있던 그림을 보존합니다."""
    if item.status == Illustration.Status.PENDING and item.started_at:#대기상태이고 시작기록잇으면
        if timezone.now() - item.started_at > ILLUSTRATION_TIMEOUT:#현재- 생성시간 = 경과시간으로 계산하고 설정된 제한시간을 초과했는지 검토
            Illustration.objects.filter( #필터를 토해 아래 3가지 조건을 만족하는 삽화를 조회한다.
                pk=item.pk, status=Illustration.Status.PENDING, revision=item.revision, #pk가 현재 삽화의 id인지, #pending상태인지 #현재삽화 버전과 일치하는지 확인
            ).update(
                status=Illustration.Status.DONE if item.image else Illustration.Status.FAILED,#기존이미지 있으면 done하고 없으면 실패
                issue="interrupted",#그리고 작업이 중단되엇다는 이슈 기록
            )
            # QuerySet.update()는 현재 파이썬 객체에 값을 채우지 않으므로 다시 DB에서 읽습니다.
            item.refresh_from_db() #변경된 DB를 현재 객체에 다시 불러오기


@api_view(["GET"])
def log_detail(request, log_id):
    """화면에서 독서록 한 편과 생성 진행 상태를 다시 조회할 때 사용합니다."""
    entry = owned_log(request, log_id) #현재 사용자가 소유한 독서록 가져오기 
    expire_if_stale(entry.illustration) #시간 초과시 삽화 상태를 변경
    return Response(log_data(entry)) #독서록 객체를 프론트엔드에 json응답으로 반환 / Response가 http응답객체생성, log_data는 객체를 응답용 딕셔너리로 반환하는 코드라서.



def generate_live(item, entry): #실제로 AI삽화를 생성하고 yoloe로 위치를 탐지하는 함수
    """GMS에서 그림을 받고 YOLO‑E 좌표를 구해 메모리의 삽화 레코드에 채웁니다."""

# 매개변수	의미
# item	Illustration 객체 (삽화 정보)
# entry	ReadingLog 객체 (독서록 정보)

    # 1. OpenAI API 사용 중 발생할 수 있는
    # 다양한 오류 유형을 가져옴
    from openai import (
        APIConnectionError, APIStatusError, AuthenticationError, BadRequestError,
        NotFoundError, PermissionDeniedError, RateLimitError,
    )

    from .image_generation import MissingImageKey, build_prompt, generate_illustration    # image_generation.py에서 필요한 함수 가져오기

    item.prompt = build_prompt(entry)    # 독서록 내용을 기반으로 프롬프트 생성
    try:
        # GMS API를 호출하여 실제 삽화 생성
        # 이미지가 바이트 데이터 형태로 반환됨
        print(f"[illustration {entry.pk}] GMS start", flush=True)
        image_bytes = generate_illustration(item.prompt)
        print(f"[illustration {entry.pk}] GMS complete", flush=True)
        # BytesIO는 메모리의 바이트를 파일처럼 읽게 합니다. RGB 사본은 with가 이미지를 닫은 뒤에도 남습니다.
        with Image.open(BytesIO(image_bytes)) as image:        # BytesIO: 바이트 데이터를 파일처럼 사용할 수 있게 함
            rgb = image.convert("RGB")                      # YOLOE에 전달하기 위해 RGB 이미지로 변환
    
    #아래 --- 이미지 생성 과정에서 발생하는 오류 처리
    except MissingImageKey: #api키가 없는 경우
        item.issue = "missing_key"
        return
    except (AuthenticationError, PermissionDeniedError) as error:      # API 인증 실패 또는 접근 권한이 없는 경우
        item.issue = "image_authentication" if isinstance(error, AuthenticationError) else "image_permission" #어떤 종류의 오류인지 구분해서 기록, isinstance는 어떤객체가 특정 클래스에 해당하는지 확인하는 내장함수
        logger.warning(     #서버에 로그기록하고.. 
            "GMS Images access failed: HTTP %s, code=%s, request_id=%s", #%s는 뒤에서 전달받은 값을 문자열로 넣을 자리
            error.status_code, error.code, error.request_id,
        )
        return
    except RateLimitError as error:         # API 사용량 또는 요청 횟수 제한 초과
        logger.warning("GMS Images rate limit: code=%s, request_id=%s", error.code, error.request_id)
        item.issue = "image_limit"
        return
    except (BadRequestError, NotFoundError) as error:    # 잘못된 API 요청 또는 모델을 찾을 수 없는 경우
        logger.warning(
            "GMS Images request rejected: HTTP %s, code=%s, request_id=%s",
            error.status_code, error.code, error.request_id,
        )
        item.issue = "image_request"
        return
    except APIConnectionError:    # API 서버에 연결하지 못한 경우
        logger.warning("GMS Images connection failed")
        item.issue = "image_connection"
        return
    except APIStatusError as error:    # 그 밖의 API 응답 오류
        logger.warning("GMS Images failed: HTTP %s, request_id=%s", error.status_code, error.request_id)
        item.issue = "image_failed"
        return


#생성된 이미지 파일 저장하자 ~~~~~~~~~~~~~~~~~~~~~~~~~
    # save=False는 파일만 먼저 저장합니다. DB 반영은 현재 요청이 생성권을 갖고 있는지 확인한 뒤 합니다.
    item.image.save(f"{uuid4().hex}.png", ContentFile(image_bytes), save=False)
    print(f"[illustration {entry.pk}] image saved", flush=True)
        # UUID를 사용하여 중복되지 않는 파일명 생성 #contentFile으로 이미지 바이트를 장고에서 저장가능한 파일 객체로 바꾸기. #false는 아직 DB에는 X

    # 삽화를 다시 생성하면 산타 위치도 달라지므로
    # 이전 이미지의 좌표를 제거해야 함(이전 버전의 윤곽 지우자)
    item.santa_polygon = None
    item.santa_bbox = None

    #이제 YOLOE~~~~~~~
    try:
        # 후보가 없으면 detect_santa는 빈 배열을 돌려줍니다. DB에는 없는 좌표를 null로 통일합니다.
        print(f"[illustration {entry.pk}] YOLOE start", flush=True)
        item.santa_polygon = detect_santa(rgb) or None
        print(f"[illustration {entry.pk}] YOLOE complete", flush=True)    #산타윤곽선 좌표 반환받거나 none
        if item.santa_polygon: #윤곽선 정상적 탐지했다면
            item.santa_bbox = bounds(item.santa_polygon) #사각형 좌표를 계산한다.
        else:
            item.issue = "santa_missed" #그외 - 놓쳣음.
    except Exception: #욜로 실행과정에서 오류발생 시
        logger.exception("YOLOE segmentation failed") #오류 발생위치와 상세 내용을 기록
        item.issue = "segmentation_failed"
    # DONE에는 그림이 있는 상태를 담습니다. 산타 탐지 실패는 issue로 따로 남겨 그림은 열 수 있습니다.
    item.status = Illustration.Status.DONE    #산타탐지는 실패했어도, 이미지 자체는 정상적 생성되었기에 DONE처리


def generate_demo(item): #API 비용을 사용하지 않고도 삽화 생성, 산타 찾기, 가챠 기능을 테스트하기 위해 존재..(이거는 중요도 낮음!)

    """개발 모드에서 함께 배포한 삽화와 좌표를 읽어 동일한 화면 흐름을 체험하게 합니다."""
    # 데모에서도 다시 받기 동작을 볼 수 있도록 그림·좌표 세트 두 개를 번갈아 사용합니다.
    variant = "hero" if item.image and item.prompt != "demo:hero" else "sample"
    sample = settings.SHARED_DIR / "public" / "art" / f"{variant}.webp" #미리 저장된 이미지 파일 경로 지정
    mask_path = settings.SHARED_DIR / f"{variant}-mask.json" #윤곽선 좌표 파일 경로 지정
    # pathlib의 / 연산자는 경로 조각을 잇습니다. prompt의 접두사는 방금 보여 준 샘플을 기억하는 데 씁니다.
    item.prompt = f"demo:{variant}"
    item.santa_polygon = json.loads(mask_path.read_text(encoding="utf-8")) #json으로 윤곽선 좌표 읽기
    item.santa_bbox = bounds(item.santa_polygon) #산타 박스 계산
    item.image.save(f"{uuid4().hex}.webp", ContentFile(sample.read_bytes()), save=False) #이미지 파일저장 db저장은 나중에
    item.status = Illustration.Status.DONE


@api_view(["POST"])
def illustration(request, log_id): #삽화의 최초 생성, 다시 생성, 실패 후 재시도를 총괄하는 API 함수
    """같은 독서록에 삽화를 처음 만들거나 새 버전으로 교체합니다."""
    entry = owned_log(request, log_id) #현재 사용자의 독서록과 삽화 객체 가져오기. 다른 사람 독서록에는 접근할 수 없도록함.
    item = entry.illustration #item이 삽화라고 지정
    expire_if_stale(item) #기존 삽화 생성 작업의 시간 초과 여부를 확인

    #프론트엔드에서 보낸 요청 검사!
    form = GenerateInput(data=request.data) 
    form.is_valid(raise_exception=True) #잘못된 요청이라면 오류반환
    options = form.validated_data #유효성 검사통과한 데이터 가져오기.
    
    # 삽화 생성이 가능한 상황인지 확인
    # and는 왼쪽 조건이 거짓이면 오른쪽을 보지 않습니다. revision은 regenerate가 참일 때 필수입니다.
    retry = item.can_retry and options["retry"] #언제 재시도하냐 = 기존삽화생성 실패하고 사용자가 재시도 버튼 누르면
    regenerate = item.can_regenerate and options["regenerate"] and options["revision"] == item.revision #다시 생성은 언제하냐 = 다시 생성 가능하고 사용자가 버튼 눌렀고, 현재버전이 db버전과 일치하는경우
    first_attempt = item.status == Illustration.Status.PENDING and item.started_at is None #첫시도 = 아직 삽화 생성안햇을때
    if not (retry or regenerate or first_attempt):#위의 3가지에 해당안되면 새로운 삽화 생성하지않는다.
        # 202는 이 작업이 이미 진행 중이니 상세 주소에서 상태를 조회하라는 뜻입니다.
        return Response(log_data(entry), status=202 if item.status == Illustration.Status.PENDING else 200)

    #API 키 확인
        # 실제 AI를 사용하는 live 모드인데 GMS API 키가 없는 경우
    if item.mode == "live" and not image_api_key():
        return Response({"detail": "프로젝트의 .env에 GMS_API_KEY를 입력한 뒤 Django를 다시 실행해 주세요."}, status=503)        # 프론트엔드에 오류 원인을 전달


    # revision은 생성 요청의 세대 번호입니다. UPDATE의 조건에서 상태와 함께 비교해 한 요청만 작업권을 얻습니다.
    # 시간이 오래 걸리는 GMS와 YOLO 호출에서는 DB 트랜잭션을 잡고 기다리지 않습니다.

#삽화 다시 만들때
    revision = item.revision + 1    # 새로운 삽화를 생성할 때마다 버전 번호 증가

    # 현재 삽화의 ID, 상태, 버전이 모두 일치하는 경우에만 DB의 삽화 상태를 변경
    claimed = Illustration.objects.filter(
        pk=item.pk, status=item.status, revision=item.revision,
    ).update(status=Illustration.Status.PENDING, started_at=timezone.now(), revision=revision, issue="")
    if not claimed: #다른 요청이 먼저 삽화 생성 작업을 시작했다면 중복으로 실행 X
        item.refresh_from_db()  #걍 최신 db상태 다시 가져오고
        return Response(log_data(entry), status=202 if item.status == Illustration.Status.PENDING else 200)

#  실제 삽화 생성 준비
    previous_image = item.image.name #기존 이미지 기억해두자 = 다시 생성 실패 시 기존 그림을 보존하기 위해
    # 우선 실패로 가정하고, 생성 함수에서 파일이 준비됐을 때만 DONE으로 바꿉니다.
    item.revision = revision    # 현재 객체에 새로운 버전 번호 적용
    item.status = Illustration.Status.FAILED        # 우선 실패 상태로 가정(나중에 성공했을때만 done)
    item.issue = "" #이전 오류메세지 초기화


# 실제 삽화 생성 함수 실행  
    try:
        if item.mode == "live": #실제 모드(데모아닐때 )
            generate_live(item, entry) #이미지생성에 산타탐지까지한다.
        else:
            generate_demo(item) 
    except Exception: #그외 오류는 서버 로그 기록해서 처리
        logger.exception("Illustration failed for log %s", log_id)
        item.issue = "image_failed"

# 삽화 생성 결과 확인
    completed = item.status == Illustration.Status.DONE     #삽화 생성에 성공했는지 확인한다.
    new_image = item.image.name if item.image.name != previous_image else None    #기존이미지랑 파일명이 다르면 새이미지파일로 저장
    changes = {"issue": item.issue}  #DB 수정사항은 딕셔너리로 저장해라.
    #삽화 생성 성공 시
    if completed:
        changes.update(
            status=Illustration.Status.DONE, image=item.image.name, prompt=item.prompt,
            santa_polygon=item.santa_polygon, santa_bbox=item.santa_bbox,
        )
    else:
        # 새 그림 생성이 실패해도 이전 파일과 좌표는 그대로 열 수 있음. 기존 이미지 잇으면 유지, 없으면 fail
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

#  불필요한 이미지 파일 삭제
    # 같은 revision이 여전히 pending일 때만 적용합니다. 타임아웃 뒤에 도착한 구버전 결과를 막습니다.
    # 새 그림을 확정한 뒤에만 이전 파일을 정리합니다. 작업권을 잃은 요청은 자신이 만든 파일만 지웁니다.

    # 이전 이미지 파일을 삭제 대상으로 지정, 아니면 새로만든파일이 삭제 대상
    obsolete = previous_image if updated and completed else new_image
    if obsolete: #삭제할 파일이 존재하는 경우
        try:
            item.image.storage.delete(obsolete) #실제 저장소에서 이미지 파일 삭제
        except OSError:
            logger.warning("Illustration file cleanup failed for log %s", log_id) #파일삭제 실패=서버에 경고기록
    # -------------------수정 시작-------------------
    # 기존 Gift가 삭제된 최신 DB 정보를 다시 조회합니다.
    entry = owned_log(request, log_id)
    print(f"[illustration {log_id}] DB status={entry.illustration.status}, issue={entry.illustration.issue}", flush=True)
    return Response(log_data(entry)) #프론트엔드에 반환
    # -------------------수정 끝---------------------

# entry =	독서록 객체
# item =	삽화 객체

@api_view(["GET"])
def illustration_image(request, log_id):
    """삽화 파일은 소유권을 확인한 다음 Django 응답으로 전달합니다."""
    item = owned_log(request, log_id).illustration          # owned_log()를 사용하여 다른 사람의 삽화에 접근하는 것을 방지
    if not item.image: #삽화없으면 404오류반환
        raise Http404
    try:
        response = FileResponse(item.image.open("rb"))
         #  서버에 저장된 이미지 파일 열기
        # rb = read binary (바이너리 읽기 모드)
        # 이미지는 일반 문자열이 아닌 바이너리 데이터이므로 rb 사용

        # FileResponse()를 사용하여 실제 이미지 파일을
        # 브라우저에 전송할 수 있는 HTTP 응답으로 생성


    except FileNotFoundError as error: #   DB에는 이미지 경로가 있지만 실제 서버에 이미지 파일이 존재하지 않는 경우
        raise Http404 from error
    response["Cache-Control"] = "private, no-store" #브라우저 이미지 캐시저장방지<< 이거로 삽화재생성 시 이전 이미지 표시되는 문제 방지
    return response #실제이미지를 전달

# ├── 가챠 관리
# │   ├── draw_gift() = 최초 가챠를 실행시킴.. 산타클릭을 하고 좌표 검증 -> 도서나 메세지 랜덤 추출, --> DB저장까지
# │   └── redraw_gift() = 가챠를 다시 뽑도록, 버전확인 후 기존 도서를 제외한 랜덤 추출을 다시 실행 --> Gift갱신까지.

def _pick_gift_catalog(exclude_book_id=None):
    """필요할 때만 현재 요청의 DB에 누락된 카탈로그 항목을 추가합니다.

    기존 도서·명언·선물·독서록은 수정하거나 삭제하지 않습니다.
    반드시 draw_gift/redraw_gift의 검증이 끝난 뒤 호출합니다.
    """
    def pick():
        books = Book.objects.all()
        if exclude_book_id is not None:
            books = books.exclude(pk=exclude_book_id)
        return books.order_by("?").first(), Message.objects.order_by("?").first()

    book, message = pick()
    if book is not None and message is not None:
        return book, message

    # 정보는 서버 로그에만 남기며 사용자/세션 정보는 기록하지 않습니다.
    logger.warning(
        "Gift catalog missing: host=%s db=%s books=%s messages=%s exclude=%s",
        socket.gethostname(), connection.settings_dict["NAME"],
        Book.objects.count(), Message.objects.count(), exclude_book_id,
    )
    try:
        # 외부 atomic 블록 내부에 savepoint를 두어 로딩 실패 시 부분 적재를 롤백합니다.
        with transaction.atomic():
            catalog = json.loads(
                (settings.SHARED_DIR / "catalog.json").read_text(encoding="utf-8")
            )
            if book is None:
                for item in catalog["books"]:
                    defaults = {
                        "topic": item["topic"],
                        "category": item["category"],
                        "description": item["description"],
                        "cover_image": item["cover"],
                    }
                    if "page_count" in item:
                        defaults["page_count"] = item["page_count"]
                    Book.objects.get_or_create(
                        title=item["title"], author=item["author"], defaults=defaults,
                    )
            if message is None:
                for content in catalog["messages"]:
                    Message.objects.get_or_create(content=content)
            book, message = pick()
            # 한쪽이라도 여전히 없으면 부분 복구를 확정하지 않습니다.
            if book is None or message is None:
                raise ValueError("No eligible gift catalog entries after recovery")
    except (OSError, ValueError, KeyError, TypeError, IntegrityError):
        logger.exception("Gift catalog recovery failed")
        return None, None

    logger.warning(
        "Gift catalog recovered: host=%s db=%s books=%s messages=%s",
        socket.gethostname(), connection.settings_dict["NAME"],
        Book.objects.count(), Message.objects.count(),
    )
    return book, message


@api_view(["POST"])
@transaction.atomic
def draw_gift(request, log_id):
#사용자가 삽화 속 산타를 정확하게 클릭했는지 확인하고, 랜덤으로 추천 도서와 산타 메시지를 제공하는 가챠 함수
    """브라우저가 보낸 클릭 위치를 서버에서도 확인한 뒤 첫 추천을 저장합니다."""
    entry = owned_log(request, log_id)
    # OneToOne의 역방향 속성은 없을 때 예외이므로 hasattr로 먼저 확인하고 같은 선물을 다시 돌려줍니다.
    if hasattr(entry, "gift"):          # hasattr(객체, "속성명"): 해당 속성이 존재하는지 확인하는 함수인데 이걸로 이미 가챠를 실행한 독서록인지 확인
        return Response(gift_data(entry.gift)) #이미 받은 선물있다면 기존 선물 반환
    hit = HitInput(data=request.data) #hit로 프론트엔드에서 전달받은 클릭좌표 검사
    hit.is_valid(raise_exception=True)    # serializers.py의 HitInput 사용
    coordinates = dict(hit.validated_data)    # 검사를 통과한 데이터를 딕셔너리로 변환
    image = entry.illustration    # 독서록에 연결된 삽화 객체 가져오기

 # 사용자가 보고 있는 삽화 버전 확인
    # revision을 딕셔너리에서 꺼내 현재 DB 버전과 비교
    # revision이 전달되지 않았다면 image.revision 사용
    if coordinates.pop("revision", image.revision) != image.revision:
        return Response({"detail": "그림이 바뀌었어요. 독서록을 다시 열어 주세요."}, status=409)

# YOLOE가 탐지한 산타의 윤곽선 좌표 가져오기
    polygons = image.santa_polygon
    # 프론트의 SVG 클릭만 믿지 않고, 동일한 그림 세대의 마스크 안인지 서버에서 다시 검사합니다.
    if image.status != Illustration.Status.DONE or not polygons or not contains(polygons, **coordinates):
        # 삽화가 완성되지 않았거나
        # 산타 탐지 결과가 없거나
        # 사용자가 산타 영역 밖을 클릭한 경우
        return Response({"detail": "그림 속 산타를 찾아 눌러 주세요."}, status=409)

    # 추천 도서와 산타 메시지를 무작위로 추출
    # order_by("?"): DB 데이터를 무작위 순서로 정렬
    # first(): 그중 첫 번째 데이터 가져오기

    book, message = _pick_gift_catalog()


    # DB에 추천 도서나 메시지가 없는 경우
    if book is None or message is None:
        return Response({"detail": "추천 도서와 산타의 한마디를 먼저 적재해 주세요."}, status=503)
    
     # 가챠 결과를 Gift 테이블에 저장
    # 해당 독서록에 기존 선물이 있다면 가져오고
    # 없다면 랜덤으로 추출한 도서와 메시지로 생성
    gift, _ = Gift.objects.get_or_create(reading_log=entry, defaults={"book": book, "message": message})
    return Response(gift_data(gift))    # . 추천 도서와 산타 메시지를 딕셔너리로 변환



@api_view(["POST"])
@transaction.atomic
#이미 받은 추천 도서와 산타 메시지를 다시 뽑는 함수입니다. 기존에 추천받은 도서와는 다른 도서를 추천하도록 설계되어 있습니다.
def redraw_gift(request, log_id):
    """이미 받은 선물을 현재 책과 다른 도서로 바꿉니다."""
    entry = owned_log(request, log_id)
    if not hasattr(entry, "gift"):    # 아직 가챠를 실행하지 않았다면 다시 뽑기 불가능
        return Response({"detail": "그림 속 산타를 먼저 찾아 주세요."}, status=409)
    gift = entry.gift

    # 프론트엔드에서 전달받은 요청 검사
    # GiftRedrawInput은 serializers.py에 정의되어 있음
    form = GiftRedrawInput(data=request.data)    
    form.is_valid(raise_exception=True)   # 유효하지 않은 데이터라면 오류 발생
    revision = form.validated_data["revision"]    # 사용자가 현재 보고 있는 선물의 버전 가져오기

     # 중복 요청 방지
    # 프론트엔드의 버전과 DB의 버전이 다르다면
    # 이미 다른 요청으로 선물이 변경되었다는 의미
    if revision != gift.revision:
        # 오래된 요청이 도착하면 현재 선물을 반환합니다. 같은 클릭이 여러 번 재실행되지 않습니다.
        return Response(gift_data(gift))

# 새로운 추천 도서와 메시지 추출
    # exclude(): 현재 추천받은 도서를 제외
    # order_by("?"): 나머지 도서를 무작위로 정렬
    # first(): 그중 첫 번째 도서를 선택
    book, message = _pick_gift_catalog(exclude_book_id=gift.book_id)

    if book is None or message is None: #추천할 다른 도서 또는 메시지가 없다면 프론트엔드에 오류 메시지 반환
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

     # 1. 현재 사용자가 책장에 담아둔 도서 목록 조회
    # actor(request): 현재 요청을 보낸 사용자 확인
    # filter(user=...): 해당 사용자의 Wishlist 데이터만 가져옴
    # select_related("book"): 연결된 Book 정보도 함께 조회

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
        return Response(status=204)        # 삭제 성공을 프론트엔드에 전달   # 204: 요청은 성공했지만 반환할 데이터는 없음
    book = get_object_or_404(Book, pk=book_id) #책장에 도서를 추가하는 경우 (PUT), 없으면 404

 #  이미 책장에 담아둔 도서인지 확인
    if Wishlist.objects.filter(user=user, book=book).exists():
        return Response(BookSerializer(book).data)   # 이미 담겨 있다면 중복 저장하지 않고 기존 도서 정보를 프론트엔드에 반환
 # 책장에 추가할 수 있는 도서인지 확인   
    if user is None or not Gift.objects.filter(reading_log__user=user, book=book).exists():
         # 사용자가 존재하지 않거나,
        # 해당 사용자가 산타에게 이 책을 추천받은 기록이 없다면
         # 책장에 추가하지 못하도록 제한
        return Response({"detail": "산타에게 받은 책만 책장에 담을 수 있어요."}, status=409)

        # Wishlist 테이블에 도서 저장
    # 이미 존재하면 기존 객체를 가져오고,
    # 존재하지 않으면 새로운 Wishlist 객체 생성
    Wishlist.objects.get_or_create(user=user, book=book)
    return Response(BookSerializer(book).data) # 저장한 도서 정보를 프론트엔드에 전달
