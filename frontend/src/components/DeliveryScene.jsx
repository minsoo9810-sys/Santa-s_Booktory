// 기다리는 동안 같은 종이극을 반복 재생합니다. 서버 작업의 진행률과 연출을 연결할 필요는 없습니다.
import { useState } from 'react';
import { asset } from '../data';

export function DeliveryScene({ regenerating }) {
  const [paused, setPaused] = useState(false);

  return <div className="delivery">
    {/* is-paused 클래스 하나로 각 레이어의 애니메이션 시간을 멈춥니다. 서버 요청은 계속 진행됩니다. */}
    <div className={`delivery-stage${paused ? ' is-paused' : ''}`} aria-hidden="true">
      {/* 무대 안쪽만 잘라 썰매와 눈이 커튼 바깥으로 삐져나오지 않게 합니다. */}
      <div className="delivery-aperture">
        <img className="delivery-backdrop" src={asset('art/theater-sky.webp')} alt=""/>
        <div className="delivery-drift"/>
        <div className="delivery-flight">
          <div className="delivery-thread"/>
          <img src={asset('art/theater-sleigh.webp')} alt=""/>
        </div>
        <div className="delivery-drop"><span/></div>
        <div className="delivery-landing"/>
        <img className="delivery-wings" src={asset('art/theater-wings.webp')} alt=""/>
      </div>
      {/* 맨 앞의 투명한 틀은 중앙을 비워 두어 무대의 움직임이 보입니다. */}
      <img className="delivery-frame" src={asset('art/theater-frame.webp')} alt=""/>
    </div>
    <div className="delivery-caption">
      <span role="status">{regenerating ? '산타가 새 삽화를 싣고 오는 중이에요.' : '산타가 삽화 선물을 싣고 오는 중이에요.'}</span>
      {/* 이전 상태를 받는 setState 콜백으로 바꿔 빠르게 연속 클릭해도 마지막 상태를 기준으로 전환합니다. */}
      <button className="button text-button delivery-toggle" type="button" onClick={() => setPaused((previousPaused) => !previousPaused)}>
        {paused ? '이어 재생' : '애니메이션 일시정지'}
      </button>
    </div>
  </div>;
}
