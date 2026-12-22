// YOLO‑E가 준 0~1 다각형을 실제 그림 비율에 맞춰 얹습니다. 클릭 결과는 Django가 다시 검증합니다.
import { useRef, useState } from 'react';
import { asset, interiorPoint } from '../data';

export function SantaDrawing({ entry, hint, onHit, onMiss }) {
  // 콜론 뒤의 이름은 서버 속성에 붙인 별칭입니다. santa_polygon을 여기서는 polygons로 읽습니다.
  const { image, santa_polygon: polygons, santa_bbox: box } = entry.illustration;
  // 여러 윤곽 배열을 SVG 경로 문자열로 변환합니다.
  // M은 시작점, L은 직선, Z는 닫힘입니다. 원본 0~1 값을 viewBox에 맞게 0~1000으로 키웁니다.
  const shape = polygons?.map((ring) => 'M ' + ring.map(([x, y]) => `${x * 1000} ${y * 1000}`).join(' L ') + ' Z').join(' ');
  const [imageError, setImageError] = useState(false);
  const canvasRef = useRef(null);
  const clickable = shape && !entry.gift && !imageError;

  function onPathClick(event) {
    // 이벤트가 바깥 그림의 onClick까지 전파되면 정상 클릭도 실패 안내를 띄우므로 여기서 전파를 멈춥니다.
    event.stopPropagation();
    const rect = canvasRef.current.getBoundingClientRect();
    // clientX와 rect.left 모두 뷰포트 기준이므로 빼면 그림 안에서의 위치입니다.
    // event.detail이 0인 키보드 동작에는 마우스 위치가 없어 내부 좌표를 계산해 사용합니다.
    const hit = event.detail
      ? { x: (event.clientX - rect.left) / rect.width, y: (event.clientY - rect.top) / rect.height }
      : interiorPoint(polygons, box);
    if (hit) onHit(hit);
  }

  return <div className={`drawing${hint ? ' show-hint' : ''}`} ref={canvasRef} onClick={() => clickable && onMiss()}>
    {imageError ? <p className="error drawing-error">삽화를 불러오지 못했어요.</p> :
      <img src={asset(image)} alt={`${entry.book_title} 독서록 삽화`} onError={() => setImageError(true)}/>}
    {/* preserveAspectRatio가 none이면 동일한 1000×1000 경로가 가로·세로 각각에 맞춰 늘어납니다.
        evenodd는 바깥 윤곽 안에 있는 구멍을 클릭 영역에서 제외합니다. */}
    {clickable && <svg className="hunt-overlay" viewBox="0 0 1000 1000" preserveAspectRatio="none">
      <path className="hunt-target" d={shape} fillRule="evenodd" role="button" tabIndex={0}
        aria-label="삽화 속 산타 찾기" onClick={onPathClick} onKeyDown={(event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            onPathClick(event);
          }
        }}/>
    </svg>}
  </div>;
}
