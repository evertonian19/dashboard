// Menu 1: 메인 대시보드
import { api, jsonBody } from '../core/api.js';
import { confirmDelete } from '../core/dialogs.js';
import { $, errLine, esc, fill, toast } from '../core/dom.js';
import { fmtBytes, fmtDateTime, numFmt } from '../core/format.js';
import { hooks } from '../core/hooks.js';
import { icon } from '../core/icons.js';
import { LINK_ICONS, QUICK_EMOJI, iconHtml, svgIcon } from '../core/link-icons.js';
import { KIND_LABEL, menuName } from '../core/registry.js';
import { config, every, lifecycle } from '../core/state.js';
import { todoRow, wireTodos } from './todos.js';
import { randomQuote } from '../core/quotes.js';
import { USAGE_POLL_MS, loadUsage, tickUsage } from './usage.js';

/* ------------------------------------------------------------------
   Menu 1: 메인 대시보드
------------------------------------------------------------------- */
function renderHome(menu) {
  return `
    <div class="home-cols" id="homeCols">
    <div class="home-main">
    <header class="page-head home-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title quote-text" id="greeting">안녕하세요</h1>
        <p class="quote-who" id="quoteWho"></p>
      </div>
      <div class="clock" aria-live="off">
        <p class="clock-time" id="clockTime">--:--</p>
        <p class="clock-date" id="clockDate"></p>
        <button class="btn btn-ghost btn-sm" type="button" id="homeEdit">${icon('gear')} 화면 편집</button>
      </div>
    </header>

    <section class="hero" id="usage" data-card="usage" aria-label="Claude 사용량">
      <div><p class="hero-kicker">Claude 사용량</p><h2 class="hero-title">불러오는 중…</h2></div>
    </section>

    <section class="grid" id="homeGrid">
      <a class="card" href="#menu2" data-card="diagram">
        <div class="card-icon">${icon('grid')}</div>
        <p class="card-label">다이어그램</p>
        <p class="card-value" id="statDiagram">—</p>
        <p class="card-note">${esc(menuName('menu2'))}에서 관리</p>
      </a>
      <a class="card" href="#menu4" data-card="document">
        <div class="card-icon">${icon('folder')}</div>
        <p class="card-label">문서</p>
        <p class="card-value" id="statDocument">—</p>
        <p class="card-note">${esc(menuName('menu4'))}에서 관리</p>
      </a>
      <article class="card" data-card="size">
        <div class="card-icon">${icon('disk')}</div>
        <p class="card-label">저장 용량</p>
        <p class="card-value" id="statSize">—</p>
        <p class="card-note">등록된 파일 합계</p>
      </article>

      <article class="card span-2" data-card="todos">
        <div class="card-head"><h2 class="card-title">오늘 할 일</h2><a class="btn btn-ghost btn-sm" href="#menu7">전체 보기</a></div>
        <ul class="rows" id="homeTodos"><li class="empty-inline">불러오는 중…</li></ul>
        <form class="inline-form" id="homeTodoForm">
          <input class="field" id="homeTodoTitle" type="text" maxlength="200" placeholder="오늘 할 일 추가" aria-label="오늘 할 일 추가" autocomplete="off">
          <button class="btn btn-soft" type="submit">추가</button>
        </form>
      </article>
      <article class="card" id="weatherCard" data-card="weather">
        <div class="card-head"><h2 class="card-title">날씨</h2><span class="muted" id="weatherCity"></span></div>
        <div id="weather"><p class="empty-inline">불러오는 중…</p></div>
      </article>

      <article class="card span-2" data-card="links">
        <div class="card-head"><h2 class="card-title">즐겨찾기 <span class="muted" id="linkCount"></span></h2></div>
        <div class="fav">
          <nav class="fav-folders" id="favFolders" aria-label="고객사 폴더"></nav>
          <div class="fav-main">
            <div class="fav-head"><h3 class="fav-title" id="favTitle"></h3></div>
            <div class="link-tiles" id="links"></div>
            <form class="inline-form link-form" id="linkForm" hidden>
              <input class="field" id="linkTitle" type="text" maxlength="40" placeholder="이름" aria-label="즐겨찾기 이름" autocomplete="off">
              <input class="field" id="linkUrl" type="text" placeholder="주소 (예: naver.com)" aria-label="즐겨찾기 주소" autocomplete="off" required>
              <button class="btn btn-soft" type="submit">추가</button>
              <button class="btn btn-ghost" type="button" id="linkCancel">취소</button>
            </form>
          </div>
        </div>
      </article>

      <article class="card span-2" data-card="secrets">
        <div class="card-head"><h2 class="card-title">암호 메모 <span class="muted" id="vaultCount"></span></h2><a class="btn btn-ghost btn-sm" href="#menu9">전체 보기</a></div>
        <div class="vault-chips" id="vaultChips"><span class="muted">불러오는 중…</span></div>
      </article>
      <article class="card" data-card="system">
        <div class="card-head"><h2 class="card-title">서버 상태</h2><span class="muted" id="sysUp"></span></div>
        <div id="system"><p class="empty-inline">불러오는 중…</p></div>
      </article>

      <article class="card span-2" data-card="memos">
        <div class="card-head"><h2 class="card-title">메모</h2></div>
        <form class="inline-form" id="memoForm">
          <textarea class="field" id="memoText" rows="2" maxlength="5000" placeholder="메모를 적으세요 (Ctrl+Enter로 추가)" aria-label="새 메모"></textarea>
          <button class="btn btn-soft" type="submit">추가</button>
        </form>
        <div class="memos" id="memos"></div>
      </article>
      <article class="card" data-card="oci">
        <div class="card-head"><h2 class="card-title">Oracle VM</h2><span id="ociChip"></span></div>
        <div id="oci"><p class="empty-inline">불러오는 중…</p></div>
      </article>

      <article class="card span-2" data-card="activity">
        <div class="card-head"><h2 class="card-title">최근 활동</h2><button class="btn btn-ghost btn-sm" type="button" id="activityClear" hidden>모두 지우기</button></div>
        <ul class="rows" id="activity"><li class="empty-inline">불러오는 중…</li></ul>
      </article>

      <article class="card" data-card="tokens">
        <div class="card-head"><h2 class="card-title">최근 7일 토큰</h2></div>
        <div class="bars" id="bars"></div>
        <p class="card-note" id="barsNote"></p>
      </article>
    </section>
    </div>
    <aside class="home-side" aria-label="D-day">
      <article class="card dday-card" data-card="dday">
        <div class="card-head"><h2 class="card-title">D-day <span class="muted" id="ddayCount"></span></h2></div>
        <div class="dday-list" id="ddayList"><p class="empty-inline">불러오는 중…</p></div>
        <form class="inline-form dday-form" id="ddayForm">
          <input class="field" id="ddayTitle" type="text" maxlength="60" placeholder="제목 (예: SSL 인증서 만료)" aria-label="D-day 제목" autocomplete="off" required>
          <select class="field dday-cat" id="ddayCat" aria-label="카테고리"></select>
          <input class="field dday-date" id="ddayDate" type="date" aria-label="날짜" required>
          <label class="dday-days"><input class="field" id="ddayDays" type="number" min="0" max="36500" placeholder="남은 일수" aria-label="남은 일수"><span>일 뒤</span></label>
          <button class="btn btn-soft" type="submit" id="ddaySubmit">추가</button>
          <button class="btn btn-ghost" type="button" id="ddayCancel" hidden>취소</button>
        </form>
        <form class="inline-form dday-catform" id="ddayCatForm">
          <input class="field" id="ddayCatName" type="text" maxlength="30" placeholder="새 카테고리 (예: SSL, 라이선스)" aria-label="새 카테고리 이름" autocomplete="off">
          <button class="btn btn-ghost btn-sm" type="submit">${icon('plus')} 카테고리 추가</button>
        </form>
      </article>
    </aside>
    </div>`;
}

