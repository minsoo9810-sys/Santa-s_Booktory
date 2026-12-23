# 산타의 Book권당첨

독서록을 기록하면
독서록에 맞는 삽화가 나옵니다.
삽화마다 숨어있는 산타를 찾으면
다음에 읽을 책도 랜덤으로 추첨해줍니다.

***


### 처음 실행할 때

powershell

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-live.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

.env에 GMS키를 입력하세요.
```dotenv
SANTA_MODE=live
GMS_API_KEY=       <<<여기에 API 키를 입력하세요.>>>
GMS_IMAGE_MODEL=gpt-image-2.5-flare
GMS_IMAGE_QUALITY=medium
```

### 실행할 때

두 개의 powershell 터미널을 여세요.

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py seed_catalog
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000
```

```powershell
cd frontend
npm ci
npm run dev
```

### 주요 API

| 요청 | 입력과 응답 |
| --- | --- |
| `POST /api/logs/` | 제목, 지은이, 감상, 선택 문장, `reaction`, `request_id` → 독서록과 삽화 상태 |
| `POST /api/logs/{id}/illustration/` | 첫 생성은 빈 객체, 다시 받기는 `regenerate: true`와 현재 삽화의 `revision` → 새 상태, 이미지 주소, 산타 좌표 |
| `GET /api/logs/{id}/` | 독서록과 삽화 상태 조회. 앞선 요청이 진행 중이면 React가 이 주소로 상태를 다시 확인합니다. |
| `POST /api/logs/{id}/gift/` | 그림 기준 좌표 `x`, `y`와 삽화 `revision` → 현재 선물 |
| `POST /api/logs/{id}/gift/redraw/` | 현재 선물의 `revision` → 이전 추천 도서와 다른 현재 선물 |
| `PUT /api/wishlist/{book_id}/` | 추천 도서를 책장에 담기 → 도서 정보 |