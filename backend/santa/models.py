"""산타 서비스가 저장할 데이터의 타입, 관계, 고유 조건을 정의합니다."""

from django.conf import settings #설정값 사용
from django.contrib.auth.models import AbstractUser #기본 회원 모델 상속
from django.core.validators import MaxLengthValidator #입력데이터의 최대길이 검사
from django.db import models #DB모델, 필드 생성

# 기본 비밀번호 관리와 권한 기능을 물려받는다. settings.py의 AUTH_USER_MODEL이 이 클래스를 가리킨다.
class User(AbstractUser):
    """Django 기본 로그인 기능으로 시작하는 서비스 사용자입니다."""

    pass #받아오고 추가 기능 X

# 추천 후보의 공통 정보다. 여러 사람이 같은 책을 받아도 제목과 저자를 매번 복사하지 않는다.
class Book(models.Model): #가챠를 통해 추천해주는 도서정보
    """선물로 추천하는 공통 도서입니다. page_count가 없으면 기본 두께를 씁니다."""

    title = models.CharField(max_length=200)
    author = models.CharField(max_length=100)
    topic = models.CharField(max_length=100)
    category = models.CharField(max_length=50)
    description = models.TextField() #상대적으로 긴 문자열이라서 TextField
     # DB에는 표지 파일의 경로를 기록한다. 쪽수를 모르는 책도 저장할 수 있도록 아래 필드는 null을 허용한다.

    cover_image = models.ImageField(blank=True) #유효성 검사에서 빈 입력을 허용
    page_count = models.PositiveSmallIntegerField(null=True, blank=True) #null저장 허용하고, black도 가능~
                # 책의 페이지는 음수가 아닌숫자, 매우 큰 숫자를 저장할 필요가 없음 = positive~~
                # 그냥 IntegerField를 써도되기는함 .근데 그냥 일반 정수필드보다 더 디테일하게 잡아주면 불필요한 값의 저장을 방지할 수 있음.


    class Meta: #제목과 저자가 모두 동일한 도서는 중복 등록하지 못하도록 설정
        constraints = [models.UniqueConstraint(fields=["title", "author"], name="unique_catalog_book")]


class Message(models.Model):
    """도서 추천과 함께 무작위로 보여 주는 산타의 대사입니다."""

    content = models.CharField(max_length=300, unique=True)
    #산타 메세지를 저장

class ReadingLog(models.Model): #독서록 모델
    """로그인 사용자와 연결되는 독서록입니다. 같은 제목의 독서록도 별도로 쓸 수 있습니다."""

    class Reaction(models.TextChoices):
        # 각 튜플의 첫 값은 DB/API 값, 둘째 값은 사용자에게 보여 주는 한국어 선택지입니다.
        UNSET = "", "미선택"
        LIKED = "liked", "좋은 책이에요"
        DISLIKED = "disliked", "별로였어요"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE) #FK를 사용(1:N관계) 만약 데이터 삭제 = 회원 탈퇴 시 독서록도 함께 삭제
    request_id = models.UUIDField() #고유한 식별자 자료형
    book_title = models.CharField(max_length=200)
    book_author = models.CharField(max_length=100)
    content = models.TextField(validators=[MaxLengthValidator(1000)])
    memorable_sentence = models.CharField(max_length=300, blank=True)
    reaction = models.CharField(max_length=8, choices=Reaction.choices, blank=True, default=Reaction.UNSET)
    created_at = models.DateTimeField(auto_now_add=True) #최초 생성 시
    updated_at = models.DateTimeField(auto_now=True) #자동으로 시간 기록

    class Meta:
        # -는 내림차순 정렬입니다. 요청 UUID가 같은 재전송은 사용자당 한 건만 저장됩니다.
        ordering = ["-created_at", "-pk"] #가장 최근에 작성한 독서록이 먼저 조회, 시간동일 시 PK 순서대로
        constraints = [models.UniqueConstraint(fields=["user", "request_id"], name="unique_reading_submission")]


class Illustration(models.Model):
    """독서록 한 건의 현재 삽화 파일, 생성 상태와 산타의 클릭 가능 영역입니다."""

    class Status(models.TextChoices):
        PENDING = "pending" #생성중~~
        DONE = "done" #생성완료
        FAILED = "failed" #생성 실패

    # OneToOneField는 독서록당 그림 기록을 하나만 허용합니다. related_name 덕분에 log.illustration으로 찾습니다.
    reading_log = models.OneToOneField(ReadingLog, related_name="illustration", on_delete=models.CASCADE)
    image = models.ImageField(upload_to="illustrations", blank=True) #삽화가 아직 생성되지 않은 상태에서도 Illustration 객체를 만들 수 있어야 하기 때문에 true
    prompt = models.TextField(blank=True)
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.PENDING)#pending이 7글자로 제일 길기때문
    mode = models.CharField(max_length=4, default="demo")
    #YOLOE 구현 -삽화 속 산타의 위치는 단순 문자열이나 정수 하나로 표현하기 어렵기 때문에 JSONField를 사용!
    santa_bbox = models.JSONField(null=True, blank=True) #santa_bbox — 산타를 감싸는 사각형
    santa_polygon = models.JSONField(null=True, blank=True) #santa_polygon — 산타의 실제 윤곽에 가까운 영역

    issue = models.CharField(max_length=32, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    # 새 시도에서만 버전이 올라가므로 오래된 생성 응답이나 다른 그림을 누른 요청을 가려낼 수 있습니다.
    revision = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def can_retry(self):
        """메서드를 호출하는 괄호 없이 item.can_retry로 계산된 값에 접근합니다."""
        return self.status == self.Status.FAILED

    @property
    def can_regenerate(self):
        """현재 생성이 끝난 상태에서만 또 요청할 수 있게 합니다."""
        return self.status in {self.Status.DONE, self.Status.FAILED}


class Gift(models.Model):
    """독서록에서 찾은 현재 선물입니다. 다시 받으면 같은 행의 추천이 바뀝니다."""

    reading_log = models.OneToOneField(ReadingLog, related_name="gift", on_delete=models.CASCADE)
    #삽화를 여러 번 다시 생성하더라도 새로운 Illustration 행을 계속 추가하는 방식이 아니라, 현재 삽화 기록을 갱신할 수 있도록 설계
    book = models.ForeignKey(Book, on_delete=models.PROTECT) #따라서 Book이나 Message가 Gift에서 참조되고 있다면 삭제를 막도록 PROTECT를 사용
    message = models.ForeignKey(Message, on_delete=models.PROTECT) #이미 선물로 추천된 도서를 실수로 삭제하면 기존 선물 기록에 문제가 발생할 수 있기때문에 이거 씀
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

#읽고싶은 책 저장
class Wishlist(models.Model):
    """사용자와 도서 사이의 보관 기록입니다. 현재 추천과 독립적으로 남습니다."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    book = models.ForeignKey(Book, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        # # 한 사용자가 같은 책을
        # 여러 번 저장하지 못하도록 제한
        constraints = [models.UniqueConstraint(fields=["user", "book"], name="unique_wishlist_book")]
