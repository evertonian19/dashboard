// 즐겨찾기 아이콘: 직접 그린 단순 픽토그램(24×24 선 그림) + 서비스를 떠올리게 하는 색.
// 상표 로고가 아니라, 어떤 서비스인지 한눈에 구분하려는 용도의 그림입니다.
const CLOUD = '<path d="M7 18a4 4 0 0 1-.6-7.95A5.5 5.5 0 0 1 17 9.5a4.2 4.2 0 0 1 .5 8.5z"/>';
const SHIELD = '<path d="M12 3l7 3v5.5c0 4.2-2.8 7.4-7 9.5-4.2-2.1-7-5.3-7-9.5V6z"/>';

export const LINK_ICONS = {
  prometheus: { label: 'Prometheus', color: '#E6522C', svg: '<path d="M12 3c1 3 4 4.5 4 8.5a4 4 0 0 1-8 0c0-1.5.6-2.5 1.5-3.5.2 1 .8 1.6 1.5 1.8C11 7.5 11 5 12 3z"/><path d="M8 19.5h8"/>' },
  grafana: { label: 'Grafana', color: '#F46800', svg: '<path d="M4.5 16a8 8 0 1 1 15 0"/><path d="M12 14l3.5-4.5"/><circle cx="12" cy="14" r="1.2"/><path d="M6 19.5h12"/>' },
  vpn: { label: 'VPN', color: '#0E9F6E', svg: `${SHIELD}<rect x="9.3" y="10.8" width="5.4" height="4.2" rx=".8"/><path d="M10.4 10.8V9.6a1.6 1.6 0 0 1 3.2 0v1.2"/>` },
  kcp: { label: 'KCP (KT Cloud)', color: '#E4002B', svg: `${CLOUD}<path d="M10.5 11.5v4M10.5 13.6l3-2.1M11.9 13l2.1 2.5"/>` },
  ncp: { label: 'NCP', color: '#03A94D', svg: `${CLOUD}<path d="M10.3 15.5v-4l3.4 4v-4"/>` },
  zabbix: { label: 'Zabbix', color: '#C8102E', svg: '<rect x="3.5" y="4.5" width="17" height="12" rx="1.5"/><path d="M9 20h6M12 16.5V20"/><path d="M9.5 8h5l-5 5h5"/>' },
  whatap: { label: 'WhaTap', color: '#1E6FE8', svg: '<path d="M3 12h4l2-5 3 10 2.5-7 1.5 2H21"/>' },
  jira: { label: 'Jira', color: '#2684FF', svg: '<rect x="4" y="4" width="4.5" height="16" rx="1"/><rect x="10.8" y="4" width="4.5" height="10" rx="1"/><rect x="17.5" y="4" width="2.5" height="6.5" rx="1"/>' },
  works: { label: 'Works', color: '#16A34A', svg: '<path d="M4 5.5h16v10H12l-4.5 3.5v-3.5H4z"/><path d="M8 9.5h8M8 12h5"/>' },
  claion: { label: 'CLAION', color: '#7C3AED', svg: `${SHIELD}<path d="M8.8 12l2.2 2.2 4.2-4.4"/>` },
  server: { label: '서버', color: '#475569', svg: '<rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/><path d="M7.5 7h.01M7.5 17h.01M11 7h6M11 17h6"/>' },
  database: { label: 'DB', color: '#0EA5E9', svg: '<ellipse cx="12" cy="6" rx="7" ry="2.8"/><path d="M5 6v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6M5 12v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8v-6"/>' },
  kubernetes: { label: 'Kubernetes', color: '#326CE5', svg: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8"/><path d="M12 4v5M12 15v5M4.5 8l4.3 2.5M15.2 13.5l4.3 2.5M4.5 16l4.3-2.5M15.2 10.5l4.3-2.5"/>' },
  docker: { label: 'Docker', color: '#2496ED', svg: '<path d="M3 12h16.5c.5-1.8 1.5-2.5 2-2.8-.8-.8-2-.8-2.6-.4"/><path d="M3 12c.4 4 3.5 7 8 7 5 0 8-3 8.5-7"/><path d="M6 9.5h2.5V12H6zM9.2 9.5h2.5V12H9.2zM12.4 9.5h2.5V12h-2.5zM9.2 6.8h2.5v2.7H9.2z"/>' },
  git: { label: 'Git', color: '#F05133', svg: '<circle cx="7" cy="6" r="2"/><circle cx="7" cy="18" r="2"/><circle cx="17" cy="9" r="2"/><path d="M7 8v8M17 11c0 3-3 3.5-8.5 5"/>' },
  jenkins: { label: 'Jenkins', color: '#D33833', svg: '<circle cx="12" cy="12" r="8"/><path d="M10 8.5l5.5 3.5-5.5 3.5z"/>' },
  mail: { label: '메일', color: '#6366F1', svg: '<rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="M4 7l8 6 8-6"/>' },
  cloud: { label: '클라우드', color: '#38A5E8', svg: CLOUD },
  monitor: { label: '모니터링', color: '#8B5CF6', svg: '<path d="M4 4v16h16"/><path d="M8 15l3-4 3 2.5 4-6"/>' },
  shield: { label: '보안', color: '#14A394', svg: SHIELD },
  terminal: { label: '터미널', color: '#334155', svg: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M7.5 9.5l3 2.5-3 2.5M12.5 15h4"/>' },
  key: { label: '계정/키', color: '#CA8A04', svg: '<circle cx="8" cy="12" r="3.5"/><path d="M11.5 12H21M17 12v3M20 12v2.5"/>' },
  folder: { label: '폴더', color: '#D97706', svg: '<path d="M3.5 7a1.5 1.5 0 0 1 1.5-1.5h4l2 2.5h8A1.5 1.5 0 0 1 20.5 9.5v8a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 17.5z"/>' },
  globe: { label: '웹', color: '#0891B2', svg: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.5 3.5 5.5 3.5 8.5s-1 6-3.5 8.5c-2.5-2.5-3.5-5.5-3.5-8.5s1-6 3.5-8.5z"/>' },
};

// 팝오버에서 눌러 쓰는 자주 쓰는 이모지
export const QUICK_EMOJI = ['🖥️', '📊', '🔥', '🔒', '💳', '☁️', '🛡️', '📈', '🗄️', '⚙️', '🚨', '📧', '🧾', '🔑', '🌐', '🐳'];

// 이름·주소에서 서비스를 알아본다 (위에서부터 먼저 맞는 것)
const AUTO = [
  [/prometheus/, 'prometheus'], [/grafana/, 'grafana'], [/vpn/, 'vpn'],
  [/kcp|gcloud\.kt|kt\s?cloud/, 'kcp'], [/ncloud|ncp/, 'ncp'], [/zabbix/, 'zabbix'],
  [/whatap|와탭/, 'whatap'], [/jira|atlassian/, 'jira'], [/worksmobile|네이버웍스|naver\s?works/, 'works'],
  [/claion/, 'claion'], [/kubernetes|k8s/, 'kubernetes'], [/docker/, 'docker'],
  [/github|gitlab|\bgit\b/, 'git'], [/jenkins/, 'jenkins'],
];
export const autoIcon = (title, url) => {
  const hay = `${title} ${url}`.toLowerCase();
  const hit = AUTO.find(([re]) => re.test(hay));
  return hit ? hit[1] : null;
};

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const svgIcon = (key) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${LINK_ICONS[key].svg}</svg>`;

// 타일/미리보기용 아이콘 칸. icon: '' 자동 · '@키' 내장 · 그 밖은 글자/이모지. tintIdx: 자동 글자 칸의 색 번호
export function iconHtml(l, tintIdx, editable = true) {
  const attrs = editable ? ` data-icon-edit="${l.id}" role="button" tabindex="0" title="아이콘 편집"` : '';
  const v = l.icon || '';
  const key = v.startsWith('@') ? v.slice(1) : (!v ? autoIcon(l.title, l.url) : null);
  if (key && LINK_ICONS[key]) return `<span class="link-icon is-svg" style="--ic:${LINK_ICONS[key].color}"${attrs}>${svgIcon(key)}</span>`;
  if (v && !v.startsWith('@')) return `<span class="link-icon is-glyph${[...v].length > 2 ? ' is-long' : ''}"${attrs}>${esc(v)}</span>`;
  return `<span class="link-icon" data-c="${tintIdx}"${attrs}>${esc([...(l.title || '?')][0].toUpperCase())}</span>`;
}
export { svgIcon };
