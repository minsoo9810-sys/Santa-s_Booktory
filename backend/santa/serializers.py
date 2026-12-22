#이거는 데이터 검사 및 프론트에서 사용할 수 있는 형태로 변환하는 파일임!

#----<로직>---------------------
# 프론트엔드에서 JSON 전달
#     ↓
# serializers.py → 입력값 검증
#     ↓
# views.py → 기능 실행
#     ↓
# models.py → DB 저장·조회
#     ↓
# serializers.py → 응답 데이터 구성 ---------<< 지금 여기!
#     ↓
# 프론트엔드에 JSON 반환

"""브라우저의 JSON과 파이썬 객체 사이에서 필드 이름·타입·유효 범위를 맞춥니다."""

from django.contrib.auth.validators import UnicodeUsernameValidator     # 사용자 이름에 사용할 수 있는 문자를 검사하는 기능
from rest_framework import serializers      # DRF에서 제공하는 데이터 검증 및 변환 기능
from .models import Book, ReadingLog        # models.py에서 정의한 도서, 독서록 모델

#회원가입 로그인 입력값 검사해보자
class Credentials(serializers.Serializer):
    """로그인·회원가입 폼의 사용자 이름과 비밀번호를 검증합니다."""

    username = serializers.CharField(max_length=150, validators=[UnicodeUsernameValidator()]) #최대이름을 150자까지 허용해줌. 그리고 UnicodeUsernameValidato(DRF에서 제공함)으로 허용된 문자인지 검사
    password = serializers.CharField(max_length=128, trim_whitespace=False) #비밀번호, 그리고 trim = False를 통해서 비밀번호 앞뒤의 공백을 자동으로 제거하지않는다.

#이거는 독서록 입력값을 검사합니당~
class LogInput(serializers.ModelSerializer):
    """독서록 필드를 모델에서 읽어 기본 길이, 필수 여부, 평가 선택값을 검사합니다."""

    request_id = serializers.UUIDField() #요청한 아이디랑 형식이 올바른지 검사해야댐 \
    #UUID 형식이 머냐면? UUID(Universally Unique Identifier)는 거의 중복되지 않는 고유 식별번호라고해서... 독서록의 중복생성을 방지하자..
    #이걸왜하냐면 독서록 저장버튼을 3번 눌러도 독서록은 하나만 생성되도록!

    class Meta:
        # ModelSerializer.Meta는 어느 모델과 필드를 요청에 사용할지 알려 주는 설정 클래스입니다.
        model = ReadingLog #독서록 기준으로 검사할게
        fields = ["request_id", "book_title", "book_author", "content", "memorable_sentence", "reaction"] #필드는 전달받을 목록들... 가져오고

#이제 산타클릭 좌표를 검사해보자
class HitInput(serializers.Serializer):
    """실제 픽셀 대신 그림 너비·높이에 대한 0~1 비율을 받습니다."""

    x = serializers.FloatField(min_value=0, max_value=1) #0~1사이의 비율이라 일케 적는것이구..
    y = serializers.FloatField(min_value=0, max_value=1) #왜 이걸 쓰냐면 실제 픽셀좌표를쓰면 사용자마다 화면에 표시되는 이미지 크기가 다르기때문에
    #이렇게 하면 화면 크기와 관계없이 동일한 위치를 표현할 수 있고 이를 좌표 정규화(Normalization)라고함..
    revision = serializers.IntegerField(min_value=0, required=False) #minvalue는 그냥 최솟값0으로해줘서. 버전이 음수가 안나오도록!
    #사용자가 클릭한 삽화의 버전이 나오고..             #required=False는 반드시 입력안해도 된다는 걸 의미..

