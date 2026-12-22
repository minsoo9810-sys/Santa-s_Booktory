// 산타를 누른 직후에는 포장 상자를, 선물이 저장된 뒤에는 도서와 산타의 편지를 보여 줍니다.
import { useRef, useState } from 'react';
import { BookInfo } from './BookInfo';
import { Dialog } from './Dialog';
import { Icon } from './Icon';

function GiftBox({ reveal, busy, error }) {
  // reveal은 부모가 넘겨 준 실제 열기 콜백입니다. 상자 모양은 아래 요소를 CSS로 겹쳐 만듭니다.
  return <div className="gift-box">
    <div className="gift-art" aria-hidden="true">
      <span className="star star-left">✦</span><span className="star star-right">✧</span>
      <div className="present"><i className="bow left"/><i className="bow right"/><i className="gift-lid"/>
        <i className="gift-body"/><i className="gift-ribbon"/></div>
    </div>
    <h3>산타가 책을 가져왔어요!</h3>
    {error && <p className="error" role="alert">{error}</p>}
    <button className="button primary" disabled={busy} onClick={reveal}>
      <Icon name="gift" size={19}/>{busy ? '선물을 여는 중…' : '선물 열기'}
    </button>
  </div>;
}

export function GiftDialog({ gift, alreadySaved, reveal, redraw, save, showShelf, close }) {
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const requestActive = useRef(false);

  // operation에는 아직 실행하지 않은 함수가 들어옵니다. run이 클릭 잠금을 건 뒤 직접 호출합니다.
  // busy는 화면에 '책을 고르는 중' 등을 보여 주고, ref는 React의 다음 렌더 전 중복 클릭까지 막습니다.
  async function run(action, operation) {
    if (requestActive.current) return;
    requestActive.current = true;
    setBusy(action);
    setError('');
    try {
      await operation();
    } catch (failure) {
      setError(failure.message);
    } finally {
      requestActive.current = false;
      setBusy('');
    }
  }

  return <Dialog label={gift ? '산타의 책 선물' : '선물 열기'} close={close}>
    {/* busy가 문자열이므로 !!busy로 참/거짓으로 바꿔 보조 기술에 정확한 처리 상태를 알립니다. */}
    {gift ? <div className="book-detail" aria-busy={!!busy}>
      <p className="eyebrow">산타의 책 선물</p>
      <BookInfo book={gift.book}/>
      <blockquote className="santa-message"><strong>산타의 한마디</strong><p>{gift.message}</p></blockquote>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="detail-actions gift-actions">
        <button className="button outline" disabled={!!busy} onClick={() => run('redraw', redraw)}>
          <Icon name="repeat" size={16}/>{busy === 'redraw' ? '다른 책을 고르는 중…' : '산타의 책 선물 다시 받기'}
        </button>
        <button className="button primary" disabled={!!busy}
          onClick={alreadySaved ? showShelf : () => run('save', save)}>
          <Icon name={alreadySaved ? 'arrow' : 'bookmark'} size={18}/>
          {alreadySaved ? '내 책장으로' : busy === 'save' ? '책장에 담는 중…' : '읽고 싶은 책에 담기'}
        </button>
      </div>
    </div> : <GiftBox reveal={() => run('reveal', reveal)} busy={!!busy} error={error}/>}
  </Dialog>;
}
