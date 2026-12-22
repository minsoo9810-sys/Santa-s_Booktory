from django.urls import path            # path : URL 주소와 실행할 함수를 연결하는 Django 기능
# santa 앱의 views.py 파일 불러오기
# views.py 안에 작성한 함수들을 사용하기 위함
from santa import views

urlpatterns = [     # Django가 요청 주소를 확인할 때 사용하는 리스트
# path("요청 주소", 실행할 함수)
    path("api/session/", views.session),
    path("api/logs/", views.logs),                              # 독서록 관리
    path("api/logs/<int:log_id>/", views.log_detail),           #독서록 id보고, detail함수실행
    path("api/logs/<int:log_id>/illustration/", views.illustration),    # ai삽화관리
    path("api/logs/<int:log_id>/image/", views.illustration_image),     #이미지 파일 반환
    path("api/logs/<int:log_id>/gift/", views.draw_gift),               #가챠 관리
    path("api/logs/<int:log_id>/gift/redraw/", views.redraw_gift),      #가챠 다시 뽑기
    path("api/wishlist/", views.wishlist),                              #책장 관리
    path("api/wishlist/<int:book_id>/", views.wishlist_book),           #책장 관리 +,-까지
]