// 메인 화면 카드: [id, 이름]. Claude 사용량은 항상 맨 위이고 숨기기만 됩니다.
const HOME_CARDS = [['usage', 'Claude 사용량'], ['dday', 'D-day'], ['diagram', '다이어그램 수'], ['document', '문서 수'], ['size', '저장 용량'],
  ['todos', '오늘 할 일'], ['weather', '날씨'], ['links', '즐겨찾기'], ['secrets', '암호 메모'], ['system', '서버 상태'], ['memos', '메모'],
  ['oci', 'Oracle VM'], ['activity', '최근 활동'], ['tokens', '최근 7일 토큰']];
const homeLayout = () => {
  const saved = config.home || {};
  const ids = HOME_CARDS.map(([id]) => id);
  const order = (saved.order || []).filter((id) => ids.includes(id));
  // 저장된 순서에 없는 새 카드는 기본 순서상 바로 앞 카드 뒤에 끼워 넣는다
  ids.forEach((id, i) => {
    if (order.includes(id)) return;
    const prev = ids.slice(0, i).reverse().find((x) => order.includes(x));
    order.splice(prev ? order.indexOf(prev) + 1 : 0, 0, id);
  });
  return { order, hidden: new Set(saved.hidden || []) };
};
const cardOn = (id) => !homeLayout().hidden.has(id);

function applyHomeLayout() {
  const grid = $('#homeGrid');
  if (!grid) return;
  const { order, hidden } = homeLayout();
  order.forEach((id) => {
    const el = document.querySelector(`[data-card="${id}"]`);
    if (!el) return;
    el.hidden = hidden.has(id);
    if (id !== 'usage' && id !== 'dday') grid.appendChild(el);   // 저장된 순서대로 다시 배치 (D-day 는 오른쪽 칸 고정)
  });
  grid.hidden = order.every((id) => id === 'usage' || id === 'dday' || hidden.has(id));
  $('#homeCols').classList.toggle('no-side', hidden.has('dday'));
}

function openHomeEditor() {
  const dlg = $('#homeDialog');
  const list = $('#homeCardList');
  const name = Object.fromEntries(HOME_CARDS);
  let { order, hidden } = homeLayout();
  const draw = (focusId, dir) => {
    const movable = order.filter((id) => id !== 'usage');
    list.innerHTML = ['usage', ...movable].map((id) => {
      const i = movable.indexOf(id);
      return `
      <li class="row">
        <input type="checkbox" class="check" id="hc-${id}" data-show="${id}" ${hidden.has(id) ? '' : 'checked'}>
        <label class="row-main" for="hc-${id}"><span class="row-title">${name[id]}</span>${id === 'usage' ? '<span class="row-sub">항상 맨 위</span>' : ''}</label>
        ${id === 'usage' ? '' : `
        <button class="icon-btn icon-btn-sm" type="button" data-move="${id}" data-dir="-1" aria-label="${name[id]} 위로" ${i === 0 ? 'disabled' : ''}>${icon('up')}</button>
        <button class="icon-btn icon-btn-sm" type="button" data-move="${id}" data-dir="1" aria-label="${name[id]} 아래로" ${i === movable.length - 1 ? 'disabled' : ''}>${icon('down')}</button>`}
      </li>`; }).join('');
    // 옮긴 뒤에도 같은 카드의 버튼에 포커스를 유지 (끝에 닿아 비활성화되면 반대쪽 버튼으로)
    if (focusId) (list.querySelector(`[data-move="${focusId}"][data-dir="${dir}"]:not([disabled])`) || list.querySelector(`[data-move="${focusId}"]:not([disabled])`))?.focus();
  };
  draw();
  list.onchange = (e) => {
    const box = e.target.closest('[data-show]');
    if (box) { if (box.checked) hidden.delete(box.dataset.show); else hidden.add(box.dataset.show); }
  };
  list.onclick = (e) => {
    const btn = e.target.closest('[data-move]');
    if (!btn) return;
    const movable = order.filter((id) => id !== 'usage');
    const i = movable.indexOf(btn.dataset.move), j = i + Number(btn.dataset.dir);
    if (j < 0 || j >= movable.length) return;
    [movable[i], movable[j]] = [movable[j], movable[i]];
    order = ['usage', ...movable];
    draw(btn.dataset.move, btn.dataset.dir);
  };
  dlg.onclick = async (e) => {
    const todo = e.target.closest('[data-do]')?.dataset.do;
    if (e.target === dlg || todo === 'cancel') return dlg.close();
    if (todo === 'reset') { order = HOME_CARDS.map(([id]) => id); hidden = new Set(); draw(); }
    if (todo === 'save') {
      try {
        config.home = (await api('/settings/home', jsonBody({ order, hidden: [...hidden] }))).home;
        dlg.close();
        hooks.show();
        toast('메인 화면 구성을 저장했어요');
      } catch (err) { toast(err.message, true); }
    }
  };
  dlg.showModal();
}

