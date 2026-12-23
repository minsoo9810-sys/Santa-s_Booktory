// 동일한 도서 정보를 선물 팝업과 책장 오른쪽 패널에 재사용합니다.
import { useState } from 'react';
import { asset } from '../data';
import { Icon } from './Icon';

function BookCover({ book }) {
  const [broken, setBroken] = useState(false);

  // URL이 있어도 이미지 다운로드는 실패할 수 있습니다. onError가 보이는 내용을 표지 자리표시자로 바꿉니다.
  return book.cover && !broken
    ? <img className="cover" src={asset(book.cover)} alt={`${book.title} 표지`} onError={() => setBroken(true)}/>
    : <span className="cover cover-placeholder"><Icon name="book" size={27}/>{book.title}</span>;
}

export function BookInfo({ book, headingId }) {
  // key에 책 ID를 넣으면 다른 책을 고르는 순간 이전 표지의 broken 상태가 초기화됩니다.
  // headingId는 선반에서 이 책의 제목을 패널의 접근 가능한 이름으로 쓸 때 전달됩니다.
  return <div className="detail-main">
    <BookCover key={book.id} book={book}/>
    <div className="book-meta">
      {book.category && <p className="category">{book.category}</p>}
      <h3 id={headingId}>{book.title}</h3>
      <p className="byline">{book.author}{book.page_count ? ` · ${book.page_count}쪽` : ''}</p>
      {book.description && <p className="book-description">{book.description}</p>}
      {book.topic && <p className="book-topic">{book.topic}</p>}
    </div>
  </div>;
}
