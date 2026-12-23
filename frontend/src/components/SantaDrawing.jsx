import { useRef, useState } from 'react';
import { asset, interiorPoint } from '../data';

export function SantaDrawing({ entry, hint, onHit, onMiss }) {

  const { image, santa_polygon: polygons } = entry.illustration;

  // 기존 단일 산타 및 새로운 다중 산타 좌표 모두 지원
  const instances = !polygons?.length
    ? []
    : typeof polygons[0][0][0] === 'number'
      ? [polygons]
      : polygons;

  const [imageError, setImageError] = useState(false);
  const canvasRef = useRef(null);

  // 호버링 가능 여부와 클릭 가능 여부를 분리
  const hoverable = instances.length > 0 && !imageError;
  const clickable = hoverable && !entry.gift;

  function onPathClick(event, rings) {

    event.stopPropagation();

    // 선물을 이미 받았다면 클릭 이벤트 종료
    if (!clickable) return;

    const rect = canvasRef.current.getBoundingClientRect();

    // 클릭한 산타의 개별 Bounding Box 계산
    const xs = rings.flat().map(([x]) => x);
    const ys = rings.flat().map(([, y]) => y);

    const box = [
      Math.min(...xs),
      Math.min(...ys),
      Math.max(...xs),
      Math.max(...ys)
    ];

    const hit = event.detail
      ? {
          x: (event.clientX - rect.left) / rect.width,
          y: (event.clientY - rect.top) / rect.height
        }
      : interiorPoint(rings, box);

    if (hit) onHit(hit);
  }

  return (
    <div
      className={`drawing${hint && clickable ? ' show-hint' : ''}`}
      ref={canvasRef}
      onClick={() => clickable && onMiss()}
    >

      {imageError
        ? <p className="error drawing-error">
            삽화를 불러오지 못했어요.
          </p>
        : <img
            src={asset(image)}
            alt={`${entry.book_title} 독서록 삽화`}
            onError={() => setImageError(true)}
          />
      }

      {/* 선물 획득 후에도 SVG 오버레이 유지 */}
      {hoverable && (
        <svg
          className="hunt-overlay"
          viewBox="0 0 1000 1000"
          preserveAspectRatio="none"
        >

          {/* 산타마다 독립적인 SVG path 생성 */}
          {instances.map((rings, index) => {

            const shape = rings.map((ring) =>
              'M ' + ring.map(([x, y]) =>
                `${x * 1000} ${y * 1000}`
              ).join(' L ') + ' Z'
            ).join(' ');

            return (
              <path
                key={index}
                className="hunt-target"
                d={shape}
                fillRule="evenodd"

                role={clickable ? 'button' : undefined}
                tabIndex={clickable ? 0 : undefined}

                aria-label={
                  clickable
                    ? `삽화 속 산타 ${index + 1} 찾기`
                    : undefined
                }

                aria-hidden={!clickable}

                style={{
                  cursor: clickable ? 'pointer' : 'default'
                }}

                onClick={(event) => onPathClick(event, rings)}

                onKeyDown={clickable ? (event) => {
                  if (
                    event.key === 'Enter'
                    || event.key === ' '
                  ) {
                    event.preventDefault();
                    onPathClick(event, rings);
                  }
                } : undefined}
              />
            );
          })}
        </svg>
      )}
    </div>
  );
}