function mountHome() {
  applyHomeLayout();
  $('#homeEdit').addEventListener('click', openHomeEditor);
  const tickClock = () => {
    const now = new Date();
    $('#clockTime').textContent = now.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
    $('#clockDate').textContent = now.toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' });
  };
  let cur = null;
  const showQuote = () => {
    cur = randomQuote(cur);
    $('#greeting').textContent = `“${cur.q}”`;
    $('#quoteWho').textContent = `— ${cur.who}`;
  };
  showQuote();
  tickClock();
  every(1000, tickClock);

  $('#activity').addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    try { await api(`/activity/${btn.dataset.act}`, { method: 'DELETE' }); await loadSummary(); }
    catch (err) { toast(err.message, true); }
  });
  $('#activityClear').addEventListener('click', async () => {
    if (!(await confirmDelete('최근 활동', '기록 전체'))) return;
    try { await api('/activity', { method: 'DELETE' }); await loadSummary(); toast('활동 기록을 모두 지웠어요'); }
    catch (err) { toast(err.message, true); }
  });

  // 오늘 할 일: 기한이 오늘이거나 지난 것, 그다음 기한 없는 것
  const loadTodos = async () => {
    try {
      const { todos, today } = await api('/todos');
      const open = todos.filter((t) => !t.done);
      const pick = [...open.filter((t) => t.due && t.due <= today), ...open.filter((t) => !t.due)].slice(0, 8);
      const later = open.length - pick.length;
      fill('#homeTodos', pick.length ? pick.map((t) => todoRow(t, today)).join('') + (later > 0 ? `<li class="empty-inline">그 외 ${later}개는 전체 보기에서 확인하세요.</li>` : '')
        : `<li class="empty-inline">${open.length ? `오늘 할 일은 없어요. 예정된 일 ${open.length}개.` : '할 일이 없어요.'}</li>`);
    } catch (e) { fill('#homeTodos', `<li class="empty-inline">${esc(e.message)}</li>`); }
  };
  wireTodos($('#homeTodos'), loadTodos);
  $('#homeTodoForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = $('#homeTodoTitle');
    if (!input.value.trim()) return;
    try {
      const { today } = await api('/todos');
      await api('/todos', jsonBody({ title: input.value.trim(), due: today }));
      input.value = '';
      loadTodos();
    } catch (err) { toast(err.message, true); }
  });

  // 즐겨찾기: 고객사(폴더) → 사이트. 폴더·사이트는 서버에, 사이트 순서와 마지막으로 연 폴더는 이 브라우저(localStorage)에 저장합니다.
  const lsGet = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? d : v; } catch (e) { return d; } };
  const lsSet = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 무시 */ } };
  const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch (e) { return u; } };
  const tint = (t) => { let h = 0; for (const ch of String(t)) h = (h * 31 + ch.codePointAt(0)) % 6; return h; };
  const NONE = 'none';   // 미분류
  let fav = { folders: [], links: [] };
  let curFolder = lsGet('link-folder', '');
  const inFolder = (l, f) => (f === NONE ? !l.folder_id : l.folder_id === f);

  const renderLinks = () => {
    closeIconPop();
    const { folders, links } = fav;
    const loose = links.filter((l) => !l.folder_id);
    const frank = new Map(lsGet('folder-order', []).map((id, i) => [id, i]));
    const ordered = folders.map((f, i) => [f, frank.has(f.id) ? frank.get(f.id) : 1e9 + i]).sort((a, b) => a[1] - b[1]).map(([f]) => f);
    const list = [...ordered.map((f) => ({ id: f.id, name: f.name, own: true })), ...(loose.length ? [{ id: NONE, name: '미분류', own: false }] : [])];
    if (!list.some((f) => f.id === curFolder)) curFolder = list.length ? list[0].id : '';
    lsSet('link-folder', curFolder);
    const cnt = $('#linkCount'); if (cnt) cnt.textContent = links.length ? `${links.length}개` : '';
    $('#favFolders').innerHTML = list.map((f) => `
      <div class="fav-folder${f.id === curFolder ? ' is-on' : ''}" data-f="${f.id}"${f.own ? ' draggable="true"' : ''}>
        <button class="fav-folder-btn" type="button" data-folder="${f.id}" title="${esc(f.name)}" ${f.id === curFolder ? 'aria-current="true"' : ''}>${icon('folder')}<span class="fav-folder-name">${esc(f.name)}</span></button>
        <span class="fav-folder-side"><span class="fav-folder-n" data-folder="${f.id}">${links.filter((l) => inFolder(l, f.id)).length}</span>${f.own ? `<span class="fav-folder-tools"><button class="icon-btn icon-btn-sm" type="button" data-folder-edit="${f.id}" aria-label="${esc(f.name)} 이름 바꾸기" title="이름 바꾸기">${icon('edit')}</button><button class="icon-btn icon-btn-sm" type="button" data-folder-del="${f.id}" aria-label="${esc(f.name)} 폴더 삭제" title="폴더 삭제">${icon('close')}</button></span>` : ''}</span>
      </div>`).join('') + `<button class="fav-folder-add" type="button" id="folderAdd">${icon('plus')} 폴더</button>`;
    const cur = list.find((f) => f.id === curFolder);
    $('#favTitle').textContent = cur ? cur.name : '';
    if (!cur) { fill('#links', '<p class="empty-inline">+ 폴더를 눌러 고객사를 만들고, 사이트를 모아 보세요.</p>'); return; }
    const rank = new Map(lsGet('link-order', []).map((id, i) => [id, i]));
    const mine = links.filter((l) => inFolder(l, curFolder)).map((l, i) => [l, rank.has(l.id) ? rank.get(l.id) : 1e9 + i]).sort((a, b) => a[1] - b[1]).map(([l]) => l);
    fill('#links', mine.map((l) => `
      <div class="link-tile" draggable="true" data-id="${l.id}">
        <a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" draggable="false" title="${esc(l.url)}">
          ${iconHtml(l, tint(host(l.url)))}
          <span class="link-text"><span class="link-name">${esc(l.title)}</span><span class="link-host">${esc(host(l.url))}</span></span><span class="link-go" aria-hidden="true">↗</span>
        </a>
        <button class="icon-btn icon-btn-sm" type="button" data-link-del="${l.id}" aria-label="${esc(l.title)} 즐겨찾기 삭제" title="삭제">${icon('close')}</button>
      </div>`).join('') + `<button class="link-add" type="button" id="linkAdd">${icon('plus')} 사이트 추가</button>`);
  };
  const loadLinks = async () => {
    try {
      const d = await api('/links');
      fav = { folders: d.folders || [], links: d.links || [] };
      renderLinks();
    } catch (e) { fill('#links', errLine(e)); }
  };

  // 사이트 타일: 같은 폴더 안에서는 끌어서 순서 변경, 왼쪽 폴더 위에 놓으면 그 폴더로 이동
  const linksBox = $('#links');
  const foldersBox = $('#favFolders');
  let dragTile = null;
  linksBox.addEventListener('dragstart', (e) => {
    const tile = e.target.closest('.link-tile');
    if (!tile) return;
    dragTile = tile;
    tile.classList.add('dragging');
    e.dataTransfer.effectAllowed = 'move';
    try { e.dataTransfer.setData('text/plain', tile.dataset.id); } catch (err) { /* 무시 */ }   // Firefox 는 데이터가 있어야 드래그가 시작됨
  });
  linksBox.addEventListener('dragover', (e) => {
    if (!dragTile) return;
    e.preventDefault();
    const over = e.target.closest('.link-tile');
    if (!over || over === dragTile) return;
    const r = over.getBoundingClientRect();
    const ref = e.clientX > r.left + r.width / 2 ? over.nextSibling : over;   // 가로 중앙 기준 앞/뒤
    if (ref !== dragTile) linksBox.insertBefore(dragTile, ref);
  });
  linksBox.addEventListener('drop', (e) => e.preventDefault());
  linksBox.addEventListener('dragend', () => {
    foldersBox.querySelectorAll('.drop-over').forEach((n) => n.classList.remove('drop-over'));
    if (!dragTile) return;
    dragTile.classList.remove('dragging');
    const ids = [...linksBox.querySelectorAll('.link-tile')].map((t) => t.dataset.id);
    dragTile = null;
    lsSet('link-order', [...new Set([...ids, ...lsGet('link-order', [])])]);
  });
  // 폴더(고객사): 끌어서 순서 변경. 순서는 사이트 순서처럼 이 브라우저에 저장하고, 미분류는 항상 맨 뒤에 둔다
  let dragFolder = null;
  foldersBox.addEventListener('dragstart', (e) => {
    const f = e.target.closest('.fav-folder');
    if (!f || f.dataset.f === NONE || e.target.closest('input')) return;
    dragFolder = f;
    f.classList.add('dragging');
    e.dataTransfer.effectAllowed = 'move';
    try { e.dataTransfer.setData('text/plain', f.dataset.f); } catch (err) { /* 무시 */ }
  });
  foldersBox.addEventListener('dragend', () => {
    if (!dragFolder) return;
    dragFolder.classList.remove('dragging');
    lsSet('folder-order', [...foldersBox.querySelectorAll('.fav-folder')].map((n) => n.dataset.f).filter((id) => id !== NONE));
    dragFolder = null;
  });
  foldersBox.addEventListener('dragover', (e) => {
    if (dragFolder) {
      e.preventDefault();
      const over = e.target.closest('.fav-folder');
      if (!over || over === dragFolder || over.dataset.f === NONE) return;
      const r = over.getBoundingClientRect();
      const row = getComputedStyle(foldersBox).flexDirection === 'row';   // 좁은 화면에서는 가로 배치
      const after = row ? e.clientX > r.left + r.width / 2 : e.clientY > r.top + r.height / 2;
      const ref = after ? over.nextSibling : over;
      if (ref !== dragFolder) foldersBox.insertBefore(dragFolder, ref);
      return;
    }
    const f = e.target.closest('.fav-folder');
    if (!dragTile || !f) return;
    e.preventDefault();
    foldersBox.querySelectorAll('.drop-over').forEach((n) => n.classList.remove('drop-over'));
    f.classList.add('drop-over');
  });
  foldersBox.addEventListener('dragleave', (e) => { const f = e.target.closest('.fav-folder'); if (f && !f.contains(e.relatedTarget)) f.classList.remove('drop-over'); });
  foldersBox.addEventListener('drop', async (e) => {
    if (dragFolder) { e.preventDefault(); return; }
    const f = e.target.closest('.fav-folder');
    if (!dragTile || !f) return;
    e.preventDefault();
    const id = dragTile.dataset.id, target = f.dataset.f;
    try { await api(`/links/${id}`, jsonBody({ folder_id: target === NONE ? null : target })); toast('사이트를 옮겼어요'); loadLinks(); }
    catch (err) { toast(err.message, true); }
  });

  // 폴더: 선택 · 만들기 · 이름 바꾸기 · 삭제
  const startFolderInput = (value, onDone) => {
    const input = document.createElement('input');
    input.className = 'field fav-folder-input'; input.type = 'text'; input.maxLength = 30; input.value = value; input.placeholder = '고객사 이름';
    input.setAttribute('aria-label', '폴더 이름');
    let finished = false;
    const done = (ok) => { if (finished) return; finished = true; const v = input.value.trim(); input.remove(); onDone(ok && v ? v : null); };
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter') done(true); else if (e.key === 'Escape') done(false); });
    input.addEventListener('blur', () => done(true));
    return input;
  };
  foldersBox.addEventListener('click', async (e) => {
    const pick = e.target.closest('[data-folder]');
    const edit = e.target.closest('[data-folder-edit]');
    const del = e.target.closest('[data-folder-del]');
    if (pick) { curFolder = pick.dataset.folder; lsSet('link-folder', curFolder); closeLinkForm(); renderLinks(); return; }
    if (e.target.closest('#folderAdd')) {
      const btn = $('#folderAdd');
      const input = startFolderInput('', async (name) => {
        if (!name) { renderLinks(); return; }
        try { const { folder } = await api('/link-folders', jsonBody({ name })); curFolder = folder.id; lsSet('link-folder', curFolder); await loadLinks(); }
        catch (err) { toast(err.message, true); renderLinks(); }
      });
      btn.replaceWith(input); input.focus();
      return;
    }
    if (edit) {
      const row = edit.closest('.fav-folder');
      const f = fav.folders.find((x) => x.id === edit.dataset.folderEdit);
      const input = startFolderInput(f.name, async (name) => {
        if (!name || name === f.name) { renderLinks(); return; }
        try { await api(`/link-folders/${f.id}`, jsonBody({ name })); await loadLinks(); }
        catch (err) { toast(err.message, true); renderLinks(); }
      });
      row.draggable = false;   // 이름을 고치는 동안에는 글자 선택이 끌기로 바뀌지 않게
      row.replaceChildren(input); input.focus(); input.select();
      return;
    }
    if (del) {
      const f = fav.folders.find((x) => x.id === del.dataset.folderDel);
      if (!(await confirmDelete(f.name, '즐겨찾기 폴더'))) return;
      try { await api(`/link-folders/${f.id}`, { method: 'DELETE' }); toast('폴더를 삭제했어요'); await loadLinks(); }
      catch (err) { toast(err.message, true); }
    }
  });

  // 아이콘 편집 팝오버: 글자/이모지 직접 입력, 자주 쓰는 이모지, 서비스 아이콘 중에서 고른다
  // 카드의 overflow:hidden 에 잘리지 않도록 body 에 붙인 fixed 요소로 띄운다
  const iconPop = document.createElement('div');
  iconPop.className = 'icon-pop'; iconPop.id = 'iconPop'; iconPop.hidden = true;
  document.body.appendChild(iconPop);
  lifecycle.cleanups.push(() => iconPop.remove());
  let iconEdit = null;   // { id, draft }
  function closeIconPop() { iconEdit = null; if (iconPop) { iconPop.hidden = true; iconPop.innerHTML = ''; } }
  const popPreview = () => {
    const l = fav.links.find((x) => x.id === iconEdit.id);
    $('#iconPreview').innerHTML = iconHtml({ ...l, icon: iconEdit.draft }, tint(host(l.url)), false);
  };
  // 눌린 아이콘 칸 아래(모자라면 위)에 띄우고, 화면 가장자리에서 8px 안쪽으로 맞춘다
  const placeIconPop = () => {
    const r = iconEdit.anchor.getBoundingClientRect(), vw = window.innerWidth, vh = window.innerHeight;
    const w = Math.min(340, vw - 16);
    iconPop.style.width = `${w}px`;
    iconPop.style.left = `${Math.max(8, Math.min(r.left, vw - w - 8))}px`;
    const h = iconPop.offsetHeight;
    const top = h <= vh - r.bottom - 16 ? r.bottom + 8 : (h <= r.top - 16 ? r.top - 8 - h : vh - h - 8);
    iconPop.style.top = `${Math.max(8, top)}px`;
  };
  const saveIcon = async () => {
    const { id, draft } = iconEdit;
    try { await api(`/links/${id}`, jsonBody({ icon: draft })); closeIconPop(); await loadLinks(); }
    catch (err) { toast(err.message, true); }
  };
  const openIconPop = (id, anchor) => {
    const l = fav.links.find((x) => x.id === id);
    if (!l) return;
    iconEdit = { id, draft: l.icon || '' };
    iconPop.innerHTML = `
      <div class="icon-pop-top"><span id="iconPreview"></span>
        <input class="field" id="iconText" type="text" maxlength="8" placeholder="글자·이모지 직접 입력" aria-label="아이콘 글자 또는 이모지" autocomplete="off" value="${iconEdit.draft && !iconEdit.draft.startsWith('@') ? esc(iconEdit.draft) : ''}">
      </div>
      <p class="icon-pop-label">자주 쓰는 이모지</p>
      <div class="icon-pop-emoji">${QUICK_EMOJI.map((e) => `<button type="button" data-pick-emoji="${e}" aria-label="${e}">${e}</button>`).join('')}</div>
      <p class="icon-pop-label">서비스 아이콘</p>
      <div class="icon-pop-grid">${Object.entries(LINK_ICONS).map(([k, v]) => `<button type="button" data-pick-key="${k}" title="${esc(v.label)}"><span class="link-icon is-svg" style="--ic:${v.color}">${svgIcon(k)}</span><span class="icon-pop-name">${esc(v.label)}</span></button>`).join('')}</div>
      <div class="icon-pop-actions"><button class="btn btn-ghost" type="button" data-pick-auto>자동으로</button><span class="spacer"></span><button class="btn btn-ghost" type="button" id="iconCancel">취소</button><button class="btn btn-soft" type="button" id="iconSave">저장</button></div>`;
    iconPop.hidden = false;
    popPreview();
    iconEdit.anchor = anchor;
    placeIconPop();
    $('#iconText').focus({ preventScroll: true });
  };
  linksBox.addEventListener('click', (e) => {
    const ic = e.target.closest('[data-icon-edit]');
    if (!ic) return;
    e.preventDefault();
    if (iconEdit && iconEdit.id === ic.dataset.iconEdit) closeIconPop(); else openIconPop(ic.dataset.iconEdit, ic);
  });
  linksBox.addEventListener('keydown', (e) => {
    const ic = e.target.closest('[data-icon-edit]');
    if (ic && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); openIconPop(ic.dataset.iconEdit, ic); }
  });
  iconPop.addEventListener('input', (e) => {
    if (e.target.id !== 'iconText') return;
    iconEdit.draft = e.target.value.trim();
    popPreview();
  });
  iconPop.addEventListener('click', async (e) => {
    const emoji = e.target.closest('[data-pick-emoji]');
    const key = e.target.closest('[data-pick-key]');
    // 이모지·서비스 아이콘·자동을 누르면 바로 적용하고 닫는다. 글자 직접 입력은 저장(Enter)으로 적용한다.
    if (emoji) { iconEdit.draft = emoji.dataset.pickEmoji; await saveIcon(); return; }
    if (key) { iconEdit.draft = `@${key.dataset.pickKey}`; await saveIcon(); return; }
    if (e.target.closest('[data-pick-auto]')) { iconEdit.draft = ''; await saveIcon(); return; }
    if (e.target.closest('#iconCancel')) { closeIconPop(); return; }
    if (e.target.closest('#iconSave')) await saveIcon();
  });
  iconPop.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeIconPop();
    else if (e.key === 'Enter' && e.target.id === 'iconText') { e.preventDefault(); $('#iconSave').click(); }
  });
  // 바깥을 누를 때만 닫는다: 안에서 눌러 끌다가(드래그·글자 선택·스크롤바) 밖에서 놓은 경우는 닫지 않는다
  let pressedInside = false;
  const onDocDown = (e) => { pressedInside = !!e.target.closest('#iconPop, [data-icon-edit]'); };
  const onDocClick = (e) => { if (iconEdit && !pressedInside && !e.target.closest('#iconPop, [data-icon-edit]')) closeIconPop(); pressedInside = false; };
  // 화면이 움직여도 편집창은 아이콘을 따라가고, 아이콘이 화면에서 완전히 사라질 때만 닫는다
  const onViewChange = (e) => {
    if (!iconEdit || (e.target instanceof Node && iconPop.contains(e.target))) return;
    const r = iconEdit.anchor.isConnected ? iconEdit.anchor.getBoundingClientRect() : null;
    if (!r || r.bottom <= 0 || r.top >= window.innerHeight || r.right <= 0 || r.left >= window.innerWidth) closeIconPop();
    else placeIconPop();
  };
  document.addEventListener('mousedown', onDocDown, true);
  document.addEventListener('click', onDocClick);
  window.addEventListener('scroll', onViewChange, true);
  window.addEventListener('resize', onViewChange);
  lifecycle.cleanups.push(() => { document.removeEventListener('mousedown', onDocDown, true); document.removeEventListener('click', onDocClick); window.removeEventListener('scroll', onViewChange, true); window.removeEventListener('resize', onViewChange); });

  const linkForm = $('#linkForm');
  const closeLinkForm = () => { linkForm.hidden = true; $('#linkTitle').value = ''; $('#linkUrl').value = ''; };
  $('#linkCancel').addEventListener('click', closeLinkForm);
  linkForm.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeLinkForm(); });
  $('#links').addEventListener('click', async (e) => {
    if (e.target.closest('#linkAdd')) { linkForm.hidden = false; $('#linkTitle').focus(); return; }
    const btn = e.target.closest('[data-link-del]');
    if (!btn) return;
    try { await api(`/links/${btn.dataset.linkDel}`, { method: 'DELETE' }); loadLinks(); }
    catch (err) { toast(err.message, true); }
  });
  $('#linkForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await api('/links', jsonBody({ title: $('#linkTitle').value, url: $('#linkUrl').value, folder_id: curFolder && curFolder !== NONE ? curFolder : null }));
      closeLinkForm();
      loadLinks();
    } catch (err) { toast(err.message, true); }
  });

  // 메모: 적어 둔 메모는 고친 뒤 칸 밖을 누르면 저장됩니다.
  const loadMemos = async () => {
    try {
      const { memos } = await api('/memos');
      fill('#memos', memos.map((m) => `
        <div class="memo">
          <textarea data-memo="${m.id}" rows="${Math.min(10, Math.max(3, m.body.split('\n').length))}" maxlength="5000" aria-label="메모">${esc(m.body)}</textarea>
          <div class="memo-foot"><span>${fmtDateTime(m.updated_at)}</span>
            <button class="icon-btn icon-btn-sm" type="button" data-memo-del="${m.id}" aria-label="메모 삭제" title="삭제">${icon('close')}</button></div>
        </div>`).join(''));
      document.querySelectorAll('#memos textarea').forEach((t) => { t.dataset.saved = t.value; });
    } catch (e) { fill('#memos', errLine(e)); }
  };
  $('#memos').addEventListener('focusout', async (e) => {
    const t = e.target.closest('textarea[data-memo]');
    if (!t || t.value === t.dataset.saved) return;
    if (!t.value.trim()) { t.value = t.dataset.saved; return; }
    try { await api(`/memos/${t.dataset.memo}`, jsonBody({ body: t.value })); t.dataset.saved = t.value; toast('메모를 저장했어요'); }
    catch (err) { toast(err.message, true); }
  });
  $('#memos').addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-memo-del]');
    if (!btn) return;
    const body = btn.closest('.memo').querySelector('textarea').value;
    if (!(await confirmDelete(body.length > 40 ? body.slice(0, 40) + '…' : body, '메모'))) return;
    try { await api(`/memos/${btn.dataset.memoDel}`, { method: 'DELETE' }); loadMemos(); }
    catch (err) { toast(err.message, true); }
  });
  const memoForm = $('#memoForm');
  memoForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const text = $('#memoText');
    if (!text.value.trim()) { text.focus(); return; }
    try { await api('/memos', jsonBody({ body: text.value })); text.value = ''; loadMemos(); }
    catch (err) { toast(err.message, true); }
  });
  $('#memoText').addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); memoForm.requestSubmit(); } });

  // 숨긴 카드는 서버에 묻지 않습니다.
  const usageOn = cardOn('usage') || cardOn('tokens');
  const start = (on, fn, ms) => { if (!on) return; fn(); if (ms) every(ms, fn); };
  start(['diagram', 'document', 'size', 'activity'].some(cardOn), loadSummary, 30000);
  start(usageOn, loadUsage, USAGE_POLL_MS);
  if (usageOn) every(1000, tickUsage);
  wireDdays();
  start(cardOn('dday'), loadDdays, 3600000);
  start(cardOn('todos'), loadTodos);
  start(cardOn('links'), loadLinks);
  // 암호 메모: 제목만 보여 주고, 내용은 암호 메모 메뉴에서 암호를 입력해야 열립니다
  const loadVaultCard = async () => {
    try {
      const { notes } = await api('/vault');
      const cnt = $('#vaultCount'); if (cnt) cnt.textContent = notes.length ? `${notes.length}개` : '';
      fill('#vaultChips', notes.slice(0, 8).map((n) => `<a class="vault-chip" href="#menu9?open=${n.id}" title="${esc(n.title)}">${icon('lock')}<span>${esc(n.title)}</span></a>`).join('')
        + `<a class="vault-chip is-add" href="#menu9?new=1">${icon('plus')}<span>새 암호 메모</span></a>`);
    } catch (e) { fill('#vaultChips', errLine(e)); }
  };
  start(cardOn('secrets'), loadVaultCard);
  start(cardOn('memos'), loadMemos);
  start(cardOn('weather'), loadWeather, 600000);
  start(cardOn('system'), loadSystem, 5000);
  start(cardOn('oci'), loadOci, 10000);
  if (cardOn('oci')) every(1000, tickOci);
  const onVisible = () => { if (!document.hidden && usageOn) loadUsage(); };
  document.addEventListener('visibilitychange', onVisible);
  lifecycle.cleanups.push(() => document.removeEventListener('visibilitychange', onVisible));
}

