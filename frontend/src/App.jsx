import { useState, useEffect, useRef } from "react"; // useRef : 값이 변경될 때마다 리렌더링하지 않는다. 컴포넌트가 리렌더링되어도 값을 유지한다.
import {
  asset,
  connect,
  emptyForm,
  localWrite,
  newRequestId,
  readDraft,
} from "./data";
import { GiftDialog } from "./components/GiftDialog";
import { Header } from "./components/Header";
import { Icon } from "./components/Icon";
import { AccountPage } from "./pages/AccountPage";
import { LogPage } from "./pages/LogPage";
import { ShelfPage } from "./pages/ShelfPage";
import { WritePage } from "./pages/WritePage";

// URL 경로를 배열로 반환한다.http://localhost:5173/#/logs/3 => ["logs", "3"]
// window.location.hash가 #구간부터 딴 뒤, .slice(1).split('/') 인덱스 1번부터 보고 / 기준으로 분할한다. .filter(Boolean)은 조건을 만족하는것만 남기기 때문에 ""는 배열에 저장하지 않음
const currentRoute = () =>
  window.location.hash.slice(1).split("/").filter(Boolean);
// url 경로의 # 뒤를 path로 변경하여 Routing
const go = (path) => {
  window.location.hash = path;
};
// 아직 제출하지 않은 독서록에 임시저장하기 위한 키
// session은 로그인한 사용자 정보를 담은 객체다.
const draftKey = ({ session }) =>
  `santa-draft-server-${session.username || "guest"}`;
// url 경로 상의 도서데이터 ID와 DRF에서 받아온 도서데이터 ID를 비교
const sameId = (entry, id) => String(entry.id) === String(id);
// 비동기. 원하는 시간만큼 대기시킴
const wait = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

function addUnseen(current, fromServer) {
  /* DRF 서버에서 받아온 독서록 데이터에서 이미 React가 가지고 있는 데이터는 제외하고 추가하는 함수 */
  const ids = new Set(current.map(({ id }) => id)); // Set는 집합.
  return [...current, ...fromServer.filter(({ id }) => !ids.has(id))]; // 기존 데이터 + 없었던 데이터
}

function updateIllustration(entries, result) {
  // entries: React 상의 독서록 배열, result: 삽화 생성 요청 후 서버에서 받은 독서록 데이터
  /* 삽화 요청 후 만들어진 그림을 독서록 객체의 illustration의 value로 할당한다. */
  return entries.map((entry) =>
    entry.id === result.id
      ? { ...entry, illustration: result.illustration, gift: result.gift }
      : entry,
  );
}

