// 독서록 생성 대기, 삽화, 재생을 화면에 조건부 렌더링
// 그림 클릭, 선물 요청을 콜백으로 전달

import { useState } from "react";
import { DeliveryScene } from "../components/DeliveryScene";
import { Icon } from "../components/Icon";
import { SantaDrawing } from "../components/SantaDrawing";
import { reactions, shortDate } from "../data";

const issues = {
  missing_key: "삽화 생성 API 키가 설정되어 있지 않아요.",
  image_access: "이미지 요청을 거부당했어요. GMS 키 설정을 확인해 주세요.",
  image_authentication:
    "GMS가 API 키를 인증하지 못했어요 (401). .env의 GMS_API_KEY를 확인해 주세요.",
  image_permission:
    "GMS가 이미지 생성을 거부했어요 (403). 이미지 모델 접근 권한을 확인해 주세요.",
  image_limit: "이미지 생성 한도에 도달했어요. GMS 사용량을 확인해 주세요.",
  image_request:
    "이미지 요청이 거부됐어요. Django 실행 창에서 모델 설정을 확인해 주세요.",
  image_connection: "GMS 연결이 끊겼거나 응답 시간이 초과됐어요.",
  image_failed: "삽화 생성 중 문제가 생겼어요.",
  segmentation_failed:
    "그림은 완성됐어요. 산타의 위치를 확인하는 중 문제가 생겼어요.",
  santa_missed: "이번 장면에서는 산타를 찾지 못했어요.",
  interrupted: "삽화 생성이 중단됐어요.",
};
// Django 로그에 API 세부 정보가 남는다고 함

export function LogPage({ entry, generate, openGift, error, locked }) {
  const [hint, setHint] = useState(false); // 삽화 생성, 산타 탐색 안내문구
  const [miss, setMiss] = useState(false); // 산타 탐지 실패 여부
  const item = entry.illustration; // 삽화 정보 객체
  const running = locked || (item.status === "pending" && item.started); // 사용자 조작을 잠궜거나 item이 pending이면서 started일때 삽화 생성 작업 진행중으로 판단
  const canHunt = !running && !!item.santa_polygon?.length && !entry.gift; // 산타를 클릭할 수 있는지 여부
  const heading = running // 작업 진행 상태 따른 제목 문구
    ? "삽화가 오고 있어요"
    : entry.gift
      ? "산타를 찾았어요!"
      : canHunt
        ? "그림 속 산타를 찾아보세요"
        : "독서록 삽화";
  const reactionLabel = // 평가 문구
    entry.reaction &&
    reactions.find(({ value }) => value === entry.reaction)?.label;
  const previousImage = // 기존 삽화 정보. 새 생성만 실패한 경우 서버는 이전 그림과 마스크를 돌려줍니다.
    item.image &&
    item.issue &&
    !["santa_missed", "segmentation_failed"].includes(item.issue);

  function regenerate() {
    // 새 그림에서는 이전 산타 힌트와 클릭 실패 안내가 의미 없으므로 함께 비웁니다.
    setHint(false);
    setMiss(false);
    generate(true);
  }

  // 생성 중 - 종이극, 이미지 도착 - 실루엣 오버레이, 나머지 - 다시 시도 안내
  return (
    <>
      <div className="inner log-page">
        <a className="back-link" href="#/shelf">
          <Icon name="back" size={17} />내 서재
        </a>
        <div className="page-heading">
          <h1>{heading}</h1>
        </div>
        <div className="log-layout">
          <section className="paper game-card" aria-label="산타 찾기">
            {running ? (
              <DeliveryScene regenerating={!!item.image} />
            ) : item.image ? (
              <SantaDrawing
                key={item.revision}
                entry={entry}
                hint={hint}
                onHit={(hit) => {
                  setMiss(false);
                  openGift(hit);
                }}
                onMiss={() => setMiss(true)}
              />
            ) : item.status === "failed" || error ? (
              <div className="drawing">
                <img src="/art/generation_failed.png" alt="미안해하는 산타" />
              </div>
            ) : (
              <div className="pending-state no-image">
                <Icon name="image" size={31} />
                <strong>
                  {item.status === "pending"
                    ? "삽화가 아직 없어요."
                    : "그림을 펼칠 수 없어요."}
                </strong>
                {item.status === "pending" && (
                  <button
                    className="button outline"
                    onClick={() => generate(false)}
                  >
                    삽화 만들기
                  </button>
                )}
              </div>
            )}
            {!locked && item.status === "pending" && item.started && (
              <button
                className="button text-button delivery-reconnect"
                onClick={() => generate(false)}
              >
                진행 상태 확인
              </button>
            )}
            {!running && item.issue && (
              <p className="soft-alert" role="status">
                {previousImage && "이전 그림을 표시하고 있어요. "}
                {issues[item.issue] || issues.image_failed}
              </p>
            )}
            {!running && (canHunt || item.can_regenerate || entry.gift) && (
              <div className="game-bar">
                {canHunt && (
                  <span aria-live="polite">
                    {hint
                      ? "그림에서 밝게 표시된 윤곽을 눌러 보세요."
                      : miss
                        ? "산타가 숨은 곳을 다시 살펴보세요."
                        : "빨간 모자와 흰 수염이 보이면 산타를 눌러 보세요."}
                  </span>
                )}
                <div className="game-actions">
                  {canHunt && item.mode === "demo" && (
                    <button
                      className="button text-button"
                      type="button"
                      onClick={() => setHint(!hint)}
                    >
                      <Icon name="hint" size={18} />
                      {hint ? "힌트 숨기기" : "힌트 보기"}
                    </button>
                  )}
                  {item.can_regenerate && (
                    <button className="button outline" onClick={regenerate}>
                      <Icon name="repeat" size={17} />
                      그림 다시 받기
                    </button>
                  )}
                  {entry.gift && (
                    <button
                      className="button primary"
                      onClick={() => openGift()}
                    >
                      <Icon name="gift" size={18} />
                      받은 선물 보기
                    </button>
                  )}
                </div>
              </div>
            )}
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
          </section>
          <article className="paper note-card">
            <p className="eyebrow">
              <Icon name="book" size={17} /> 독서록
            </p>
            <h2>{entry.book_title}</h2>
            <p className="byline">
              {entry.book_author} · {shortDate(entry.created_at)}
            </p>
            {reactionLabel && <p className="note-reaction">{reactionLabel}</p>}
            <p className="note-text">{entry.content}</p>
            {entry.memorable_sentence && (
              <blockquote>{entry.memorable_sentence}</blockquote>
            )}
          </article>
        </div>
      </div>
      ;
    </>
  );
}
