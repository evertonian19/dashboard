// Menu 14: Suno — 하루 한 곡, 그날의 초안들에서 좋은 요소만 합쳐 만든 최종 곡 (Suno 프롬프트 포함)
import { api } from '../core/api.js';
import { $, errLine, esc, fill, toast } from '../core/dom.js';
import { icon } from '../core/icons.js';

const PARTS = [['bass', '베이스'], ['accompaniment', '반주'], ['hook', '훅'], ['tone', '톤'], ['instruments', '악기'], ['vocal', '보컬']];
let songs = [];
let current = null;

function renderSongs(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">${esc(menu.label)}</h1>
        <p class="page-desc">30분마다 장르별 초안이 쌓이고, 매일 밤 가장 좋은 요소만 합쳐 한 곡이 올라와요. 장르·BPM·느낌·킥과 스타일, 가사를 Suno에 그대로 붙여 넣으세요.</p>
      </div>
    </header>
    <div class="sl-wrap">
      <section class="card sl-list"><div id="slList"><p class="empty-inline">불러오는 중…</p></div></section>
      <section class="card sl-detail"><div id="slDetail"><p class="empty-inline">곡을 고르세요.</p></div></section>
    </div>`;
}

const copyBlock = (label, text, id) => `
  <div class="sl-block">
    <div class="sl-block-head"><h3>${label}</h3><button class="btn btn-soft btn-sm" type="button" data-copy="${id}">${icon('clip')} 복사</button></div>
    <pre class="sl-pre" id="${id}">${esc(text)}</pre>
  </div>`;

function listHtml() {
  if (!songs.length) return '<p class="empty-inline">아직 완성된 곡이 없어요. 첫 곡은 오늘 밤 22:00에 만들어져요.</p>';
  return songs.map((s) => `
    <button type="button" class="sl-item${current && current.id === s.id ? ' is-on' : ''}" data-id="${s.id}">
      <span class="sl-item-title">${esc(s.title)}</span>
      <span class="sl-item-sub muted">${esc(s.day)} · ${esc(s.genre)}</span>
    </button>`).join('');
}

const specHtml = (s) => {
  const d = s.detail || {};
  const items = [['장르', s.genre], ['BPM', d.bpm], ['키', d.key], ['느낌', d.mood], ['킥', d.kick]].filter(([, v]) => v);
  return items.length ? `<dl class="sl-spec">${items.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>` : '';
};

const timelineHtml = (t) => {
  if (!Array.isArray(t) || !t.length) return '';
  const rows = t.map((r) => `<tr><td class="sl-tl-sec"><strong>${esc(r.section)}</strong><br><span class="muted">${esc(r.time || '')}</span></td>
    <td>${[['반주', r.music], ['베이스', r.bass], ['드럼', r.drums], ['추임새', r.adlib], ['FX', r.fx]].filter(([, v]) => v).map(([k, v]) => `<div><span class="sl-tl-k">${k}</span> ${esc(v)}</div>`).join('')}</td></tr>`).join('');
  return `<div class="sl-block"><h3>구간별 디테일</h3><table class="sl-table sl-tl">${rows}</table></div>`;
};

function detailHtml(s) {
  const d = s.detail || {};
  const arr = d.arrangement || {};
  const rows = PARTS.filter(([k]) => arr[k]).map(([k, l]) => `<tr><th>${l}</th><td>${esc(arr[k])}</td></tr>`).join('');
  const src = (d.sources || []).map((x) => `<li>${esc(typeof x === 'string' ? x : Object.values(x).join(' — '))}</li>`).join('');
  return `
    <div class="sl-head">
      <div><h2 class="sl-title">${esc(s.title)}</h2><p class="muted">${esc(s.day)} · ${esc(s.genre)}</p></div>
      <button class="btn btn-soft btn-sm" type="button" id="slDelete">${icon('trash')} 삭제</button>
    </div>
    ${specHtml(s)}
    ${s.concept ? `<p class="sl-concept">${esc(s.concept)}</p>` : ''}
    ${copyBlock('Suno 스타일', s.suno_style, 'slStyle')}
    ${s.suno_exclude ? copyBlock('제외할 스타일', s.suno_exclude, 'slExclude') : ''}
    ${copyBlock('가사', s.lyrics, 'slLyrics')}
    ${rows ? `<div class="sl-block"><h3>편곡</h3><table class="sl-table">${rows}</table></div>` : ''}
    ${timelineHtml(d.timeline)}
    ${(d.adlibs || []).length ? `<div class="sl-block"><h3>추임새</h3><ul class="sl-src">${d.adlibs.map((a) => `<li>${esc(a)}</li>`).join('')}</ul></div>` : ''}
    ${src ? `<div class="sl-block"><h3>합친 초안</h3><ul class="sl-src">${src}</ul></div>` : ''}
    ${d.why ? `<p class="muted sl-why">${esc(d.why)}</p>` : ''}`;
}

function select(id) {
  current = songs.find((s) => s.id === id) || null;
  fill('#slList', listHtml());
  fill('#slDetail', current ? detailHtml(current) : '<p class="empty-inline">곡을 고르세요.</p>');
}

async function mountSongs() {
  try {
    songs = (await api('/songs')).songs;
  } catch (e) {
    fill('#slList', errLine(e));
    return;
  }
  select(songs[0] ? songs[0].id : null);
  const root = $('.sl-wrap');
  if (!root) return;
  root.addEventListener('click', async (ev) => {
    const item = ev.target.closest('.sl-item');
    if (item) return select(item.dataset.id);
    const copy = ev.target.closest('[data-copy]');
    if (copy) {
      try { await navigator.clipboard.writeText($('#' + copy.dataset.copy).textContent); toast('복사했어요'); } catch { toast('복사하지 못했어요', true); }
      return undefined;
    }
    if (ev.target.closest('#slDelete') && current && confirm(`"${current.title}" 곡을 삭제할까요?`)) {
      try {
        await api('/songs/' + current.id, { method: 'DELETE' });
        songs = songs.filter((s) => s.id !== current.id);
        select(songs[0] ? songs[0].id : null);
      } catch (e) { toast(e.message, true); }
    }
    return undefined;
  });
}

export { mountSongs, renderSongs };