async function loadSummary() {
  try {
    const s = await api('/summary');
    if (!$('#activity')) return;
    $('#statDiagram').textContent = `${numFmt.format(s.counts.diagram.count)}개`;
    $('#statDocument').textContent = `${numFmt.format(s.counts.document.count)}개`;
    $('#statSize').textContent = fmtBytes(s.counts.diagram.size + s.counts.document.size);
    $('#activityClear').hidden = !s.activity.length;
    $('#activity').innerHTML = s.activity.length
      ? s.activity.map((a) => `
          <li class="row">
            <span class="chip ${a.action === '삭제' ? 'del' : 'add'}">${esc(a.action)}</span>
            <div class="row-main">
              <p class="row-title">${esc(a.name)}</p>
              <p class="row-sub">${esc(KIND_LABEL[a.kind] || a.kind)} · ${fmtDateTime(a.at)}</p>
            </div>
            <button class="icon-btn icon-btn-sm" type="button" data-act="${a.id}" aria-label="이 기록 지우기" title="이 기록 지우기">${icon('close')}</button>
          </li>`).join('')
      : '<li class="empty-inline">아직 기록이 없어요. 파일을 등록하면 여기에 시각과 함께 남습니다.</li>';
  } catch (e) {
    if ($('#activity')) $('#activity').innerHTML = `<li class="empty-inline">${esc(e.message)}</li>`;
  }
}

