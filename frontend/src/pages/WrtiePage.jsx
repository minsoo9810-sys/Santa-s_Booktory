// 독서록 입력 폼..
// App.jsx의 독서록 입력 내용 임시 저장 등에 사용된다.

import { Icon } from "../components/Icon";

export function WritePage({ form, setField, submit, busy, error }) {
  return (
    <>
      <div className="inner write-page">
        <a className="back-link" href="#/shelf">
          <Icon name="back" size={17} />내 책장
        </a>
        <div className="page-heading">
          <h1>독서록 쓰기</h1>
        </div>
        <form className="paper write-form" onSubmit={submit}>
          <div className="dual-fields">
            <label>
              책 제목 <span className="required">(필수)</span>
              <input
                value={form.book_title}
                onChange={(evt) => setField("book_title", evt.target.value)}
                required={true}
                maxLength={200}
              />
            </label>
            <label>
              지은이 <span className="required">(필수)</span>
              <input
                value={form.book_author}
                onChange={(evt) => setField("book_author", evt.target.value)}
                required={true}
                maxLength={100}
              />
            </label>
          </div>
          <div>
            <label>
              독서 감상 <span className="required">(필수)</span>
              <textarea
                value={form.content}
                onChange={(evt) => setField("content", evt.target.value)}
                required={true}
                maxLength={1000}
                rows={9}
                placeholder="여기에 책을 읽은 감상과 생각을 남겨보세요."
              />
              <span className="field-count">{form.content.length} / 1,000</span>
            </label>
          </div>
          <div>
            <label>
              인상 깊은 문장 <span className="optional">(선택)</span>
              <input
                value={form.memorable_sentence}
                onChange={(evt) =>
                  setField("memorable_sentence", evt.target.value)
                }
                required={false}
                maxLength={300}
                placeholder="다시 떠올리고 싶은 구절이 있다면 적어 주세요."
              />
            </label>
          </div>
          <div>
            <p>독서 평가 (선택)</p>

            <label>
              <input
                type="radio"
                name="reaction"
                value="liked"
                checked={form.reaction === "liked"}
                onChange={(evt) => setField("reaction", evt.target.value)}
              />
              좋은 책이에요
            </label>
            <label>
              <input
                type="radio"
                name="reaction"
                value="disliked"
                checked={form.reaction === "disliked"}
                onChange={(evt) => setField("reaction", evt.target.value)}
              />
              별로였어요
            </label>
            <label>
              <input
                type="radio"
                name="reaction"
                value=""
                checked={form.reaction === ""}
                onChange={(evt) => setField("reaction", evt.target.value)}
              />
              미선택
            </label>
          </div>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <div>
            <button type="submit" className="button primary" disabled={busy}>
              <Icon name="sparkle" size={18} />
              {busy ? "독서록 저장 중…" : "독서록 저장하고 삽화 만들기"}
            </button>
          </div>
        </form>
      </div>
    </>
    // onChange이므로 값이 변할때마다 setField를 실행한다. 이 때 setField는 App.jsx에서 전달받은 함수(storeDraft).
    // submit은 App.jsx에서 submit()에 대응, DRF로 폼 입력 데이터를 전송한다.
  );
}
