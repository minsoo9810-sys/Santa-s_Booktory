// 로그인, 회원가입, 로그아웃 폼 관리

import { useState } from "react";
import { asset } from "../data";
import { Icon } from "../components/Icon";

// ------------------- 수정: 경로에서 받은 초기 회원가입 상태 -------------------
export function AccountPage({ adapter, session, onSession, initialRegister = false, onAuthModeChange }) {
  const [register, setRegister] = useState(initialRegister);
  // ------------------- 수정 끝 -------------------
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function act(evt) {
    // 로그인, 회원가입, 로그아웃 분기
    // html의 form 태그로 기본 form을 제출하는 대신 JS에서 Django에 ID, PW 전송 및 응답 받음
    evt.preventDefault(); // 기본 form 제출은 페이지 전체를 이동 또는 갱신하므로 preventDefault
    if (busy) return; // 요청 진행 중
    const fields = Object.fromEntries(new FormData(evt.currentTarget)); // 제출하는 순간 모든 입력값을 한번에 가져옴

    if (register && fields.password !== fields.confirm) {
      setError("비밀번호가 서로 다릅니다.");
      return;
    }
    setBusy(true);
    setError("");

    try {
      // 이미 로그인된 화면은 로그아웃만, 아니라면 같은 POST API에 로그인/가입을 보냅니다.
      const result = session.username
        ? await adapter.signOut()
        : await adapter.signIn({
            action: register ? "register" : "login",
            username: fields.username,
            password: fields.password,
          });
      onSession(result); // 세션 갱신
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

    // return이 분기에 따라 갈림
    if (session.username) {
      return (
        <div className="inner account-page">
          <a className="back-link" href="#/shelf">
            <Icon name="back" size={17} />내 책장
          </a>
          <form className="paper account-card" onSubmit={act}>
            <h1>계정</h1>
            <p>{session.username}</p>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <button className="button outline" disabled={busy}>
              로그아웃
            </button>
          </form>
        </div>
      );
    }

    return (
      <div className="entrance">
        <div className="entrance-art" aria-hidden="true">
          <img src={asset("art/home-reading-nook.webp")} alt="" />
        </div>
        <section className="entrance-panel" aria-labelledby="account-heading">
          <form className="account-card entrance-form" onSubmit={act}>
            <h1 id="account-heading">{register ? "회원가입" : "로그인"}</h1>
            <label>
              아이디
              <input
                autoComplete="username"
                name="username"
                maxLength={150}
                required
              />
            </label>
            {/* key를 바꾸면 브라우저의 비밀번호 입력을 새 요소로 만들어 로그인/가입 사이에서 초기화합니다. */}
            <label>
              비밀번호
              <input
                key={register ? "register" : "login"}
                type="password"
                autoComplete={register ? "new-password" : "current-password"}
                name="password"
                maxLength={128}
                minLength={register ? 8 : undefined}
                required
                aria-describedby={register ? "password-rule" : undefined}
              />
              {register && (
                <span className="field-help" id="password-rule">
                  8자 이상 입력해 주세요.
                </span>
              )}
            </label>
            {register && (
              <label>
                비밀번호 확인
                <input
                  type="password"
                  autoComplete="new-password"
                  name="confirm"
                  maxLength={128}
                  required
                />
              </label>
            )}
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <button className="button primary" disabled={busy}>
              {register ? "가입하고 로그인" : "로그인"}
            </button>
            <div className="auth-switch">
              <span>{register ? "이미 계정이 있나요?" : "처음이신가요?"}</span>
              <button
                className="button text-button"
                type="button"
                disabled={busy}
                onClick={() => {                  // ------------------- 수정: 로그인/회원가입 전환 시 주소도 갱신 -------------------
                  if (onAuthModeChange) {
                    onAuthModeChange(!register);
                  } else {
                    setRegister(!register);
                  }
                  setError("");
                  // ------------------- 수정 끝 -------------------
                }}
              >
                {register ? "로그인으로 돌아가기" : "회원가입"}
              </button>
            </div>
          </form>
        </section>
      </div>
    );
  }

