import { useRef, useState } from "react";
import { toPng } from "html-to-image";
import { jsPDF } from "jspdf";
import { asset, reactions } from "../data";
import { Icon } from "./Icon";

export function ExportGallery({ entries }) {
  const [likedOnly, setLikedOnly] = useState(false);
  const exportRef = useRef(null);

  // 실제 삽화가 생성된 독서록만 선택
  const selected = entries.filter(
    (entry) =>
      entry.illustration.image && (!likedOnly || entry.reaction === "liked"),
  );

  // 갤러리를 PNG 이미지로 변환
  async function capture() {
    const node = exportRef.current;

    await Promise.all(
      [...node.querySelectorAll("img")].map((img) => img.decode()),
    );

    return await toPng(node, {
      pixelRatio: 2,
      backgroundColor: "#efe5d1",
    });
  }

  // PNG 다운로드
  async function downloadImage() {
    const image = await capture();

    const link = document.createElement("a");
    link.download = "my-gallery.png";
    link.href = image;
    link.click();
  }

  // PDF 다운로드
  async function downloadPDF() {
    const image = await capture();
    const pdf = new jsPDF();
    const { width, height } = pdf.getImageProperties(image);

    // A4 용지 안에 이미지 비율을 유지하며 배치
    const scale = Math.min(190 / width, 277 / height);

    pdf.addImage(image, "PNG", 10, 10, width * scale, height * scale);

    pdf.save("my-gallery.pdf");
  }

  return (
    <details className="export-gallery">
      <summary className="button outline export-toggle">
        <Icon name="image" size={18} />
        갤러리 내보내기
      </summary>

      <div className="export-toolbar">
        <button
          className={`button ${!likedOnly ? "primary" : "outline"}`}
          onClick={() => setLikedOnly(false)}
          aria-pressed={!likedOnly}
        >
          전체 그림
        </button>

        <button
          className={`button ${likedOnly ? "primary" : "outline"}`}
          onClick={() => setLikedOnly(true)}
          aria-pressed={likedOnly}
        >
          <Icon name="sparkle" size={18} />
          좋아요한 그림
        </button>

        <button
          className="button outline"
          onClick={downloadImage}
          disabled={!selected.length}
        >
          <Icon name="image" size={18} />
          PNG 저장
        </button>

        <button
          className="button outline"
          onClick={downloadPDF}
          disabled={!selected.length}
        >
          <Icon name="book" size={18} />
          PDF 저장
        </button>
      </div>

      <div ref={exportRef} className="export-preview">
        <h2>나의 독서 갤러리</h2>

        <ul className="gallery-grid export-grid">
          {selected.map((entry) => {
            const reaction =
              reactions.find((r) => r.value === entry.reaction) ?? reactions[2];

            return (
              <li key={entry.id}>
                <div className="gallery-item">
                  <span
                    className={`gallery-frame gallery-frame--${reaction.frame}`}
                  >
                    <img
                      src={asset(entry.illustration.image)}
                      alt={entry.book_title}
                    />
                  </span>

                  <span className="gallery-caption">
                    <strong>{entry.book_title}</strong>
                    <span>{entry.book_author}</span>
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
      </div>
    </details>
  );
}
