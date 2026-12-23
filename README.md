# 산타할아버지의 Book권당첨

독서록을 동화 삽화로 만들고, 숨어 있는 산타를 찾아 다음 책을 추천받는 프로젝트입니다. **읽고 싶은 책**은 책등이 꽂힌 선반에, **읽은 책**은 액자 갤러리에 나타납니다.

## Windows에서 실행하기

Python, Git, Node.js 22.13 이상인 22.x 또는 24 이상을 사용합니다. 아래 venv 명령은 Windows의 `py` 런처 기본 Python을 사용합니다. YOLO‑E 의존성은 해당 Python 버전의 PyTorch 및 OpenCV 설치 가능 여부에 영향을 받습니다.

### 창 1 · Django

프로젝트 루트에서 PowerShell을 엽니다.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-live.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

루트의 `.env`에 SSAFY GMS 키를 입력합니다. 이전 버전에서 키를 `OPENAI_API_KEY`에 넣었다면 변수 이름을 `GMS_API_KEY`로 바꿉니다. `GMS_IMAGE_MODEL`에는 팀의 GMS에서 사용할 수 있는 이미지 모델 ID를 지정합니다.

```dotenv
SANTA_MODE=live
GMS_API_KEY=
GMS_IMAGE_MODEL=gpt-image-2.5-flare
GMS_IMAGE_QUALITY=medium
```

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py seed_catalog
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000
```

YOLO‑E는 첫 추론에서 세그멘테이션 가중치와 텍스트 인코더를 내려받습니다. 가중치가 이미 있다면 `YOLOE_WEIGHTS`에 절대 경로를 입력할 수 있습니다. `YOLOE_DEVICE` 기본값은 `cpu`, `YOLOE_CONF` 기본값은 `0.20`입니다. GMS 호출 없이 기능을 볼 때는 `SANTA_MODE=demo`를 설정합니다. 데모에서 **그림 다시 받기**를 누르면 두 개의 번들 삽화와 윤곽을 번갈아 볼 수 있습니다.

### 창 2 · React

```powershell
cd frontend
npm ci
npm run dev
```

브라우저에서 `http://localhost:5173`을 열고 회원가입 또는 로그인합니다. Vite가 `/api` 요청을 Django의 8000번 포트로 전달합니다. 프론트는 Vite의 React + JavaScript, React Compiler, ESLint 구성을 사용합니다. macOS·Linux에서는 `python3 -m venv .venv`, `.venv/bin/python`, `cp .env.example .env`를 사용합니다.

기존 프로젝트에 적용할 때는 `.env`, `backend/db.sqlite3`, `backend/media`를 보관하고 `migrate`를 실행합니다. 기존 로그인 계정은 같은 기록을 열 수 있습니다. v4 이전 독서록은 **미선택**으로 저장돼 나무 액자에 걸립니다.

## 기능과 코드 읽기 순서

| 기능 | 파일 | 볼 부분 |
| --- | --- | --- |
| 세션과 공통 상태 | `frontend/src/main.jsx`, `App.jsx`, `data.js`, `backend/santa/auth.py` | 해시 경로, DRF 세션 쿠키, X-CSRFToken, 공통 `fetch` 래퍼 |
| 독서록과 책 평가 | `frontend/src/pages/WritePage.jsx`, `backend/santa/views.py`의 `logs` | 제어 컴포넌트, 화면 값과 DRF 선택값, 요청 UUID로 중복 저장 방지 |
| 기다리는 장면 | `frontend/src/components/DeliveryScene.jsx`, `frontend/src/style.css` | 무대 배경, 종이 인형, 앞쪽 눈, 커튼의 겹침 순서와 CSS 키프레임 |
| 그림 생성 | `backend/santa/image_generation.py`, `views.py`의 `illustration` | 고정 화풍 프롬프트, GMS에 보내는 요청, 버전으로 동시 요청 제어 |
| 산타 클릭 | `backend/santa/santa_segmentation.py`, `frontend/src/components/SantaDrawing.jsx` | 전체·확대 구역 탐지, 0~1 정규화, SVG 투명 경로, 서버 클릭 판정 |
| 추천과 다시 받기 | `frontend/src/components/GiftDialog.jsx`, `views.py`의 `draw_gift`, `redraw_gift` | 현재 추천 변경, 새 추천 저장 후 책장으로 이동 |
| 책장과 갤러리 | `frontend/src/pages/ShelfPage.jsx`, `components/WishShelf.jsx`, `components/Gallery.jsx` | 책등 폭, 데스크톱 오른쪽·모바일 하단 소개, 평가별 액자 |
| 검증과 모델 | `backend/santa/tests.py`, `models.py`, `docs/santa-book-erd-v4.png` | 각 테스트의 역할과 도메인 테이블 7개의 관계 |

