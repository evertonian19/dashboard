// 문서 편집기: 내려받지 않고 대시보드 안에서 열어 고치고, 저장하면 등록된 그 파일을 덮어씁니다.
// txt / md / csv 는 글 편집, xlsx 는 표 편집(SheetJS 를 처음 열 때만 불러옵니다).
import { $, esc, toast } from '../core/dom.js';

const TEXT_EXT = ['.txt', '.md', '.csv'];
const EDIT_EXT = [...TEXT_EXT, '.xlsx'];
const SHEETJS = 'https://cdn.jsdelivr.net/npm/xlsx@0.18.5/dist/xlsx.full.min.js';
const canEdit = (ext) => EDIT_EXT.includes(ext);

let sheetjs;
const loadSheetJS = () => sheetjs ||= new Promise((ok, no) => {
  if (window.XLSX) return ok(window.XLSX);
  const s = document.createElement('script');
  s.src = SHEETJS; s.onload = () => ok(window.XLSX); s.onerror = () => { sheetjs = null; no(new Error('표 편집 도구를 불러오지 못했어요 (인터넷 연결 확인)')); };
  document.head.append(s);
});

const colName = (i) => { let n = ''; for (i++; i; i = Math.floor((i - 1) / 26)) n = String.fromCharCode(65 + (i - 1) % 26) + n; return n; };
const pad = (n) => String(n).padStart(2, '0');
const shown = (c) => {
  if (!c || c.v == null) return '';
  if (c.v instanceof Date) { const d = c.v, t = d.getHours() || d.getMinutes() || d.getSeconds(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}${t ? ` ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}` : ''}`; }
  return String(c.v);
};
const typed = (old, text) => {   // 고친 칸은 원래 형식(숫자·날짜)을 지켜서 저장
  if (old && old.t === 'n' && /^-?\d+(\.\d+)?$/.test(text.trim())) return { t: 'n', v: Number(text) };
  if (old && old.t === 'd' && /^\d{4}-\d\d-\d\d( \d\d:\d\d(:\d\d)?)?$/.test(text.trim())) return { t: 'd', v: new Date(text.trim().replace(' ', 'T')) };
  return text === '' ? undefined : { t: 's', v: text };
};

function ensureDialog() {
  let dlg = $('#editDialog');
  if (dlg) return dlg;
  dlg = document.createElement('dialog');
  dlg.className = 'dialog preview'; dlg.id = 'editDialog'; dlg.setAttribute('aria-labelledby', 'editTitle');
  dlg.innerHTML = `
    <header class="preview-head">
      <h2 id="editTitle"></h2><span class="muted" id="editState"></span>
      <button class="btn btn-blue btn-sm" type="button" id="editSave" disabled>저장</button>
      <button class="icon-btn" type="button" data-close aria-label="닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
    </header>
    <div class="edit-tabs" id="editTabs" hidden></div>
    <div class="preview-body edit-body" id="editBody"></div>
    <p class="edit-note" id="editNote" hidden>저장하면 이 문서가 그대로 바뀝니다. 표의 색·테두리 같은 서식은 저장할 때 사라질 수 있어요.</p>`;
  document.body.append(dlg);
  return dlg;
}

async function openEditor(file, { onSaved } = {}) {
  const dlg = ensureDialog(), body = $('#editBody'), save = $('#editSave'), state = $('#editState'), tabs = $('#editTabs');
  let dirty = false, getBytes = null;
  const setDirty = (v) => { dirty = v; save.disabled = !v; state.textContent = v ? '수정됨' : ''; };
  $('#editTitle').textContent = file.name; setDirty(false); tabs.hidden = true; tabs.innerHTML = '';
  $('#editNote').hidden = file.ext !== '.xlsx';
  body.innerHTML = '<p class="empty-inline">불러오는 중…</p>';
  dlg.showModal();
  const close = () => { if (dirty && !confirm('저장하지 않은 수정이 있어요. 닫을까요?')) return; dlg.close(); };
  dlg.onclick = (e) => { if (e.target.closest('[data-close]')) close(); };
  dlg.oncancel = (e) => { if (dirty && !confirm('저장하지 않은 수정이 있어요. 닫을까요?')) e.preventDefault(); };
  dlg.onclose = () => { body.innerHTML = ''; };

  try {
    const res = await fetch(`/api/files/${file.id}/raw?download`, { headers: { 'X-Requested-With': 'dashboard' } });
    if (!res.ok) throw new Error('파일을 불러오지 못했어요');
    const buf = await res.arrayBuffer();
    if (TEXT_EXT.includes(file.ext)) {
      const ta = document.createElement('textarea'); ta.className = 'edit-text'; ta.spellcheck = false;
      ta.value = new TextDecoder('utf-8').decode(buf).replace(/^\uFEFF/, '');
      const bom = new Uint8Array(buf)[0] === 0xEF;
      ta.oninput = () => setDirty(true);
      body.replaceChildren(ta);
      getBytes = () => new Blob([bom ? '\uFEFF' : '', ta.value]);
    } else {
      const X = await loadSheetJS();
      const wb = X.read(buf, { type: 'array', cellDates: true });
      let cur = 0;
      const show = (k) => {
        cur = k; const name = wb.SheetNames[k], ws = wb.Sheets[name];
        tabs.hidden = wb.SheetNames.length < 2;
        tabs.innerHTML = wb.SheetNames.map((n, i) => `<button type="button" class="btn btn-sm ${i === k ? 'btn-blue' : 'btn-soft'}" data-tab="${i}">${esc(n)}</button>`).join('');
        const ref = X.utils.decode_range(ws['!ref'] || 'A1:A1'), rows = [];
        for (let r = ref.s.r; r <= ref.e.r; r++) {
          const tds = [];
          for (let c = ref.s.c; c <= ref.e.c; c++) tds.push(`<td contenteditable="plaintext-only" data-a="${colName(c)}${r + 1}" data-r="${r}" data-c="${c}">${esc(shown(ws[X.utils.encode_cell({ r, c })]))}</td>`);
          rows.push(`<tr><th>${r + 1}</th>${tds.join('')}</tr>`);
        }
        const head = Array.from({ length: ref.e.c - ref.s.c + 1 }, (_, i) => `<th>${colName(ref.s.c + i)}</th>`).join('');
        body.innerHTML = `<div class="edit-grid"><table><thead><tr><th></th>${head}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
        body.querySelector('table').oninput = (e) => {
          const td = e.target.closest('td'); if (!td) return;
          const addr = X.utils.encode_cell({ r: +td.dataset.r, c: +td.dataset.c }), nv = typed(ws[addr], td.textContent);
          if (nv) ws[addr] = nv; else delete ws[addr];
          setDirty(true);
        };
      };
      tabs.onclick = (e) => { const b = e.target.closest('[data-tab]'); if (b) show(+b.dataset.tab); };
      show(0);
      getBytes = () => new Blob([X.write(wb, { type: 'array', bookType: 'xlsx', cellDates: true })]);
    }
  } catch (e) { body.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; return; }

  save.onclick = async () => {
    save.disabled = true; state.textContent = '저장하는 중…';
    try {
      const res = await fetch(`/api/files/${file.id}/content`, { method: 'POST', headers: { 'X-Requested-With': 'dashboard' }, body: getBytes() });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `저장하지 못했어요 (${res.status})`);
      setDirty(false); state.textContent = '저장됨'; toast(`${file.name} 저장했어요`);
      if (onSaved) onSaved(data.size);
    } catch (e) { toast(e.message, true); setDirty(true); }
  };
}

export { canEdit, openEditor };