#자 여기서는 새로운 삽화를 다시 생성할건지 말건지
class GenerateInput(serializers.Serializer):
    """처음 만들기와 다시 받기의 요청 형식을 검사합니다."""

    regenerate = serializers.BooleanField(default=False) #새로만들건지, 아니면 기본값 False
    retry = serializers.BooleanField(default=False) #이거는 이제 실패한거 재시도할건지, 아니면 기본값 False 
    revision = serializers.IntegerField(min_value=0, required=False) #이게 사용자가 보고있는 삽화의 버전이고.

        # attrs는 검증된 입력값을 담고 있는 딕셔너리
    def validate(self, attrs):
        # 필드별 검사 후 호출됩니다. 두 필드를 함께 봐야 알 수 있는 조건은 여기에서 검증합니다.
        if attrs["regenerate"] and "revision" not in attrs: #다시생성하겟다고 요청햇는데 기존 삽화버전이 안넘어갔다면
            raise serializers.ValidationError({"revision": "다시 받을 그림의 버전이 필요해요."}) #여기서 유효성검사 오류가 발생하고 저 말이 나옴
        return attrs #딱히 문제없으면 그냥 검증된 데이터를 반환함.

# 여기서 부터는 Gift===============
#가챠 다시 뽑기 요청 검사해보자
class GiftRedrawInput(serializers.Serializer):
    """현재 사용자가 보고 있는 선물 버전을 받습니다."""
    # 현재 사용자가 가지고 있는 선물의 버전
    # 최초 선물 버전이 1이므로 최소값도 1
    revision = serializers.IntegerField(min_value=1)
    # 예:
    # 최초 가챠 → revision=1
    # 다시 뽑기 → revision=2
    # 다시 뽑기 → revision=3


# 도서 데이터를 응답 형태로 변환
class BookSerializer(serializers.ModelSerializer):
    """화면에서 쓰는 도서 JSON입니다. cover라는 응답 키가 모델의 cover_image를 읽습니다."""

    cover = serializers.CharField(source="cover_image")
    # models.py에서는 cover_image라는 이름을 사용하지만
    # 프론트엔드에서는 cover라는 이름으로 사용함== 그래서 서로 연결해주고, 
    class Meta:
        model = Book        # Book 모델을 기준으로 데이터 변환
        fields = ["id", "title", "author", "topic", "category", "description", "cover", "page_count"]
        #이게 이제 프론트엔드에 전달할 데이터 목록 필드 나열해주고...

#가챠결과 데이터 구성 봐보면
def gift_data(gift):
    """선물 한 건에 도서 정보, 대사, 갱신 확인용 버전을 실어 보냅니다."""
    return {"book": BookSerializer(gift.book).data, "message": gift.message.content, "revision": gift.revision}
    # gift.book     → 추천 도서 객체
    # gift.message  → 산타 메시지 객체
    # gift.revision → 현재 선물 버전

#독서록 전체 데이터를 구성
def log_data(log):
    """독서록 상세와 목록에서 같은 구조를 사용하도록 응답을 조립합니다."""
    # log는 ReadingLog 모델의 객체
    #
    # ReadingLog와 Illustration은 1:1 관계
    # log.illustration을 통해 연결된 삽화에 접근
    item = log.illustration

    return {
        "id": log.pk,
        "book_title": log.book_title,
        "book_author": log.book_author,
        "content": log.content,
        "memorable_sentence": log.memorable_sentence,
        "reaction": log.reaction,
        "created_at": log.created_at,
        "illustration": {
            "status": item.status,
            "mode": item.mode,
            "issue": item.issue,
            "started": item.started_at is not None,#none이 아니면 true임.
            "can_retry": item.can_retry,
            "can_regenerate": item.can_regenerate,
            "revision": item.revision,
            # URL에 버전을 붙이면 브라우저가 같은 파일 주소를 재사용할 때도 새로 받은 삽화를 다시 읽습니다.
            "image": f"/api/logs/{log.pk}/image/?v={item.revision}" if item.image else None,
            "santa_polygon": item.santa_polygon,
            "santa_bbox": item.santa_bbox,
        },
        "gift": gift_data(log.gift) if hasattr(log, "gift") else None,
    }#이게 이제 독서록, 삽화, 가챠 정보를 하나의 딕셔너리로 묶어서 반환한거고...