/* D-day: 제목 + 날짜(또는 며칠 뒤)만 넣으면 남은 날을 홈에 계속 보여 줍니다. 카테고리별로 묶어서 보여 줍니다 */
const DAY_MS = 86400000;
const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const midnight = (iso) => new Date(`${iso}T00:00:00`);
const leftDays = (iso) => Math.round((midnight(iso) - midnight(ymd(new Date()))) / DAY_MS);
const ddayLabel = (n) => n === 0 ? 'D-Day' : n > 0 ? `D-${n}` : `D+${-n}`;
// 15일 미만: 빨강 + 깜박임 / 50일 미만: 주황 + 은은한 빛 / 그 외: 기본 / 지난 날짜: 흐리게
const ddayTone = (n) => n < 0 ? 'past' : n < 15 ? 'hot' : n < 50 ? 'soon' : 'ok';
let ddayEditing = null, ddayCats = [], ddayRows = [];
const ddayItem = (d) => `
  <div class="dday dday-${ddayTone(d.n)}">
    <span class="dday-n">${ddayLabel(d.n)}</span>
    <span class="dday-title" title="${esc(d.title)}">${esc(d.title)}</span>
    <span class="dday-when">${esc(d.date)}</span>
    <span class="dday-act">
      <button class="icon-btn icon-btn-sm" type="button" data-dday-edit="${d.id}" aria-label="${esc(d.title)} 수정" title="수정">${icon('edit')}</button>
      <button class="icon-btn icon-btn-sm" type="button" data-dday-del="${d.id}" aria-label="${esc(d.title)} 삭제" title="삭제">${icon('close')}</button>
    </span>
  </div>`;
