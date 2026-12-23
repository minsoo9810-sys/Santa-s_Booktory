#프로젝트 환경설정 = 장고가 어떤 환경에서 어떻게 작동할지
import os
from pathlib import Path


from dotenv import load_dotenv
#이거는 env의 환경변수를 불러오는 기능
# 별도로 설치하는 이유 = Ai이미지 생성에 사용하는  zpi키랑 장고 보안 키를 따로 관리하기 위해

# __file__은 이 설정 파일의 위치입니다. 작업 디렉터리가 달라도 같은 DB와 .env를 찾도록 절대 경로에서 계산합니다.
BASE_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BASE_DIR.parent
SHARED_DIR = PROJECT_DIR / "shared"
load_dotenv(PROJECT_DIR / ".env")

# Railway에서는 Volume, 로컬에서는 기존 backend 폴더 사용
DATA_DIR = Path(os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or BASE_DIR)

DEBUG = True
#개발할 때 오류정보 보여주기
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "local-santa-prototype-development")
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver", "santa-sbooktory-production.up.railway.app", "santa-s-booktory.vercel.app"]

# 배포 위한 CSRF 및 세션 쿠키 설정
CSRF_TRUSTED_ORIGINS = [
    "https://santa-s-booktory.vercel.app",
    "https://santa-sbooktory-production.up.railway.app",
]
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

ROOT_URLCONF = "config.urls"
# 사용할 앱 등록!!
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "rest_framework", "santa",
]
# 사용자 인증 기능, contenttype는 모델 종류 및 권한 관리, sessions는 세션 관리, rest_framework = REST API 개발을 위해
# santa = 우리가 직접 만든 서비스 앱 이름까지 명시해주면 됨.
MIDDLEWARE = [
    # 위에서 아래 순서로 요청을 처리합니다. 인증 미들웨어가 쓰기 전에 세션이 준비되어야 합니다.
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",        # SQLite 데이터베이스 사용
        "NAME": DATA_DIR / "db.sqlite3",         # backend 폴더 안에 DB 파일 저장
        # 요청이 같은 SQLite 행에 동시에 쓰려 할 때 트랜잭션 시작에서 쓰기 권한을 확보합니다.
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    },            # DB가 잠겨 있으면 최대 약 20초 동안 대기

}
AUTH_USER_MODEL = "santa.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"}, #비밀번호 최소길이 검사
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"}, #사용자정보, 비밀번호 유사한지 검사
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"}, #너무 흔한 비번인지 검사
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "ko"
TIME_ZONE = "Asia/Seoul"
USE_TZ = True
MEDIA_ROOT = DATA_DIR / "media"
MEDIA_URL = "/media/"
REST_FRAMEWORK = {
    # Django 세션을 API 인증에 사용하고, API 입출력 형식은 JSON으로 고정합니다.
    "DEFAULT_AUTHENTICATION_CLASSES": ["santa.auth.CsrfSessionAuthentication"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
SANTA_MODE = os.getenv("SANTA_MODE", "live").strip().lower()
if SANTA_MODE not in {"demo", "live"}:
    raise ValueError("SANTA_MODE must be demo or live.")
