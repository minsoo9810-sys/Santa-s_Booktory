// data.js는 리액트 컴포넌트가 아니라 api 통신, 데이터 처리 등만 하기 때문에 순수 JS만 사용하여 jsx가 아닌 js 확장자.

// 독서 평가.
// 값은 Django의 ReadingLog.Reaction과 맞춘다.
export const reactions = [
  { value: 'liked', label: '좋은 책이에요', frame: 'gold' },
  { value: 'disliked', label: '별로였어요', frame: 'matte' },
  { value: '', label: '미선택', frame: 'wood' },
];

// 독서록 폼 초기값
export const emptyForm = { book_title: '', book_author: '', content: '', memorable_sentence: '', reaction: '' };

// 독서록 폼에 임시저장해둔 값 불러오기(없거나 실패시 기본값). readDraft에서 호출
export function localRead(key, fallback) {
  // localStorage는 제출되지 않은 독서록을 문자열로 임시저장합니다. 없거나 JSON 해석에 실패하면 호출자가 준 기본값을 반환합니다.
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
  catch { return fallback; }
}

// 작성중이던 독서록 내용 복구
export function readDraft(key) {
  const draft = { ...emptyForm, ...localRead(key, emptyForm) };
  const wasPrefilled = draft.book_title === '어린 왕자' &&                      // 임시저장된 값이 없으면 이 값들이 채워짐
    draft.book_author === '생텍쥐페리' && !draft.memorable_sentence &&
    draft.content === '보아뱀을 삼킨 코끼리 이야기를 잊을 수 없다. 유년 시절이 묻어있는 명작.';
  return wasPrefilled ? emptyForm : draft;
}

// 데이터를 JSON 문자열로 변환, localStorage 저장
// App.jsx에서 storeDraft에서 사용.
export function localWrite(key, value) {
  localStorage.setItem(key, JSON.stringify(value));
}

// 이미지 파일 경로를 실제 사용가능한 경로로 변환
export function asset(path) {
  // 이미지가 저장된 경로에 따라서 다르게 파싱
  if (!path || path.startsWith('/') || path.startsWith('data:')) return path;
  return window.SANTA_EMBEDDED_ASSETS?.[path] || './' + path;
}

// 사용자가 클릭한 좌표가 산타 세그멘테이션 영역 내부에 있는지 판별 
/* 
Ray Casting Algorithm 광선 투사 알고리즘

대상 좌표에서 오른쪽으로 무한히 긴 수평선을 그린다.
이 수평선이 세그멘테이션 윤곽과 홀수번 교차하면 점이 세그멘테이션 영역 안에 있는 것이다.
상하좌우 4번 반복할 필요 없다. (내부에서 어느 방향으로 쏴도 홀수번 교차하기 때문) (접선은 제외시킨다.)
만약 이 좌표가 영역 바깥에 있다면 세그멘테이션과 아예 만나지 않거나 만나더라도 짝수번 만나게 되어있다.
*/
export function contains(polygons, x, y) {
  // polygons는 세그멘테이션 윤곽선들의 배열 (세그멘테이션의 영역이 서로 떨어져 있을 수도 있으므로)
  let inside = false;
  for (const ring of polygons) {        // 하나의 윤곽선을 구성하는 꼭짓점들의 배열
    // at(-1)은 배열의 마지막 점입니다. 마지막 점과 첫 점을 잇는 변까지 함께 검사합니다.
    let [px, py] = ring.at(-1);         // n번점-1번점, 1번점-2번점, 2번점-3번점, ... 순서로 모든 변을 검사한다.
    for (const [cx, cy] of ring) {
      if ((cy > y) !== (py > y)         // 수평선의 높이가 윤곽선 선분을 통과하는가?
        && 
        x < (px - cx) * (y - cy) / (py - cy) + cx) {
        inside = !inside;               // 수평선과 윤곽선 선분의 교점이 대상 좌표의 오른쪽인가? (직선의 방정식의 변형입니다.)
      }                                 // 교차할때마다 inside boolean값 반전. 홀수번 통과해야 true
      [px, py] = [cx, cy];
    }
  }
  return inside;
}