async function loadDdays() {
  try {
    const { ddays, categories } = await api('/ddays');
    const list = $('#ddayList'); if (!list) return;
    ddayCats = categories;
    $('#ddayCount').textContent = ddays.length ? `${ddays.length}개` : '';
    const sel = $('#ddayCat'), keep = sel.value;
    sel.innerHTML = `<option value="">미분류</option>` + categories.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
    sel.value = categories.some((c) => c.id === keep) ? keep : '';
    ddayRows = ddays.map((d) => ({ ...d, n: leftDays(d.date) }));
    const order = (a, b) => (a.n < 0) - (b.n < 0) || (a.n < 0 ? b.n - a.n : a.n - b.n);   // 남은 것 먼저, 지난 것은 뒤로
    const groups = [...categories.map((c) => ({ cat: c, items: [] })), { cat: null, items: [] }];
    ddayRows.forEach((d) => (groups.find((g) => (g.cat ? g.cat.id : null) === d.category_id) || groups.at(-1)).items.push(d));
    groups.forEach((g) => g.items.sort(order));
    const shown = groups.filter((g) => g.cat || g.items.length);   // 미분류는 항목이 있을 때만
    list.innerHTML = shown.length ? shown.map((g) => `
      <section class="dday-group">
        <h3 class="dday-group-title"><span>${g.cat ? esc(g.cat.name) : '미분류'}</span><span class="muted">${g.items.length}</span>
          ${g.cat ? `<span class="dday-act">
            <button class="icon-btn icon-btn-sm" type="button" data-cat-ren="${g.cat.id}" aria-label="${esc(g.cat.name)} 이름 바꾸기" title="이름 바꾸기">${icon('edit')}</button>
            <button class="icon-btn icon-btn-sm" type="button" data-cat-del="${g.cat.id}" aria-label="${esc(g.cat.name)} 삭제" title="카테고리 삭제 (항목은 미분류로)">${icon('close')}</button></span>` : ''}</h3>
        ${g.items.length ? g.items.map(ddayItem).join('') : '<p class="empty-inline dday-empty">아직 항목이 없어요</p>'}
      </section>`).join('') : '<p class="empty-inline">SSL 인증서, 라이선스 만료일처럼 기억해 둘 날짜를 아래에 추가해 보세요.</p>';
  } catch (e) { fill('#ddayList', errLine(e)); }
}
function wireDdays() {
  const form = $('#ddayForm'); if (!form) return;
  const title = $('#ddayTitle'), date = $('#ddayDate'), days = $('#ddayDays'), cat = $('#ddayCat');
  const reset = () => { ddayEditing = null; const c = cat.value; form.reset(); cat.value = c; $('#ddaySubmit').textContent = '추가'; $('#ddayCancel').hidden = true; };
  days.addEventListener('input', () => { if (days.value !== '') date.value = ymd(new Date(Date.now() + Number(days.value) * DAY_MS)); });
  date.addEventListener('input', () => { days.value = date.value ? Math.max(0, leftDays(date.value)) : ''; });
  $('#ddayCancel').addEventListener('click', reset);
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!date.value) return toast('날짜나 남은 일수를 넣어 주세요', true);
    try {
      await api(ddayEditing ? `/ddays/${ddayEditing}` : '/ddays', jsonBody({ title: title.value, date: date.value, category_id: cat.value }));
      reset(); loadDdays();
    } catch (err) { toast(err.message, true); }
  });
  $('#ddayCatForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = $('#ddayCatName');
    try { const { category } = await api('/dday-categories', jsonBody({ name: name.value })); name.value = ''; await loadDdays(); cat.value = category.id; }
    catch (err) { toast(err.message, true); }
  });
  $('#ddayList').addEventListener('click', async (e) => {
    const ed = e.target.closest('[data-dday-edit]'), del = e.target.closest('[data-dday-del]');
    const ren = e.target.closest('[data-cat-ren]'), cdel = e.target.closest('[data-cat-del]');
    try {
      if (ed) {
        const d = ddayRows.find((r) => r.id === ed.dataset.ddayEdit); if (!d) return;
        ddayEditing = d.id; title.value = d.title; date.value = d.date; days.value = Math.max(0, d.n); cat.value = d.category_id || '';
        $('#ddaySubmit').textContent = '저장'; $('#ddayCancel').hidden = false; title.focus();
      } else if (del) {
        const d = ddayRows.find((r) => r.id === del.dataset.ddayDel); if (!d) return;
        if (!await confirmDelete(d.title, 'D-day')) return;
        await api(`/ddays/${d.id}`, { method: 'DELETE' }); if (ddayEditing === d.id) reset(); loadDdays();
      } else if (ren) {
        const c = ddayCats.find((x) => x.id === ren.dataset.catRen); if (!c) return;
        const name = (prompt('카테고리 이름', c.name) || '').trim();
        if (name && name !== c.name) { await api(`/dday-categories/${c.id}`, jsonBody({ name })); loadDdays(); }
      } else if (cdel) {
        const c = ddayCats.find((x) => x.id === cdel.dataset.catDel); if (!c) return;
        if (!await confirmDelete(c.name, '카테고리')) return;
        await api(`/dday-categories/${c.id}`, { method: 'DELETE' }); loadDdays();
      }
    } catch (err) { toast(err.message, true); }
  });
}

