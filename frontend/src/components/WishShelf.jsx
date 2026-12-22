// 책등은 선택 버튼이고, 책 소개는 같은 섹션의 별도 패널에서 열립니다.
import { useId, useState } from 'react';
import { asset } from '../data';
import { BookInfo } from './BookInfo';
import { Icon } from './Icon';

const spineArt = {
  slim: [1, 2],
  normal: [3, 4, 5],
  thick: [6, 7],
};

// 높이는 책이 추가/제거되어도 그대로 유지되도록 순서가 아니라 DB의 책 ID로 계산합니다.
// 폭은 쪽수, 높이는 장정에 따라 달라 보이게 두 기준을 분리합니다.
const spineHeights = [139, 172, 153, 191, 164, 182, 147, 198, 176, 158, 186];

function spineStyle(book) {
  // 중첩 삼항식은 많은 쪽수, 적은 쪽수, 그 외의 세 경우를 폭 종류 하나로 변환합니다.
  const size = book.page_count >= 350 ? 'thick'
    : book.page_count > 0 && book.page_count < 200 ? 'slim' : 'normal';
  const options = spineArt[size];
  // %는 나머지입니다. ID가 커져도 배열 길이 안의 인덱스로 반복되어 같은 책은 같은 장정을 고릅니다.
  const design = options[book.id % options.length];
  const height = spineHeights[book.id % spineHeights.length];
  return { size, height, image: asset(`art/spine-${design}.webp`) };
}

export function WishShelf({ books, selectedId, selectBook, removeBook, writeAbout }) {
  // useId로 버튼(aria-controls)과 소개 패널(id)이 같은 HTML ID를 참조하도록 연결합니다.
  const panelId = useId();
  const headingId = useId();
  const [removingId, setRemovingId] = useState(null);
  const [error, setError] = useState(null);
  const selected = books.find((book) => book.id === selectedId);

  async function removeSelected() {
    // 요청 중인 ID를 남기면 책을 지우는 동안 사용자가 다른 책을 눌러도 오류가 원래 책에 붙습니다.
    if (removingId !== null) return;
    setRemovingId(selected.id);
    setError(null);
    try {
      await removeBook(selected);
    } catch (failure) {
      setError({ id: selected.id, message: failure.message });
    } finally {
      setRemovingId(null);
    }
  }

  return <section className="shelf-section wish-section" aria-labelledby="wish-heading">
    <h2 id="wish-heading">읽고 싶은 책</h2>
    <div className={`wish-layout${selected ? ' has-selection' : ''}`}>
      <div className="wish-shelf" style={{ backgroundImage: `url("${asset('art/bookshelf.webp')}")` }}>
        {books.length ? <ul className="wish-row">
          {books.map((book) => {
            // 구조 분해로 함수가 돌려준 속성을 꺼냅니다. key는 배열 위치가 바뀌어도 같은 책을 식별합니다.
            const { size, height, image } = spineStyle(book);
            const pressed = book.id === selectedId;
            return <li key={book.id}>
              <button className={`wish-book wish-book--${size}`} type="button" title={book.title} aria-label={`${book.title} 소개 보기`}
                aria-pressed={pressed} aria-controls={selected ? panelId : undefined}
                onClick={() => { selectBook(pressed ? null : book.id); setError(null); }}
                style={{ backgroundImage: `url("${image}")`, '--spine-height': `${height}px` }}>
                <span>{book.title}</span>
              </button>
            </li>;
          })}
        </ul> : <p className="wish-empty">산타에게 받은 책을 여기에 담을 수 있어요.</p>}
        <img className="shelf-lantern" src={asset('art/home-lantern.webp')} alt="" aria-hidden="true"/>
      </div>
      {/* selected가 있을 때만 같은 패널을 그립니다. 오른쪽/아래 배치는 CSS 미디어 쿼리가 정합니다. */}
      {selected && <aside className="paper shelf-detail" id={panelId} aria-labelledby={headingId}>
        <button className="icon-button shelf-detail-close" aria-label="책 소개 닫기" onClick={() => selectBook(null)}>
          <Icon name="x" size={16}/>
        </button>
        <BookInfo key={selected.id} book={selected} headingId={headingId}/>
        {error?.id === selected.id && <p className="error" role="alert">{error.message}</p>}
        <div className="detail-actions">
          <button className="button outline" onClick={removeSelected} disabled={removingId !== null}>
            <Icon name="trash" size={16}/>책장에서 빼기
          </button>
          <button className="button primary" onClick={() => writeAbout(selected)}>
            <Icon name="pen" size={17}/>이 책을 읽었어요
          </button>
        </div>
      </aside>}
    </div>
  </section>;
}
