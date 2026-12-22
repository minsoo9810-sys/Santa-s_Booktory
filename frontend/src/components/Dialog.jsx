// HTML dialog에 포커스 가두기와 Escape 처리를 맡기고, React에서 열림 상태를 관리합니다.
import { useEffect, useId, useRef } from 'react';
import { Icon } from './Icon';

export function Dialog({ children, close, label }) {
  // children은 <Dialog>와 </Dialog> 사이에 넘긴 JSX입니다. 내부가 선물 상자든 책 정보든 같은 틀에 들어갑니다.
  const ref = useRef(null);
  const labelId = useId();
  useEffect(() => {
    // 렌더가 끝난 뒤 실제 DOM이 ref.current에 들어오므로 이 시점에 showModal()을 호출합니다.
    const element = ref.current;
    element.showModal();
    return () => { if (element.open) element.close(); };
  }, []);
  return <dialog aria-labelledby={labelId} ref={ref} className="dialog" onCancel={(event) => { event.preventDefault(); close(); }}
    onClick={(event) => {
      // target은 클릭된 자식, currentTarget은 이 핸들러가 붙은 dialog입니다. 내부 버튼과 배경 클릭을 구분합니다.
      if (event.target !== event.currentTarget) return;
      const rect = event.currentTarget.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) close();
    }}>
    <h2 id={labelId} className="sr-only">{label}</h2>
    <button className="icon-button close" aria-label="닫기" type="button" onClick={close}><Icon name="x"/></button>
    {children}
  </dialog>;
}

