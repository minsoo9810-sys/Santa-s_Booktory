"""Django 세션 쿠키로 로그인 상태를 이어가고 쓰기 요청의 CSRF 토큰을 검사합니다."""

from rest_framework.authentication import SessionAuthentication     # Django REST Framework에서 제공하는 세션 인증 클래스
from rest_framework.permissions import SAFE_METHODS # SAFE_METHODS : 데이터 조회 목적의 HTTP 메서드

class CsrfSessionAuthentication(SessionAuthentication):
    """DRF의 SessionAuthentication을 확장해 로그인 전 쓰기 요청에도 CSRF를 적용합니다.

    로그인 시 서버가 세션에 사용자 ID를 기록하고 브라우저에 세션 쿠키를 발급합니다.
    이후 Django의 인증 미들웨어가 쿠키로 세션을 찾아 request.user를 채웁니다.
    SessionAuthentication은 이 사용자 정보를 DRF의 request.user에 연결합니다.

    브라우저는 쿠키를 자동으로 보내므로, 쓰기 요청의 의도가 실제 사이트에서
    시작됐는지 확인하기 위해 React가 X-CSRFToken 헤더를 함께 보냅니다.
    """
        
    #  세션(Session)이란?
    # 사용자가 로그인하면 서버에서 로그인 상태를
    # 유지하기 위해 사용하는 정보

    # 로그인 과정:
    # 1. React에서 아이디와 비밀번호 전송
    # 2. Django에서 아이디와 비밀번호 확인
    # 3. 인증 성공 시 서버에 세션 정보 저장
    # 4. 브라우저에 세션 쿠키 발급
    # 5. 이후 요청마다 브라우저가 세션 쿠키 전송
    # 6. Django가 세션을 확인하여 사용자 식별

    # 따라서 사용자가 API를 호출할 때마다
    # 아이디와 비밀번호를 다시 입력할 필요가 없음

    def authenticate(self, request):
        """세션 사용자와 DRF가 기대하는 인증 정보 튜플을 반환합니다."""
        # DRF Request의 아래층에 있는 Django HttpRequest에는 미들웨어가 채운 user가 있습니다.
        # GET, HEAD, OPTIONS처럼 조회 목적의 메서드는 토큰 검사에서 제외합니다.
        if request.method not in SAFE_METHODS:             # 요청에 포함된 CSRF 토큰이 유효한지 확인함
            self.enforce_csrf(request._request)
        user = request._request.user
        if user.is_authenticated and user.is_active: #user 이 인증되어있고 활성화 상태인지 보기.
            # 두 번째 항목은 별도의 토큰 인증 정보를 위한 자리입니다. 세션 인증에서는 None입니다.
            return user, None
        # None은 인증된 사용자가 없다는 뜻입니다. 이후 뷰에서 게스트 또는 로그인 제한을 결정합니다.
        return None