export default function App() {
  const [connection, setConnection] = useState(null); // 서버 연결 및 로그인 세션 정보
  const [connectionError, setConnectionError] = useState(false); // 서버 연결 실패 여부
  const [connectionAttempt, setConnectionAttempt] = useState(0); // 서버 재연결 카운터
  const [route, setRoute] = useState(currentRoute); // URL 경로 배열. currentRoute 사용.
  const [form, setForm] = useState(emptyForm); // 현재 독서록 입력 폼
  const [logs, setLogs] = useState([]); // 전체 독서록 목록 (갤러리)
  const [saved, setSaved] = useState([]); // 읽고 싶은 책 목록 (선반)
  const [libraryError, setLibraryError] = useState(""); // 갤러리 및 선반 조회 실패 시 오류 메시지
  const [loadingLibrary, setLoadingLibrary] = useState(true); // 선반 로딩 여부
  const [formError, setFormError] = useState(""); // 독서록 작성 및 제출에서 발생한 오류 메시지
  const [submitting, setSubmitting] = useState(false); // 독서록 서버 전송 여부
  const [jobs, setJobs] = useState({}); // 독서록 ID 별 삽화 생성 작업의 진행 상태
  const [jobErrors, setJobErrors] = useState({}); // jobs의 오류 정보
  const [giftDialog, setGiftDialog] = useState(null); // 산타의 선물. null이면 팝업이 닫힌 상태.
  const [selectedBook, setSelectedBook] = useState(null); // 사용자가 선택한 도서의 정보
  const [toast, setToast] = useState(""); // 토스트 메시지.
  // toast message : 화면의 일부에 잠깐 나타났다가 자동으로 사라지는 짧은 알림 UI. 예: "책장에 담았어요!"

  // ref.current를 바꿔도 화면은 다시 그려지지 않습니다. 중복 클릭 방지와 이전 요청의 식별에 적합합니다.
  // 상태가 다음 렌더까지 기다리는 동안에도 ref는 즉시 업데이트됩니다.
  const inFlight = useRef(new Set()); // 현재 진행 중인 요청 집합. 중복 실행 방지.
  const submitLock = useRef(false); // 독서록 중복 제출(클릭) 방지.
  const requestId = useRef(null); // 요청 구분 위한 고유 식별자 보관
  const currentConnection = useRef(null); // 마지막 서버 연결, 세션 정보 보관. 비동기 요청 중 중복 연결 방지.
  const main = useRef(null); // HTML main 요소. 스크롤 이동, 포커스 제어 용.

  // ?.는 아직 연결·세션이 없어도 예외 대신 undefined를 돌려줍니다. 아래 로그인 확인에 그대로 쓸 수 있습니다.
  const adapter = connection?.adapter; // 백엔드와 API 통신하는 객체
  const session = connection?.session; // 로그인한 사용자 세션 정보
  const [page = "shelf", id] = route; // 현재 페이지 이름, 현재 대상 데이터 ID
  const signedIn = Boolean(session?.username); // 로그인 여부
  const activeLog =
    page === "log" ? logs.find((entry) => sameId(entry, id)) : null; // 현재 보고 있는 독서록 데이터
  // .find는 배열에서 조건을 만족하는 첫 요소를 반환한다.
  const activeJob = activeLog && jobs[activeLog.id]; // 현재 보고 있는 독서록의 삽화 생성 작업의 진행 상태
  const jobError = activeLog && jobErrors[activeLog.id]; // 현재 보고 있는 독서록의 jobs 오류 정보
  const giftEntry =
    giftDialog && logs.find((entry) => entry.id === giftDialog.id); // 현재 산타 선물 팝업 상에

  useEffect(() => {
    /* 세션 조회. 최초 렌더, 다시 연결에만 실행 */
    let active = true; // 요청이 유효한가
    connect()
      .then((result) => {
        if (!active) return;
        currentConnection.current = result; // 최신 연결 정보 저장
        setForm(readDraft(draftKey(result))); // 작성 중이던 독서록 임시저장본 복구
        setConnection(result); // 연결 상태 갱신
      })
      .catch(() => {
        if (active) setConnectionError(true);
      }); // catch는 실패 시!
    return () => {
      active = false;
    };
  }, [connectionAttempt]);

  useEffect(() => {
    /* 주소창의 해시 경로가 변경될 때 페이지 이동 */
    const onRoute = () => {
      setRoute(currentRoute()); // 화면 갱신
      setGiftDialog(null); // 선물 팝업창 닫기
      window.scrollTo(0, 0); // 스크롤 최상단으로
      main.current?.focus({ preventScroll: true }); // main 요소에 포커스 부여
    };

    window.addEventListener("hashchange", onRoute); // 주소창의 hash가 변경될 때마다 onRoute 실행
    // 마운트 될때, 즉 처음에 웹사이트를 실행할 때 onRoute를 이벤트 리스너로 등록한다. 이후 매번 웹사이트를 불러오는게 아니라 라우팅을 한다.
    return () => window.removeEventListener("hashchange", onRoute);
    // 언마운트, 즉 App 컴포넌트가 제거될 때에야 onRoute를 이벤트 리스너에서 제거한다.
  }, []);

  useEffect(() => {
    /* 서버에서 로그인한 사용자의 도서 정보를 불러온다. */
    if (!connection?.session.username) return;
    let active = true;
    Promise.all([connection.adapter.logs(), connection.adapter.wishlist()])
      // Promise.all() 여러 비동기 요청들을 요청하고 전부 완료될 때까지 기다림
      .then(([entries, books]) => {
        if (!active) return;
        setLogs((current) => addUnseen(current, entries));
        setSaved((current) => addUnseen(current, books));
      })
      .catch((error) => {
        if (active) setLibraryError(error.message);
      })
      .finally(() => {
        if (active) setLoadingLibrary(false);
      });
    return () => {
      active = false;
    };
  }, [connection]);

  useEffect(() => {
    /* 생성중인 삽화가 완성됐는지 0.5초마다 확인 */
    if (
      !activeLog ||
      activeJob ||
      jobError ||
      activeLog.illustration.status !== "pending" ||
      !activeLog.illustration.started
    )
      return;
    let active = true;
    const timer = setTimeout(() => {
      adapter
        .log(activeLog.id)
        .then((result) => {
          if (active) setLogs((entries) => updateIllustration(entries, result));
        })
        .catch((error) => {
          if (active)
            setJobErrors((old) => ({ ...old, [activeLog.id]: error.message }));
        });
    }, 500);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [activeLog, activeJob, adapter, jobError]);

  useEffect(() => {
    /* 알림 메시지를 3.3초 뒤에 자동 제거 */
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 3300);
    return () => clearTimeout(timer);
  }, [toast]);

  function storeDraft(nextForm) {
    /* 현재 독서록 입력 데이터를 브라우저에 임시저장 */
    setForm(nextForm);
    try {
      localWrite(draftKey(connection), nextForm);
    } catch {
      // 임시 저장에 실패해도 지장 없음
    }
  }

  function setField(key, value) {
    /* 독서록 한 자 한 자 입력할 때마다 임시저장 */
    requestId.current = null;
    storeDraft({ ...form, [key]: value });
  }

  async function generate(entry, regenerate = false) {
    /* 독서록을 기반으로 AI 삽화 생성 요청. 완료될 때까지 진행 상태를 확인. */
    // entry: 독서록 객체. regenerate: 삽화 재생성 여부.
    if (inFlight.current.has(entry.id)) return; // 이미 삽화 생성 중이면 함수 종료.
    const owner = connection; // 생성 도중 유저가 로그아웃하는 상황 대비
    // 현재 진행 요청, 현재 작업 중 독서록 id의 삽화 생성 여부
    inFlight.current.add(entry.id);
    setJobs((old) => ({ ...old, [entry.id]: true }));
    setJobErrors((old) => ({ ...old, [entry.id]: "" }));
    try {
      const options = regenerate
        ? { regenerate: true, revision: entry.illustration.revision }
        : {};
      // 최초 실행, 재실행 여부. revision : 현재 삽화 번호
      let result = await adapter.illustrate(entry.id, options); // 서버 응답 기다림
      while (currentConnection.current === owner) {
        // 삽화가 완성됐는지 확인
        const snapshot = result;
        setLogs((entries) => updateIllustration(entries, snapshot));
        if (
          result.illustration.status !== "pending" ||
          !result.illustration.started
        )
          break;
        await wait(500);
        if (currentConnection.current !== owner) break;
        result = await adapter.log(entry.id);
      }
    } catch (error) {
      if (currentConnection.current === owner)
        setJobErrors((old) => ({ ...old, [entry.id]: error.message }));
    } finally {
      // 중복 요청 방지 해제
      inFlight.current.delete(entry.id);
      if (currentConnection.current === owner)
        setJobs((old) => ({ ...old, [entry.id]: false }));
    }
  }

  async function submit(event) {
    /* 독서록을 백엔드 서버에 제출, DB 상의 독서록을 화면에 반영, 제출한 독서록 기반으로 삽화 생성을 시작하는 함수 */
    event.preventDefault(); // 새로고침 방지
    if (submitLock.current) return; // 중복 제출 확인
    const values = Object.fromEntries(
      Object.entries(form).map(([key, value]) => [key, value.trim()]),
    ); // 폼 입력값 trim
    if (!values.book_title || !values.book_author || !values.content) {
      // 공백 금지
      setFormError("책 제목과 지은이, 독서 감상을 입력해 주세요.");
      return;
    }
    submitLock.current = true; // 중복 제출 방지
    setSubmitting(true);
    setFormError("");
    try {
      // 서버에 독서록 저장을 요청
      requestId.current ||= newRequestId();
      // ||=는 현재 값이 없을 때만 오른쪽을 계산해 대입합니다. 따라서 중복 저장을 방지합니다.
      const entry = await adapter.create({
        ...values,
        request_id: requestId.current,
      });
      if (currentConnection.current !== connection) return;
      setLogs((entries) => [
        entry,
        ...entries.filter((item) => item.id !== entry.id),
      ]);
      storeDraft(emptyForm);
      requestId.current = null;
      go(`/log/${entry.id}`);
      if (entry.illustration.status === "pending") void generate(entry);
      // void : generate의 Promise를 기다리지 않음
    } catch (error) {
      if (currentConnection.current === connection) setFormError(error.message);
    } finally {
      submitLock.current = false; // 중복 제출 방지 해제
      setSubmitting(false);
    }
  }

  function showShelf(bookId) {
    /* 산타 선물 -> 팝업 자동 닫기 -> 내 책장 이동하기 */
    setSelectedBook(bookId);
    setGiftDialog(null);
    go("/shelf");
  }

  async function updateGift(entry, pendingGift) {
    /* 산타 선물 열기(다시 뽑기도 포함) */
    const gift = await pendingGift;
    if (currentConnection.current === connection) {
      setLogs((entries) =>
        entries.map((item) =>
          item.id === entry.id ? { ...item, gift } : item,
        ),
      );
    }
  }

  async function saveGift(book) {
    /* 산타 선물 저장 -> 선반으로 이동 */
    const persisted = await adapter.save(book);
    if (currentConnection.current !== connection) return;
    // some은 조건을 만족하는 항목이 하나라도 있는지 검사합니다. 저장 요청을 반복해도 책등은 한 번만 추가합니다.
    setSaved((old) =>
      old.some(({ id }) => id === persisted.id) ? old : [persisted, ...old],
    );
    // .some() : 하나라도 조건을 만족하면 true
    showShelf(persisted.id);
    setToast("읽고 싶은 책에 담았어요.");
  }

  async function removeBook(book) {
    /* 선반에서 책 삭제가 완료될때까지 대기 후 갱 */
    await adapter.remove(book);
    if (currentConnection.current !== connection) return;
    setSaved((old) => old.filter(({ id }) => id !== book.id));
    setSelectedBook((current) => (current === book.id ? null : current));
    setToast("책장에서 뺐어요.");
  }

  function writeAbout(book) {
    /* 선반에 담긴 책의 독서록을 바로 작성 */
    requestId.current = null;
    setFormError("");
    storeDraft({
      ...emptyForm,
      book_title: book.title,
      book_author: book.author,
    });
    go("/write");
  }

  function switchSession(nextSession) {
    /* 로그인, 로그아웃 등 세션 변경 시 기존 정보 초기화 후 새 세션으로 전환 */
    const next = { adapter, session: nextSession };
    currentConnection.current = next;
    setForm(readDraft(draftKey(next)));
    requestId.current = null;
    setFormError("");
    setJobs({});
    setJobErrors({});
    setLogs([]);
    setSaved([]);
    setGiftDialog(null);
    setSelectedBook(null);
    setLoadingLibrary(true);
    setLibraryError("");
    setConnection(next);
    // ------------------- 수정: 로그아웃 시 로그인 화면으로 이동 -------------------
    go(nextSession.username ? "/shelf" : "/account");
    // ------------------- 수정 끝 -------------------
  }

  // ------------------- 수정: 최초 비로그인 접속 시 인형극 랜딩페이지 -------------------
  // Vite의 publicDir가 ../shared/public이므로 해당 HTML은 BASE_URL 아래에 제공됩니다.
  if (connection && !signedIn && route.length === 0) {
    return (
      <iframe
        src={`${import.meta.env.BASE_URL}Santa_Booktory_Tutorial.html`}
        title="산타의 서재 소개"
        style={{
          position: "fixed",
          inset: 0,
          width: "100%",
          height: "100%",
          border: "none",
          display: "block",
        }}
      />
    );
  }
  // ------------------- 수정 끝 -------------------

  return (
    <>
      <div
        className="app"
        style={{
          "--room-paper": `url("${asset("art/home-wallpaper.webp")}")`,
          "--walnut-grain": `url("${asset("art/home-walnut.webp")}")`,
        }}
      >
        <a
          href="#main-content"
          className="skip-link"
          onClick={(evt) => {
            evt.preventDefault();
            main.current?.focus();
          }}
        >
          본문으로
        </a>
        <Header page={page} username={session?.username} />
        <main id="main-content" className="site-main" ref={main} tabIndex={-1}>
          {connectionError && (
            <div className="inner connection-alert" role="alert">
              <p>서버에 연결하지 못했어요.</p>
              <button
                className="button outline"
                onClick={() => {
                  setConnectionError(false);
                  setConnectionAttempt((prev) => prev + 1);
                }}
              >
                다시 연결하기
              </button>
            </div>
          )}
          {!connection && !connectionError && (
            <p className="inner room-status" role="status">
              서재의 문을 여는 중이에요.
            </p>
          )}
          {/* ------------------- 수정: #/register 접근 시 회원가입 화면부터 표시 ------------------- */}
          {connection && (!signedIn || page === "account") && (
            <AccountPage
              key={session.username || page}
              adapter={adapter}
              session={session}
              onSession={switchSession}
              initialRegister={page === "register"}
              onAuthModeChange={(register) =>
                go(register ? "/register" : "/account")
              }
            />
          )}
          {/* ------------------- 수정 끝 ------------------- */}
          {signedIn && page === "write" && (
            <WritePage
              form={form}
              setField={setField}
              submit={submit}
              busy={submitting}
              error={formError}
            />
          )}
          {signedIn && page === "shelf" && !loadingLibrary && !libraryError && (
            <ShelfPage
              entries={logs}
              books={saved}
              selectedId={selectedBook}
              selectBook={setSelectedBook}
              removeBook={removeBook}
              writeAbout={writeAbout}
            />
          )}
          {signedIn && activeLog && (
            <LogPage
              key={activeLog.id}
              entry={activeLog}
              locked={activeJob}
              error={jobError}
              generate={(regenerate) => generate(activeLog, regenerate)}
              openGift={(hit) =>
                setGiftDialog({
                  id: activeLog.id,
                  hit: hit && {
                    ...hit,
                    revision: activeLog.illustration.revision,
                  },
                })
              }
            />
          )}
          {signedIn &&
            (page === "log" || page === "shelf") &&
            loadingLibrary &&
            !activeLog && (
              <p className="inner room-status" role="status">
                책장과 액자들을 불러오는 중이에요.
              </p>
            )}
          {signedIn &&
            (page === "log" || page === "shelf") &&
            libraryError &&
            !activeLog && (
              <p className="inner room-status error" role="alert">
                {libraryError}
              </p>
            )}
          {signedIn &&
            page === "log" &&
            !activeLog &&
            !loadingLibrary &&
            !libraryError && (
              <div className="inner room-status">
                <p>독서록을 찾을 수 없어요.</p>
                <a className="button outline" href="#/shelf">
                  내 책장
                </a>
              </div>
            )}
          {signedIn && !["write", "account", "shelf", "log"].includes(page) && (
            <div className="inner room-status">
              <p>찾으시는 페이지가 없어요.</p>
              <a className="button outline" href="#/shelf">
                내 책장
              </a>
            </div>
          )}
        </main>
        {giftEntry && (
          <GiftDialog
            key={giftEntry.id}
            gift={giftEntry.gift}
            alreadySaved={saved.some(
              (book) => book.id === giftEntry.gift?.book.id,
            )}
            reveal={() =>
              updateGift(giftEntry, adapter.draw(giftEntry.id, giftDialog.hit))
            }
            redraw={() =>
              updateGift(
                giftEntry,
                adapter.redraw(giftEntry.id, giftEntry.gift.revision),
              )
            }
            save={() => saveGift(giftEntry.gift.book)}
            showShelf={() => showShelf(giftEntry.gift.book.id)}
            close={() => setGiftDialog(null)}
          />
        )}
        <div className={toast ? "toast" : "sr-only"} role="status">
          {toast && (
            <>
              <Icon name="check" size={18} />
              {toast}
            </>
          )}
        </div>
      </div>
    </>
  ); // tabIndex는 탭키 허용 여부. -1은 탭키 비허용. giftDialog는 팝업이므로 직접 서버를 건드리지 않도록 콜백 함수를 전달
}
