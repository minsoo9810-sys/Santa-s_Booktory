// 여러 화면에서 같은 선 아이콘을 재사용합니다. 버튼의 의미는 바깥 텍스트나 aria-label로 제공합니다.
const paths = {
  book: <><path d="M12 6.5C9 4 5.7 4 2.5 5v13c3.2-1 6.5-1 9.5 1.5 3-2.5 6.3-2.5 9.5-1.5V5c-3.2-1-6.5-1-9.5 1.5Z"/><path d="M12 6.5v13"/></>,
  pen: <><path d="m5 16-1 4 4-1L20 7l-3-3L5 16ZM14 7l3 3M4 20h16"/></>,
  gift: <><rect x="3" y="8" width="18" height="4" rx="1"/><path d="M5 12v9h14v-9M12 8v13M12 8H8.5A2.5 2.5 0 1 1 11 5.5L12 8Zm0 0h3.5A2.5 2.5 0 1 0 13 5.5L12 8Z"/></>,
  search: <><circle cx="10.5" cy="10.5" r="5.5"/><path d="m15 15 5 5"/></>,
  arrow: <><path d="M4 12h15m-6-6 6 6-6 6"/></>,
  back: <path d="M20 12H5m6 6-6-6 6-6"/>,
  sparkle: <><path d="M12 2c0 6-4 10-10 10 6 0 10 4 10 10 0-6 4-10 10-10-6 0-10-4-10-10Z"/></>,
  bookmark: <path d="M6 4h12v16l-6-4-6 4V4Z"/>,
  user: <><circle cx="12" cy="8" r="3"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/></>,
  x: <path d="m6 6 12 12M18 6 6 18"/>,
  check: <path d="m5 12 4 4L19 6"/>,
  image: <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m4 17 5-6 4 4 3-3 5 6"/><circle cx="16" cy="9" r="1"/></>,
  hint: <><path d="M9 18h6m-5 4h4m-5-7c0-2-3-2-3-6a6 6 0 0 1 12 0c0 4-3 4-3 6Z"/></>,
  shelf: <><path d="M4 4h4v15H4zM8 7h5v12H8zm6-1 4-1 4 13-4 1Z"/></>,
  repeat: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M4.7 8a8 8 0 0 1 13.2-2L20 12M4 12l2.1 6A8 8 0 0 0 19.3 16"/></>,
  trash: <><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13m-8 3v6m4-6v6"/></>,
};
export function Icon({ name, size = 20, ...props }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name]}</svg>;
}