const dayName = (iso, i) => i === 0 ? '오늘' : i === 1 ? '내일' : new Date(iso + 'T00:00:00').toLocaleDateString('ko-KR', { weekday: 'short' });
async function loadWeather() {
  try {
    const w = await api('/weather');
    if (!$('#weather')) return;
    $('#weatherCity').textContent = w.city || '';
    if (w.error) { fill('#weather', `<p class="empty-inline">${esc(w.error)}</p>`); return; }
    fill('#weather', `
      <p class="weather-now"><b>${Math.round(w.current.temp)}°</b><span>${esc(w.current.text)}</span></p>
      <p class="card-note">체감 ${Math.round(w.current.feels)}° · 습도 ${Math.round(w.current.humidity)}% · 바람 ${w.current.wind.toFixed(1)}m/s</p>
      <ul class="weather-days">${w.days.map((d, i) => `
        <li><span>${dayName(d.date, i)}</span><span class="wd-text">${esc(d.text)}</span><span>${Math.round(d.min)}° / ${Math.round(d.max)}°</span><span class="wd-rain">비 ${d.rain ?? 0}%</span></li>`).join('')}</ul>`);
  } catch (e) { fill('#weather', errLine(e)); }
}

const fmtDuration = (sec) => {
  const d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
  return d ? `${d}일 ${h}시간` : h ? `${h}시간 ${m}분` : `${m}분`;
};
async function loadSystem() {
  if (document.hidden) return;
  try {
    const s = await api('/system');
    if (!$('#system')) return;
    const gauge = (label, pct, note) => `
      <div class="gauge"><div class="gauge-top"><span>${label}</span><span>${note}</span></div>
      <div class="gauge-bar"><i style="width:${Math.min(100, Math.max(0, pct)).toFixed(1)}%" class="${pct >= 90 ? 'hot' : ''}"></i></div></div>`;
    $('#sysUp').textContent = `가동 ${fmtDuration(s.uptime)}`;
    fill('#system',
      (s.cpu != null ? gauge('CPU', s.cpu, `${s.cpu}% · ${s.cores}코어`) : '')
      + (s.mem_total ? gauge('메모리', 100 * s.mem_used / s.mem_total, `${fmtBytes(s.mem_used)} / ${fmtBytes(s.mem_total)}`) : '')
      + gauge('디스크', 100 * s.disk_used / s.disk_total, `${fmtBytes(s.disk_used)} / ${fmtBytes(s.disk_total)}`)
      + (s.host_uptime ? `<p class="card-note">서버 켜진 지 ${fmtDuration(s.host_uptime)}</p>` : ''));
  } catch (e) { fill('#system', errLine(e)); }
}

