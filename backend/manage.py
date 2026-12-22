import os
import sys

from django.core.management import execute_from_command_line

# # 다른 코드가 import할 때는 아래 명령을 실행하지 않고 직접 실행할 때만 처리한다.

if __name__ == "__main__":
    # 환경 변수에 다른 설정이 없다면 backend/config/settings.py를 읽게 한다.
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    # 예를 들어 sys.argv가 ['manage.py', 'runserver']이면 개발 서버 명령을 선택한다.
    execute_from_command_line(sys.argv)