// 산타 세그멘테이션 영역 내부의 좌표 하나를 반환. 키보드로 산타를 선택하기 위함. (접근성)
export function interiorPoint(polygons, box) {
  if (!box || !polygons?.length) return null;
  // 박스 중앙이 비어 있더라도 키보드로 누를 수 있게 몇 개의 내부 후보점을 검사합니다.
  // [왼쪽, 위, 오른쪽, 아래]를 구조 분해해 두 축의 동일한 비율로 내부 후보를 찍습니다.
  const [x1, y1, x2, y2] = box;
  for (const fraction of [0.5, 0.33, 0.67, 0.17, 0.83]) {
    for (const vertical of [0.5, 0.33, 0.67, 0.17, 0.83]) {
      const x = x1 + (x2 - x1) * fraction;
      const y = y1 + (y2 - y1) * vertical;
      if (contains(polygons, x, y)) return { x, y };
    }
  }
  return null;
}

// Django 서버와의 HTTP 통신
let csrf;               // CSRF 보안 토큰
async function request(path, method = 'GET', data, signal) {        // path: 요청 경로, signal: 요청 취소 신호
  const headers = { Accept: 'application/json' };                   // 헤더란 요청 및 응답 관련 메타데이터. 클라이언트-서버 통신에서 우표, 보내는 사람, 받는 사람의 역할이다.
  if (data) headers['Content-Type'] = 'application/json';
  if (csrf && method !== 'GET') headers['X-CSRFToken'] = csrf;
  const response = await fetch('/api/' + path, {
    method, headers, body: data ? JSON.stringify(data) : undefined, signal, credentials: 'same-origin',
  });
  if (response.status === 204) return null;        // 204라면 요청 성공, 응답 본문 없음.
  const value = await response.json().catch(() => null);
  if (!response.ok || !value) {
    const fieldError = value && Object.values(value).find((field) => Array.isArray(field));
    throw new Error(value?.detail || fieldError?.[0] || '서버 연결을 확인하고 다시 시도해 주세요.');
  }
  if (value.csrf) csrf = value.csrf;
  return value;
}

// 각 API 요청을 담당하는 함수들의 객체.
// App.jsx에서 adapter로 사용한다.
const server = {
  session: (signal) => request('session/', 'GET', undefined, signal),
  signIn: (credentials) => request('session/', 'POST', credentials),
  signOut: () => request('session/', 'DELETE'),
  logs: () => request('logs/'),
  wishlist: () => request('wishlist/'),
  log: (id) => request(`logs/${id}/`),
  create: (data) => request('logs/', 'POST', data),
  illustrate: (id, options) => request(`logs/${id}/illustration/`, 'POST', options, AbortSignal.timeout(610000)),
  draw: (id, hit) => request(`logs/${id}/gift/`, 'POST', hit),
  redraw: (id, revision) => request(`logs/${id}/gift/redraw/`, 'POST', { revision }),
  save: (book) => request(`wishlist/${book.id}/`, 'PUT', {}),
  remove: (book) => request(`wishlist/${book.id}/`, 'DELETE'),
};

// 세션 정보(로그인 정보, demo/live 구분, server 객체)
export async function connect() {
  const session = await server.session(AbortSignal.timeout(3500));
  if (!['demo', 'live'].includes(session.mode)) throw new Error('서버 모드를 확인할 수 없어요.');
  return { adapter: server, session };
}

// UUID 생성
export function newRequestId() {
  return crypto.randomUUID();
}

// 한국 시간대로 변환
export const shortDate = (date) => new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul', year: 'numeric', month: 'long', day: 'numeric',
}).format(new Date(date));