도서 목록에는 쪽수 필드가 생겼습니다. `shared/catalog.json`의 도서에 `page_count`를 추가한 후 `seed_catalog`를 실행하면 200쪽 미만은 가는 책등, 350쪽 이상은 두꺼운 책등을 씁니다. 200~349쪽과 쪽수 미기재 도서는 기본 폭입니다. 책등 이미지는 `shared/public/art/spine-1.webp`부터 `spine-7.webp`까지 있습니다. 높이는 도서 ID를 기준으로 정해 같은 책이 언제나 같은 높이로 꽂힙니다. 긴 세로 제목은 말줄임표로 표시되며 소개 패널에서 전체 제목을 읽을 수 있습니다.

### 크리스마스 독서실 아트

`shared/public/art`에 화면용 WebP가 들어 있습니다. 로그인 삽화의 벽난로, 전나무 장식과 나무 들보, 미세한 벽지 패턴을 화면마다 공유합니다.

| 파일 | 적용한 이미지 설명 |
| --- | --- |
| `home-squirrel.webp` | 붉은 스카프를 한 다람쥐가 크림색 책을 읽는 포근한 투명 로고 |
| `home-reading-nook.webp`, `home-mantel.webp` | 눈 내리는 창가, 책과 벽난로가 있는 독서실과 전나무를 얹은 나무 들보 |
| `home-wallpaper.webp`, `home-lantern.webp`, `home-walnut.webp` | 빛바랜 잎무늬 종이, 책과 등불 소품, 짙은 호두나무결 |
| `theater-frame.webp`, `theater-sky.webp`, `theater-sleigh.webp`, `theater-wings.webp` | 앤티크 장난감 극장, 카드지 겨울 풍경, 줄로 움직이는 산타와 썰매, 앞쪽의 종이 눈둑 |

### YOLO‑E 재탐지

전체 이미지는 기존처럼 768 크기에서 검사합니다. 산타 후보가 없거나 신뢰도가 0.35 미만이면 겹치는 네 구역을 640 크기로 다시 검사합니다. 확대의 신뢰도 하한은 0.40이며, 잘린 구역 경계에 걸치는 후보는 제외합니다. 구역에서 찾은 좌표는 원본 좌표에 맞춘 뒤 0~1로 정규화합니다.

| 확인용 표본 | 전체만 검사 | 확대 보완 후 |
| --- | ---: | ---: |
| 작은 산타를 합성한 장면 14장 | 12 | 14 |
| 산타 레퍼런스 20장 | 20 | 20 |
| 산타가 없는 배경·크롭 8장의 오탐 | 0 | 0 |

검증은 제한된 합성·참고 표본으로 진행했습니다. 실제 GMS 사용자가 받는 그림은 별도로 평가해야 합니다.

## 주요 API

| 요청 | 입력과 응답 |
| --- | --- |
| `POST /api/logs/` | 제목, 지은이, 감상, 선택 문장, `reaction`, `request_id` → 독서록과 삽화 상태 |
| `POST /api/logs/{id}/illustration/` | 첫 생성은 빈 객체, 다시 받기는 `regenerate: true`와 현재 삽화의 `revision` → 새 상태, 이미지 주소, 산타 좌표 |
| `GET /api/logs/{id}/` | 독서록과 삽화 상태 조회. 앞선 요청이 진행 중이면 React가 이 주소로 상태를 다시 확인합니다. |
| `POST /api/logs/{id}/gift/` | 그림 기준 좌표 `x`, `y`와 삽화 `revision` → 현재 선물 |
| `POST /api/logs/{id}/gift/redraw/` | 현재 선물의 `revision` → 이전 추천 도서와 다른 현재 선물 |
| `PUT /api/wishlist/{book_id}/` | 추천 도서를 책장에 담기 → 도서 정보 |

GMS 또는 YOLO‑E에서 문제가 나도 저장된 독서록을 열 수 있습니다. **그림 다시 받기**는 새 그림이 완성되면 파일과 윤곽을 함께 교체합니다. 생성 요청이 실패하면 이전 그림으로 돌아옵니다. **산타의 책 선물 다시 받기**는 해당 독서록의 현재 추천을 바꾸며, 선반에 담아 둔 도서는 계속 보관됩니다.

### 이미지 요청 오류

- **401**이면 루트의 `.env`에서 `GMS_API_KEY`를 확인합니다. Django를 시작한 터미널에 같은 이름의 환경 변수가 있으면 그 값이 우선합니다.
- **403** 또는 모델 오류라면 GMS에서 발급된 키의 이미지 생성 권한과 모델 ID를 확인합니다. 서버는 GMS OpenAI 호환 경로의 `/images/generations`에 요청합니다.
- 설정을 고친 뒤 Django를 재시작하고 해당 독서록에서 **그림 다시 받기**를 누릅니다.

## 테스트

```powershell
.\.venv\Scripts\python.exe backend\manage.py test santa
cd frontend
npm run lint
npm run build
```

백엔드 테스트는 GMS 요청을 모의로 받아 DB 상태와 응답을 검증합니다. 실제 GMS 호출에는 팀의 키와 모델 권한이 필요합니다. UI의 사용 서체 라이선스는 `frontend/src/fonts/NOTICE.txt`에 있습니다.
