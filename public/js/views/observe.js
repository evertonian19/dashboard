// Menu 13: 관찰 — 인터넷에서 들어온 접근과 로그인 시도, 내부(직접) 접근을 한곳에서 보고 이상한 움직임을 알려 줍니다.
import { api } from '../core/api.js';
import { $, errLine, esc, fill } from '../core/dom.js';
import { fmtDateTime, numFmt } from '../core/format.js';
import { icon } from '../core/icons.js';
import { every } from '../core/state.js';

const STORE = 'observe.view';
const SOURCES = [['edge', '인터넷'], ['internal', '내부']];
const PERIODS = [[24, '24시간'], [168, '7일'], [720, '30일']];
const REASONS = { ok: ['성공', 'ok'], bad_password: ['비밀번호 틀림', 'fail'], bad_code: ['인증 코드 틀림', 'fail'], unknown_user: ['없는 계정', 'fail'], locked: ['잠김', 'fail'], need_code: ['2차 인증 대기', 'wait'] };

let view = { src: 'edge', hours: 24, tab: 'logins', result: '', ip: '', status: '', q: '' };
try { view = { ...view, ...JSON.parse(localStorage.getItem(STORE) || '{}') }; } catch { /* 저장소를 못 쓰면 기억만 안 합니다 */ }
const remember = () => { try { localStorage.setItem(STORE, JSON.stringify(view)); } catch { /* 무시 */ } };

