// 히스토리: File 메뉴의 최상위 폴더를 카테고리로, 날짜가 찍히는 한 줄 기록
import { api, jsonBody } from '../core/api.js';
import { confirmDelete } from '../core/dialogs.js';
import { $, esc, fill, toast } from '../core/dom.js';
import { icon } from '../core/icons.js';

/* ------------------------------------------------------------------
   왼쪽: 카테고리(= File 메뉴의 최상위 폴더) 세로 목록 — 눌러도 목록은 그대로 두고 가운데만 바뀝니다.
   가운데: 입력칸 + 그 아래에 날짜별로 묶인 기록(최신이 위).
------------------------------------------------------------------- */
const STORE = 'history.category';
const WEEK = ['일', '월', '화', '수', '목', '금', '토'];

let selected = '';
try { selected = localStorage.getItem(STORE) || ''; } catch { /* 저장소를 못 쓰는 환경이면 기억만 안 합니다 */ }
const remember = (id) => { selected = id; try { localStorage.setItem(STORE, id); } catch { /* 무시 */ } };

const dayKey = (iso) => {
  const d = new Date(iso);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const dayLabel = (key) => {
  const [y, m, d] = key.split('-').map(Number);
  return `${y}.${String(m).padStart(2, '0')}.${String(d).padStart(2, '0')} (${WEEK[new Date(y, m - 1, d).getDay()]})`;
};

function renderHistory(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">히스토리</h1>
        <p class="page-desc">카테고리를 고르고 한 줄씩 남겨 두세요. 쓴 날짜가 함께 기록돼요.</p>
      </div>
    </header>
    <div class="history-wrap">
      <nav class="hist-cats card" id="histCats" aria-label="카테고리"><p class="empty-inline">불러오는 중…</p></nav>
      <section class="hist-main card" id="histMain" aria-live="polite">
        <form class="hist-form" id="histForm">
          <input class="field" id="histText" type="text" maxlength="500" autocomplete="off" aria-label="히스토리 내용"
                 placeholder="예) 16:37 MCP 서버 SSD 용량증설 128 -> 632" required>
          <button class="btn btn-blue" type="submit">${icon('plus')} 추가</button>
        </form>
        <div id="histList"><p class="empty-inline">불러오는 중…</p></div>
      </section>
    </div>`;
}

const catButton = (c) => `
  <button type="button" class="hist-cat" data-cat="${c.id}" ${c.id === selected ? 'aria-current="true"' : ''} title="${esc(c.name)}">
    ${icon('folder')}<span class="hist-cat-name">${esc(c.name)}</span><span class="hist-cat-count">${c.count || ''}</span>
  </button>`;

function entriesHtml(entries) {
  if (!entries.length) return '<p class="empty-inline">아직 기록이 없어요. 위 입력칸에 한 줄 적어 보세요.</p>';
  const days = new Map();
  entries.forEach((e) => { const k = dayKey(e.created_at); (days.get(k) || days.set(k, []).get(k)).push(e); });
  return [...days].map(([key, list]) => `
    <section class="hist-day">
      <h2 class="hist-date">${dayLabel(key)}</h2>
      <ul class="hist-entries">${list.map((e) => `
        <li class="hist-entry">
          <p class="hist-text">${esc(e.body)}</p>
          <button class="icon-btn icon-btn-sm" type="button" data-del="${e.id}" aria-label="삭제" title="삭제">${icon('close')}</button>
        </li>`).join('')}
      </ul>
    </section>`).join('');
}

function mountHistory() {
  let seq = 0;   // 카테고리를 빠르게 바꿀 때 늦게 도착한 응답은 버립니다

  const paint = (data) => {
    if (!$('#histCats')) return;
    if (data.selected !== selected) remember(data.selected);
    if (!data.categories.length) {
      fill('#histCats', '<p class="empty-inline">카테고리가 없어요.</p>');
      fill('#histList', '<p class="empty-inline">File 메뉴에서 폴더를 먼저 만들어 주세요. 그 폴더가 여기 카테고리가 돼요.</p>');
      $('#histForm').hidden = true;
      return;
    }
    $('#histForm').hidden = false;
    fill('#histCats', data.categories.map(catButton).join(''));
    fill('#histList', entriesHtml(data.entries));
  };

  const load = async () => {
    const mine = ++seq;
    try {
      const data = await api(`/history?folder=${encodeURIComponent(selected)}`);
      if (mine === seq) paint(data);
    } catch (e) { if (mine === seq) fill('#histList', `<p class="empty-inline">${esc(e.message)}</p>`); }
  };

  // 카테고리 목록은 다시 그리지 않고 표시만 옮깁니다.
  $('#histCats').addEventListener('click', (e) => {
    const btn = e.target.closest('[data-cat]');
    if (!btn || btn.dataset.cat === selected) return;
    remember(btn.dataset.cat);
    document.querySelectorAll('#histCats [data-cat]').forEach((b) => {
      if (b === btn) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
    });
    fill('#histList', '<p class="empty-inline">불러오는 중…</p>');
    load().then(() => { const c = $('#histCats [aria-current]'); if (c) c.scrollIntoView({ block: 'nearest' }); });
  });

  $('#histForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = $('#histText');
    try {
      await api('/history', jsonBody({ folder_id: selected, body: input.value }));
      input.value = '';
      input.focus();
      load();
    } catch (err) { toast(err.message, true); }
  });

  $('#histList').addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-del]');
    if (!btn) return;
    const text = btn.closest('.hist-entry').querySelector('.hist-text').textContent;
    if (!await confirmDelete(text.length > 40 ? `${text.slice(0, 40)}…` : text, '히스토리 기록')) return;
    try { await api(`/history/${btn.dataset.del}`, { method: 'DELETE' }); load(); }
    catch (err) { toast(err.message, true); }
  });

  load();
}

export { mountHistory, renderHistory };
