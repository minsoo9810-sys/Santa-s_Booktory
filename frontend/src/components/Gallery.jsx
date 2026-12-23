// 독서록 하나를 액자와 제목표로 표시하고, book reaction을 세 가지 프레임으로 연결합니다.
import { useState } from "react";
import { asset, reactions, shortDate } from "../data";
import { Icon } from "./Icon";
import { ExportGallery } from "./ExportGallery";

function GalleryArtwork({ illustration, title, frame }) {
  // 이미지 로딩에 실패했을 때 같은 틀 안에 텍스트를 표시합니다. lazy는 화면 가까이에서만 다운로드합니다.
  const [broken, setBroken] = useState(false);
  return (
    <span className={`gallery-frame gallery-frame--${frame}`}>
      {illustration.image && !broken ? (
        <img
          src={asset(illustration.image)}
          alt={`${title} 독서록 삽화`}
          loading="lazy"
          onError={() => setBroken(true)}
        />
      ) : illustration.status === "failed" ? (
        <img src="/art/generation_failed.png" alt="미안해하는 산타" />
      ) : (
        <span className="gallery-placeholder">
          <Icon name="image" size={27} />
          {illustration.status === "pending"
            ? "삽화 생성 대기 중"
            : "삽화를 열 수 없어요"}
        </span>
      )}
    </span>
  );
}

export function Gallery({ entries }) {
  return (
    <section
      className="shelf-section gallery-section"
      aria-labelledby="gallery-heading"
    >
      <h2 id="gallery-heading">읽은 책</h2>
      {entries.length ? (
        <ul className="gallery-grid">
          {entries.map((entry) => {
            // find는 일치하는 첫 평가를 고릅니다. ??는 데이터가 없을 때 '미선택'을 사용합니다.
            const reaction =
              reactions.find(({ value }) => value === (entry.reaction || "")) ??
              reactions[2];
            return (
              <li key={entry.id}>
                <a
                  className="gallery-item"
                  href={`#/log/${entry.id}`}
                  aria-label={`${entry.book_title} 독서록 열기${entry.reaction ? ` · ${reaction.label}` : ""}`}
                >
                  {/* 그림 버전이 바뀌면 key도 바뀌어 지난 이미지의 오류 상태가 새 그림에 남지 않습니다. */}
                  <GalleryArtwork
                    key={entry.illustration.revision}
                    illustration={entry.illustration}
                    title={entry.book_title}
                    frame={reaction.frame}
                  />
                  <span className="gallery-caption">
                    <strong>{entry.book_title}</strong>
                    <span>
                      {entry.book_author} ·{" "}
                      <time dateTime={entry.created_at}>
                        {shortDate(entry.created_at)}
                      </time>
                    </span>
                  </span>
                </a>
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="gallery-empty">
          <Icon name="image" size={28} />
          <p>독서록을 쓰면 삽화가 이곳에 걸려요.</p>
        </div>
      )}
      <ExportGallery entries={entries} />
    </section>
  );
}
