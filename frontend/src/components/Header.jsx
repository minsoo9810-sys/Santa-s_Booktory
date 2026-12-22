// 모든 페이지에 공통으로 들어가는 나무 들보입니다. 메뉴 상태는 App에서 page로 넘깁니다.
import { asset } from '../data';
import { Icon } from './Icon';

export function Header({ username, page }) {
  // username ? A : B는 조건에 따라 클래스 하나를 고르는 삼항 연산자입니다.
  // 장식은 CSS 배경으로 두고, 링크 이름은 HTML에 두어 이미지 없이도 메뉴를 읽을 수 있게 합니다.
  return <header className={username ? 'site-header' : 'site-header signed-out'}
    style={{ backgroundImage: `linear-gradient(#261c1380, #261b15b0), url("${asset('art/home-mantel.webp')}")` }}>
    <div className="header-inner">
      <a className="brand" href="#/" aria-label="산타할아버지의 Book권당첨 홈">
        <img className="brand-logo" src={asset('art/home-squirrel.webp')} alt="" width="72" height="64"/>
        <span className="brand-name"><span>산타할아버지의</span><strong>Book권당첨</strong></span>
      </a>
      {/* JSX에서 username && <nav>는 로그인한 경우에만 메뉴를 렌더링합니다. */}
      {username && <nav className="main-nav" aria-label="주 메뉴">
        <a href="#/shelf" aria-current={page === 'shelf' ? 'page' : undefined}><Icon name="shelf" size={18}/>내 책장</a>
        <a href="#/write" aria-current={page === 'write' ? 'page' : undefined}><Icon name="pen" size={17}/>독서록 쓰기</a>
      </nav>}
      {username && <a className="icon-button account-link" href="#/account" aria-label={`${username} 계정`}>
        <Icon name="user" size={19}/>
      </a>}
    </div>
  </header>;
}