const secFmt = new Intl.DateTimeFormat('ko-KR', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
const at = (iso) => secFmt.format(new Date(iso));
const seg = (items, cur, attr) => items.map(([v, label]) => `<button type="button" class="ob-seg${String(v) === String(cur) ? ' is-on' : ''}" data-${attr}="${v}">${label}</button>`).join('');

// 브라우저 이름만 짧게 (전체는 마우스를 올리면 보입니다)
const browser = (ua) => {
  if (!ua) return '-';
  const hit = [[/edg\//i, 'Edge'], [/firefox/i, 'Firefox'], [/chrome|crios/i, 'Chrome'], [/safari/i, 'Safari'], [/curl|wget|python|go-http|java|okhttp|axios|node/i, '스크립트'], [/bot|spider|crawl/i, '봇']].find(([re]) => re.test(ua));
  const os = [[/windows/i, 'Windows'], [/android/i, 'Android'], [/iphone|ipad|ios/i, 'iOS'], [/mac os/i, 'macOS'], [/linux/i, 'Linux']].find(([re]) => re.test(ua));
  return [hit ? hit[1] : ua.slice(0, 14), os ? os[1] : ''].filter(Boolean).join(' · ');
};
const statusClass = (s) => (s >= 500 ? 's5' : s >= 400 ? 's4' : s >= 300 ? 's3' : 's2');

function renderObserve(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">${esc(menu.label)}</h1>
        <p class="page-desc">누가 언제 어디서 접속했고 로그인을 시도했는지 모두 기록해요. 30일이 지난 기록은 자동으로 지워져요.</p>
      </div>
    </header>
    <div class="ob-bar">
      <div class="ob-segs" id="obSrc" role="group" aria-label="출처">${seg(SOURCES, view.src, 'src')}</div>
      <div class="ob-segs" id="obHours" role="group" aria-label="기간">${seg(PERIODS, view.hours, 'hours')}</div>
      <span class="ob-spacer"></span>
      <span class="ob-updated muted" id="obUpdated"></span>
      <button class="btn btn-soft btn-sm" type="button" id="obRefresh">${icon('refresh')} 새로고침</button>
    </div>
    <p class="ob-src-note muted" id="obNote"></p>
    <div id="obAlerts" class="ob-alerts" aria-live="polite"></div>
    <div class="ob-stats" id="obStats"><p class="empty-inline">불러오는 중…</p></div>
    <div class="ob-grid">
      <section class="card ob-card"><div class="card-head"><h2 class="card-title" id="obChartTitle">요청 추이</h2></div><div id="obChart"></div></section>
      <section class="card ob-card"><div class="card-head"><h2 class="card-title">접속이 많은 주소</h2></div><div id="obIps"></div></section>
    </div>
    <section class="card ob-card ob-log">
      <div class="ob-tabs" role="tablist">
        <button type="button" class="ob-tab" role="tab" data-tab="logins">로그인 시도</button>
        <button type="button" class="ob-tab" role="tab" data-tab="access">접근 기록</button>
      </div>
      <form class="ob-filters" id="obFilters" autocomplete="off"></form>
      <div class="ob-table-wrap" id="obTable"><p class="empty-inline">불러오는 중…</p></div>
    </section>`;
}

const NOTES = {
  edge: '인터넷(Cloudflare)을 거쳐 공개 사이트로 들어온 접근과 로그인 시도예요. 대시보드를 외부에서 쓰면 여기에 기록돼요.',
  internal: 'WSL의 개인 서버로 직접 들어온 접근이에요. 공개 사이트를 거쳐 온 요청은 위 "인터넷"에만 기록돼요.',
};

const alertsHtml = (list) => (list.length ? list.map((a) => `
  <div class="ob-alert ${a.level}">
    <span class="ob-alert-ico">${icon(a.level === 'info' ? 'eye' : 'lock')}</span>
    <div><p class="ob-alert-title">${esc(a.title)}</p><p class="ob-alert-sub">${esc(a.detail)} · ${at(a.at)}</p></div>
  </div>`).join('') : `<div class="ob-alert ok"><span class="ob-alert-ico">${icon('check')}</span><div><p class="ob-alert-title">이상 징후가 없어요</p><p class="ob-alert-sub">선택한 기간에 로그인 실패 급증이나 처음 보는 접속이 없었어요.</p></div></div>`);

const statsHtml = (s) => [
  ['요청', s.requests, ''], ['오류 응답', s.errors, s.errors ? 'warn' : ''],
  ['로그인 성공', s.login_ok, ''], ['로그인 실패', s.login_fail, s.login_fail ? 'bad' : ''], ['접속 주소', s.unique_ips, ''],
].map(([label, n, tone]) => `<div class="ob-stat ${tone}"><p class="ob-stat-n">${numFmt.format(n)}</p><p class="ob-stat-l">${label}</p></div>`).join('');

function chartHtml(s) {
  const rows = s.series;
  if (!rows.length) return '<p class="empty-inline">이 기간에 기록이 없어요.</p>';
  const max = Math.max(...rows.map((r) => r.n), 1), day = s.bucket === 'day';
  const label = (t) => (day ? `${Number(t.slice(5, 7))}/${Number(t.slice(8, 10))}` : `${Number(t.slice(11, 13))}시`);
  const step = Math.ceil(rows.length / 12);
  return `<div class="ob-bars" style="--n:${rows.length}">${rows.map((r, i) => `
    <div class="ob-bar-col" title="${esc(label(r.t))}: 요청 ${r.n}건 · 오류 ${r.err}건">
      <div class="ob-bar-stack" style="height:${Math.max(4, Math.round((r.n / max) * 100))}%"><i class="err" style="height:${r.n ? Math.round((r.err / r.n) * 100) : 0}%"></i></div>
      <span class="ob-bar-label">${i % step === 0 ? label(r.t) : ''}</span>
    </div>`).join('')}</div>
    <p class="ob-legend"><i class="ok"></i>정상 <i class="err"></i>오류(4xx·5xx)</p>`;
}

const ipsHtml = (s) => (s.top_ips.length ? `<ul class="ob-ips">${s.top_ips.map((r) => `
  <li><button type="button" class="ob-ip" data-ip="${esc(r.ip)}" title="이 주소만 보기"><span class="ob-ip-addr">${esc(r.ip)}</span><span class="ob-ip-cc">${esc(r.country || '-')}</span></button>
  <span class="ob-ip-n">${numFmt.format(r.n)}건${r.err ? ` · <b class="bad">오류 ${r.err}</b>` : ''}</span></li>`).join('')}</ul>` : '<p class="empty-inline">기록이 없어요.</p>');

const loginRows = (rows) => (rows.length ? `<table class="ob-table"><thead><tr><th>시각</th><th>결과</th><th>아이디</th><th>주소</th><th>국가</th><th>브라우저</th></tr></thead><tbody>${rows.map((r) => {
  const [label, tone] = REASONS[r.reason] || [r.reason, 'fail'];
  return `<tr><td class="nw">${at(r.at)}</td><td><span class="ob-chip ${tone}">${esc(label)}</span></td><td>${esc(r.username || '(빈 아이디)')}</td>
    <td><button type="button" class="ob-link" data-ip="${esc(r.ip)}">${esc(r.ip)}</button></td><td>${esc(r.country || '-')}</td><td title="${esc(r.ua || '')}">${esc(browser(r.ua))}</td></tr>`;
}).join('')}</tbody></table>` : '<p class="empty-inline">조건에 맞는 기록이 없어요.</p>');

const accessRows = (rows) => (rows.length ? `<table class="ob-table"><thead><tr><th>시각</th><th>상태</th><th>요청</th><th>주소</th><th>국가</th><th>계정</th><th>시간</th></tr></thead><tbody>${rows.map((r) => `
  <tr><td class="nw">${at(r.at)}</td><td><span class="ob-chip ${statusClass(r.status)}">${r.status}</span></td>
  <td class="ob-path" title="${esc(r.ua || '')}"><b>${esc(r.method)}</b> ${esc(r.path)}</td>
  <td><button type="button" class="ob-link" data-ip="${esc(r.ip)}">${esc(r.ip)}</button></td><td>${esc(r.country || '-')}</td><td>${esc(r.user || '-')}</td><td class="nw">${r.ms ?? '-'}ms</td></tr>`).join('')}</tbody></table>` : '<p class="empty-inline">조건에 맞는 기록이 없어요.</p>');

function mountObserve() {
  const base = () => `/observe/${view.src}`;
  let busy = false;

  const drawFilters = () => {
    if (view.tab === 'logins') {
      $('#obFilters').innerHTML = `
        <select class="field" id="obResult" aria-label="결과"><option value="">모든 결과</option><option value="ok">성공만</option><option value="fail">실패만</option></select>
        <input class="field" id="obIp" type="text" placeholder="주소로 찾기" value="${esc(view.ip)}" aria-label="주소">
        <button class="btn btn-ghost btn-sm" type="button" id="obClear">초기화</button>`;
      $('#obResult').value = view.result;
    } else {
      $('#obFilters').innerHTML = `
        <input class="field" id="obQ" type="text" placeholder="경로 검색 (예: /api/login)" value="${esc(view.q)}" aria-label="경로">
        <select class="field" id="obStatus" aria-label="상태"><option value="">모든 상태</option><option value="2xx">2xx 성공</option><option value="3xx">3xx 이동</option><option value="4xx">4xx 거부·없음</option><option value="5xx">5xx 서버 오류</option></select>
        <input class="field" id="obIp" type="text" placeholder="주소로 찾기" value="${esc(view.ip)}" aria-label="주소">
        <button class="btn btn-ghost btn-sm" type="button" id="obClear">초기화</button>`;
      $('#obStatus').value = view.status;
    }
    document.querySelectorAll('.ob-tab').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === view.tab)));
  };

  const loadTable = async () => {
    const p = new URLSearchParams({ hours: view.hours, limit: 150 });
    if (view.ip) p.set('ip', view.ip);
    if (view.tab === 'logins') { if (view.result) p.set('result', view.result); }
    else { if (view.status) p.set('status', view.status); if (view.q) p.set('q', view.q); }
    try {
      const d = await api(`${base()}/${view.tab}?${p}`);
      fill('#obTable', view.tab === 'logins' ? loginRows(d.logins) : accessRows(d.access));
    } catch (e) { fill('#obTable', errLine(e)); }
  };

  const load = async () => {
    if (busy || !$('#obStats')) return;
    busy = true;
    $('#obNote').textContent = NOTES[view.src];
    try {
      const s = await api(`${base()}/summary?hours=${view.hours}`);
      fill('#obAlerts', alertsHtml(s.alerts));
      fill('#obStats', statsHtml(s));
      fill('#obChart', chartHtml(s));
      fill('#obIps', ipsHtml(s));
      const t = $('#obChartTitle'); if (t) t.textContent = s.bucket === 'day' ? '요청 추이 (일별)' : '요청 추이 (시간별)';
      const u = $('#obUpdated'); if (u) u.textContent = `${new Intl.DateTimeFormat('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }).format(new Date())} 갱신`;
    } catch (e) {
      const msg = errLine(e);
      fill('#obAlerts', ''); fill('#obStats', msg); fill('#obChart', ''); fill('#obIps', '');
    }
    await loadTable();
    busy = false;
  };

  const setSeg = (sel, attr, value) => { document.querySelectorAll(`${sel} .ob-seg`).forEach((b) => b.classList.toggle('is-on', b.dataset[attr] === String(value))); };

  $('#obSrc').addEventListener('click', (e) => { const b = e.target.closest('[data-src]'); if (!b) return; view.src = b.dataset.src; remember(); setSeg('#obSrc', 'src', view.src); load(); });
  $('#obHours').addEventListener('click', (e) => { const b = e.target.closest('[data-hours]'); if (!b) return; view.hours = Number(b.dataset.hours); remember(); setSeg('#obHours', 'hours', view.hours); load(); });
  $('#obRefresh').addEventListener('click', load);
  document.querySelectorAll('.ob-tab').forEach((b) => b.addEventListener('click', () => { view.tab = b.dataset.tab; remember(); drawFilters(); loadTable(); }));
  $('#obFilters').addEventListener('input', (e) => {
    if (e.target.id === 'obIp') view.ip = e.target.value.trim();
    else if (e.target.id === 'obQ') view.q = e.target.value.trim();
    else return;
    clearTimeout(mountObserve.timer); mountObserve.timer = setTimeout(() => { remember(); loadTable(); }, 350);
  });
  $('#obFilters').addEventListener('change', (e) => {
    if (e.target.id === 'obResult') view.result = e.target.value;
    else if (e.target.id === 'obStatus') view.status = e.target.value;
    else return;
    remember(); loadTable();
  });
  $('#obFilters').addEventListener('click', (e) => { if (e.target.closest('#obClear')) { Object.assign(view, { result: '', ip: '', status: '', q: '' }); remember(); drawFilters(); loadTable(); } });
  $('#obFilters').addEventListener('submit', (e) => e.preventDefault());
  // 주소를 누르면 그 주소만 걸러 보여 줍니다
  document.addEventListener('click', onIpClick);
  function onIpClick(e) {
    const b = e.target.closest('[data-ip]'); if (!b || !$('#obTable')) return;
    view.ip = b.dataset.ip; remember(); drawFilters(); loadTable();
  }
  every(30000, () => { if (!document.hidden) load(); });
  cleanupOnLeave(() => document.removeEventListener('click', onIpClick));
  drawFilters();
  load();
}

// 화면을 떠날 때 문서에 건 리스너를 치웁니다 (state.js 의 lifecycle 사용)
import { lifecycle } from '../core/state.js';
function cleanupOnLeave(fn) { lifecycle.cleanups.push(fn); }

export { mountObserve, renderObserve };