const spanText = (sec) => {
  const d = Math.floor(sec / 86400), h = Math.floor(sec / 3600) % 24, m = Math.floor(sec / 60) % 60;
  return d ? `${d}일 ${h}시간` : h ? `${h}시간 ${m}분` : `${m}분`;
};

export function ociDetail(o, now = Date.now()) {
  const cost = o.cost.amount != null ? `${numFmt.format(o.cost.amount)} ${esc(o.cost.currency)}` : o.cost.error ? '확인 실패' : '확인 중…';
  const dots = (o.recent || []).map((r) =>
    `<i class="od ${r.ok ? 'ok' : 'no'}" title="${esc(r.at)}${r.spec ? ` · ${esc(r.spec)}` : ''}${r.reason ? ` · ${esc(r.reason)}` : ''}"></i>`).join('');
  const specs = Object.entries(o.by_spec || {}).map(([k, n]) => `<span class="osp${k === o.current_spec ? ' on' : ''}">${esc(k)} <b>${n}</b></span>`).join('');
  let status = '', state = 'stopped';
  if (o.success) { status = '생성 완료'; state = 'success'; }
  else if (!o.running) status = '루프가 멈춰 있어요';
  else if (o.in_progress) { state = 'progress'; status = `시도 중${o.current_since ? ` · ${fmtDateTime(o.current_since)}부터` : ''}`; }
  else if (o.next_at) {
    state = 'wait';
    const left = Math.max(0, Math.round((new Date(o.next_at).getTime() - now) / 1000));
    status = left > 0 ? `다음 시도까지 ${left}초` : '곧 다음 시도';
  }
  return `
      <p class="card-value">${o.attempt != null ? `${numFmt.format(o.attempt)}번째 시도` : '—'}</p>
      <p class="card-note">${esc(o.last_result || '')}${o.last_at ? ` · ${fmtDateTime(o.last_at)}` : ''}</p>
      ${dots ? `<div class="odots" aria-label="최근 시도 결과">${dots}</div>` : ''}
      <dl class="kv"><dt>지금 상태</dt><dd data-oci-state="${state}" data-next="${esc(o.next_at || '')}" data-since="${esc(o.current_since || '')}">${esc(status || '—')}</dd></dl>
      ${o.current_spec ? `<dl class="kv"><dt>시도 사양</dt><dd>${esc(o.current_spec.replace('/', ' OCPU / '))} GB</dd></dl>` : ''}
      ${specs ? `<div class="ospecs">${specs}</div>` : ''}
      ${o.reason && !o.success ? `<dl class="kv"><dt>마지막 실패 사유</dt><dd>${esc(o.reason)}</dd></dl>` : ''}
      <dl class="kv"><dt>누적 시도</dt><dd>${numFmt.format(o.total_attempts ?? 0)}회${o.today_attempts ? ` (오늘 ${numFmt.format(o.today_attempts)})` : ''}</dd></dl>
      ${o.elapsed != null ? `<dl class="kv"><dt>시도 시작 후</dt><dd><span data-oci-run="${o.running && o.started_at ? esc(o.started_at) : ''}">${spanText(o.elapsed)}</span>${o.interval ? ` · ${o.interval}초 간격` : ''}</dd></dl>` : ''}
      <dl class="kv"><dt>이번 달 과금</dt><dd>${cost}</dd></dl>
      <p class="card-note oci-live" data-oci-age>방금 갱신</p>`;
}

// 서버에서 받아 온 사이에도 1초마다 숫자를 다시 계산해 "실시간"으로 보이게 합니다.
let ociLoadedAt = 0;
function tickOci(now = Date.now()) {
  const st = $('#oci [data-oci-state]');
  if (!st) return;
  const t = (v) => (v ? new Date(v).getTime() : NaN);
  if (st.dataset.ociState === 'wait') {
    const left = Math.round((t(st.dataset.next) - now) / 1000);
    if (Number.isFinite(left)) st.textContent = left > 0 ? `다음 시도까지 ${left}초` : '곧 다음 시도';
  } else if (st.dataset.ociState === 'progress') {
    const since = Math.round((now - t(st.dataset.since)) / 1000);
    if (Number.isFinite(since) && since >= 0) st.textContent = `시도 중 · ${since}초째`;
  }
  const run = $('#oci [data-oci-run]');
  if (run && run.dataset.ociRun) {
    const sec = Math.round((now - t(run.dataset.ociRun)) / 1000);
    if (Number.isFinite(sec) && sec >= 0) run.textContent = spanText(sec);
  }
  const age = $('#oci [data-oci-age]');
  if (age && ociLoadedAt) {
    const sec = Math.max(0, Math.round((now - ociLoadedAt) / 1000));
    age.textContent = sec < 3 ? '방금 갱신' : `${sec}초 전 갱신`;
  }
}

async function loadOci() {
  try {
    const o = await api('/oci');
    if (!$('#oci')) return;
    if (!o.available) { fill('#oci', '<p class="empty-inline">이 서버에는 재시도 기록이 없어요.</p>'); return; }
    fill('#ociChip', o.success ? '<span class="chip add">성공</span>' : o.running ? '<span class="chip add">재시도 중</span>' : '<span class="chip del">멈춤</span>');
    ociLoadedAt = Date.now();
    fill('#oci', ociDetail(o));
    tickOci();
  } catch (e) { fill('#oci', errLine(e)); }
}

export { loadOci, mountHome, renderHome, tickOci };
