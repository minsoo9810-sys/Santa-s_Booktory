import json     # JSON 파일을 Python 딕셔너리로 변환하기 위한 라이브러리

from django.conf import settings        # settings.py에 작성된 설정값 사용

from django.core.management.base import BaseCommand
from django.db import transaction

from santa.models import Book, Message

# BaseCommand를 상속받아 새로운 Django 명령어 생성
class Command(BaseCommand):
    help = "Import the bundled book and message catalog."#명령어에 대한 설명

    @transaction.atomic    # 함수 내부의 DB 작업을 하나의 트랜잭션으로 처리
    # 도서 저장 성공 + 메시지 저장 성공 → 전체 반영
    # 도서 저장 성공 + 메시지 저장 실패 → 롤백 

    def handle(self, *args, **options): #현재 command객체, 추가위치인자, 추가 명령어 옵션 
        catalog = json.loads((settings.SHARED_DIR / "catalog.json").read_text(encoding="utf-8"))
                                        #파일경로                   #파일 깨지지않도록 인코딩 지정
        for item in catalog["books"]:
            # 기존 도서에 직접 입력한 쪽수는 원본 데이터에 쪽수가 없을 때 보존합니다.
            pages = {"page_count": item["page_count"]} if "page_count" in item else {}


        # 조건에 맞는 데이터가 존재하면 → 수정
        # 조건에 맞는 데이터가 없다면 → 생성
            Book.objects.update_or_create(
                title=item["title"], author=item["author"],
                defaults={
                    "topic": item["topic"],
                    "category": item["category"],
                    "description": item["description"],
                    "cover_image": item["cover"],
                    **pages,
                },
            )

    # for문으로 메시지 하나씩 처리
        for content in catalog["messages"]:
            Message.objects.get_or_create(content=content)
        self.stdout.write(self.style.SUCCESS(f"Books: {Book.objects.count()} / Messages: {Message.objects.count()}"))
                            # 성공 메시지에 색상을 적용   # DB에 저장된 전체 도서 개수 조회     # DB에 저장된 전체 메시지 개수 조회

        # 이번에 새로 추가한 개수가 아니라
        # 현재 DB에 저장된 전체 개수를 출력함


#가챠를 실행하려면 DB에 추천할 도서와 산타 메시지가 미리 저장되어 있어야 하기 때문에 
#도서와 메시지를 하나씩 직접 등록하지 않고 JSON 파일에 준비된 데이터를 한 번에 DB에 넣기 위해서 이걸 실행!