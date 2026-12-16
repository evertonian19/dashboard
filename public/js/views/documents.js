// Menu 4: 문서 (폴더 안에 폴더, 펼침 트리)
import { api, jsonBody } from '../core/api.js';
import { confirmDelete } from '../core/dialogs.js';
import { $, esc, toast } from '../core/dom.js';
import { extBadge, fmtBytes, fmtDateTime } from '../core/format.js';
import { hooks } from '../core/hooks.js';
import { icon } from '../core/icons.js';
import { config, lifecycle } from '../core/state.js';
import { canEdit, openEditor } from './doc-editor.js';
import { deleteFile, extListOf, uploadFiles, wireUploader } from '../core/uploads.js';

/* ------------------------------------------------------------------
   Menu 4: 문서 (hwp, word, ppt …) — 폴더는 서버의 folders 표, 파일은 folder_id 로 연결
------------------------------------------------------------------- */
const PREVIEW_IMG = ['.png', '.jpg', '.jpeg', '.gif', '.webp'];
const PREVIEW_EXT = ['.pdf', '.txt', '.md', '.csv', ...PREVIEW_IMG];
function openPreview(file) {
  if (!file) return;
  const dlg = $('#previewDialog');
  const src = `/api/files/${file.id}/raw`;
  $('#previewTitle').textContent = file.name;
  $('#previewBody').innerHTML = PREVIEW_IMG.includes(file.ext)
    ? `<img src="${src}" alt="${esc(file.name)}">`
    : `<iframe src="${src}" title="${esc(file.name)}"></iframe>`;
  dlg.showModal();
}
$('#previewDialog').addEventListener('click', (e) => { if (e.target === e.currentTarget || e.target.closest('[data-close]')) e.currentTarget.close(); });
$('#previewDialog').addEventListener('close', () => { $('#previewBody').innerHTML = ''; });

function renderDocuments(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">문서</h1>
        <p class="page-desc">문서 파일을 폴더로 정리해 두고 내려받을 수 있어요. PDF, 이미지, 텍스트는 바로 미리 볼 수 있고, 엑셀(xlsx)·csv·텍스트는 열어서 고친 뒤 저장하면 그 문서가 그대로 바뀝니다.</p>
      </div>
      <button class="btn btn-blue" type="button" id="docAdd">${icon('upload')} 파일 등록</button>
    </header>
    <section class="drop" id="docDrop">
      <div class="card-icon">${icon('upload')}</div>
      <p class="drop-title">여기에 파일을 끌어다 놓으세요</p>
      <p class="drop-sub">${esc(extListOf('document'))}</p>
    </section>
    <section class="card doc-card" style="margin-top:16px">
      <div class="card-head"><h2 class="card-title">등록된 문서</h2><span class="muted" id="docCount"></span></div>
      <div class="doc-tools" id="docTools" hidden>
        <input class="field doc-q" id="docQ" type="search" placeholder="파일·폴더 이름 검색" aria-label="이 메뉴에서 파일 검색" autocomplete="off">
        <select class="field doc-sort" id="docSort" aria-label="정렬">
          <option value="new">최신순</option><option value="old">오래된순</option><option value="name">이름순</option><option value="size">큰 파일순</option>
        </select>
        <button class="btn btn-soft btn-sm" type="button" data-top="newfolder">${icon('folderplus')}<span>새 폴더</span></button>
        <button class="btn btn-soft btn-sm" type="button" data-top="expand"><span>모두 펼치기</span></button>
        <button class="btn btn-soft btn-sm" type="button" data-top="collapse"><span>모두 접기</span></button>
      </div>
      <div class="sel-bar" id="docSel" hidden></div>
      <div id="docList"><p class="empty-inline">불러오는 중…</p></div>
    </section>`;
}

/* ---------- 작은 창들 ---------- */
function dialog(html) {
  const dlg = document.createElement('dialog');
  dlg.className = 'dialog';
  dlg.innerHTML = `<form method="dialog">${html}</form>`;
  document.body.appendChild(dlg);
  return dlg;
}
const buttons = (ok) => `<div class="dialog-actions" style="margin-top:18px"><button class="btn btn-soft" value="cancel">취소</button><button class="btn btn-blue" value="ok">${esc(ok)}</button></div>`;

function askName({ title, text, initial = '', ok = '확인', label = '폴더 이름' }) {
  const dlg = dialog(`<h2>${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ''}<input class="field" id="dlgName" maxlength="60" autocomplete="off" placeholder="${esc(label)}" aria-label="${esc(label)}" value="${esc(initial)}">${buttons(ok)}`);
  return new Promise((resolve) => {
    const input = dlg.querySelector('#dlgName');
    dlg.addEventListener('close', () => { const v = dlg.returnValue === 'ok' ? input.value.trim() : null; dlg.remove(); resolve(v); });
    dlg.showModal(); input.focus(); input.select();
  });
}

// 폴더 고르기: 최상위 또는 폴더 목록(들여쓰기), 새 폴더 이름을 적으면 그 안에 만들어서 씁니다. 취소하면 null, 최상위는 ''
function pickFolder({ title, text, ok, tree, exclude = new Set(), current = '' }) {
  const items = [{ id: '', name: '최상위 (폴더 밖)', depth: 0 }];
  const walk = (pid, depth) => (tree.kids.get(pid) || []).forEach((f) => { if (exclude.has(f.id)) return; items.push({ id: f.id, name: f.name, depth }); walk(f.id, depth + 1); });
  walk('', 1);
  const dlg = dialog(`<h2>${esc(title)}</h2><p>${esc(text)}</p>
    <div class="pick-list" role="radiogroup" aria-label="폴더 선택">${items.map((it, i) => `
      <label class="pick-item" style="--d:${it.depth}"><input type="radio" name="dest" value="${it.id}"${it.id === current ? ' checked' : ''}${!current && i === 0 ? ' checked' : ''}>${icon('folder')}<span>${esc(it.name)}</span></label>`).join('')}</div>
    <input class="field" id="dlgNew" maxlength="60" autocomplete="off" placeholder="새 폴더 이름 (선택 — 고른 폴더 안에 만들어요)" aria-label="새 폴더 이름" style="margin-top:12px">${buttons(ok)}`);
  return new Promise((resolve) => {
    dlg.addEventListener('close', async () => {
      if (dlg.returnValue !== 'ok') { dlg.remove(); return resolve(null); }
      const parent = dlg.querySelector('input[name=dest]:checked')?.value || '';
      const name = dlg.querySelector('#dlgNew').value.trim();
      dlg.remove();
      if (!name) return resolve(parent);
      try { const { folder } = await api('/folders', jsonBody({ kind: 'document', name, parent_id: parent || null })); resolve(folder.id); }
      catch (e) { toast(e.message, true); resolve(null); }
    });
    dlg.showModal();
  });
}

const OPEN_KEY = 'docFoldersOpen';
const loadOpen = () => { try { return new Set(JSON.parse(sessionStorage.getItem(OPEN_KEY) || '[]')); } catch { return new Set(); } };
const saveOpen = (set) => { try { sessionStorage.setItem(OPEN_KEY, JSON.stringify([...set])); } catch { /* 저장 못 해도 동작에는 문제 없음 */ } };

async function mountDocuments(menu, params) {
  const reload = (id) => { const h = `#menu4${id ? `?file=${id}` : ''}`; if (location.hash === h) hooks.show(); else location.hash = h; };
  const list = $('#docList');
  let files, folders;
  try { ({ files, folders } = await api('/files?kind=document')); }
  catch (e) { list.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; return; }
  if (!list.isConnected) return;

  // ---- 트리 만들기 ----
  const byFolder = new Map(folders.map((f) => [f.id, f]));
  const tree = { kids: new Map(), files: new Map() };
  folders.forEach((f) => { const p = byFolder.has(f.parent_id) ? f.parent_id : ''; (tree.kids.get(p) || tree.kids.set(p, []).get(p)).push(f); });
  files.forEach((f) => { const p = byFolder.has(f.folder_id) ? f.folder_id : ''; (tree.files.get(p) || tree.files.set(p, []).get(p)).push(f); });
  const byId = new Map(files.map((f) => [f.id, f]));
  const stats = new Map();   // 폴더별 (하위 폴더 포함) 파일 수·용량
  const statOf = (id) => {
    if (stats.has(id)) return stats.get(id);
    const s = { n: 0, size: 0 };
    (tree.files.get(id) || []).forEach((f) => { s.n++; s.size += f.size; });
    (tree.kids.get(id) || []).forEach((k) => { const t = statOf(k.id); s.n += t.n; s.size += t.size; });
    stats.set(id, s); return s;
  };
  const descendants = (id) => { const out = new Set([id]); (tree.kids.get(id) || []).forEach((k) => descendants(k.id).forEach((x) => out.add(x))); return out; };
  const pathOf = (fid) => { const parts = []; for (let c = byFolder.get(fid); c; c = byFolder.get(c.parent_id)) parts.unshift(c.name); return parts.join(' / '); };

  const open = loadOpen();
  const selected = new Set();
  let q = '', sortBy = 'new';
  const sorters = { new: (a, b) => b.created_at.localeCompare(a.created_at), old: (a, b) => a.created_at.localeCompare(b.created_at), name: (a, b) => a.name.localeCompare(b.name, 'ko'), size: (a, b) => b.size - a.size };

  $('#docCount').textContent = files.length || folders.length ? `파일 ${files.length}개 · ${fmtBytes(files.reduce((s, f) => s + f.size, 0))}${folders.length ? ` · 폴더 ${folders.length}개` : ''}` : '';
  $('#docTools').hidden = false;

  // ---- 업로드: 여러 개면 어느 폴더에 넣을지 물어봄 ----
  wireUploader({
    kind: 'document', button: $('#docAdd'), dropZone: $('#docDrop'), onDone: (f) => reload(f.id),
    beforeUpload: async (picked) => (picked.length < 2 && !folders.length) ? '' : pickFolder({ title: '어느 폴더에 올릴까요?', text: `${picked.length}개 파일을 올립니다.`, ok: '등록', tree }),
  });

  // ---- 그리기 ----
  const row = (f, i, showPath) => `
    <li class="row doc-row" data-id="${f.id}" draggable="true" style="--i:${i}">
      <label class="pick"><input type="checkbox" data-pick="${f.id}" aria-label="${esc(f.name)} 선택"${selected.has(f.id) ? ' checked' : ''}></label>
      ${extBadge(f.ext)}
      <div class="row-main">
        <p class="row-title" title="${esc(f.name)}">${esc(f.name)}</p>
        <p class="row-sub">${fmtBytes(f.size)} · ${fmtDateTime(f.created_at)}${showPath && byFolder.has(f.folder_id) ? ` · <span class="doc-path">${icon('folder')}${esc(pathOf(f.folder_id))}</span>` : ''}</p>
      </div>
      <div class="row-actions doc-actions">
        ${canEdit(f.ext) ? `<button class="ibtn" type="button" data-edit="${f.id}" title="열어서 편집" aria-label="${esc(f.name)} 열어서 편집">${icon('edit')}</button>` : ''}
        ${PREVIEW_EXT.includes(f.ext) ? `<button class="ibtn" type="button" data-preview="${f.id}" title="미리보기" aria-label="${esc(f.name)} 미리보기">${icon('eye')}</button>` : ''}
        ${(config.pdf_sources || []).includes(f.ext) ? `<button class="ibtn" type="button" data-pdf="${f.id}" title="PDF로 변환" aria-label="${esc(f.name)} PDF로 변환">${icon('pdf')}</button>` : ''}
        <a class="ibtn" href="/api/files/${f.id}/raw?download" download title="내려받기" aria-label="${esc(f.name)} 내려받기">${icon('download')}</a>
        <button class="ibtn danger" type="button" data-del="${f.id}" title="삭제" aria-label="${esc(f.name)} 삭제">${icon('trash')}</button>
      </div>
    </li>`;

  const qlow = () => q.toLowerCase();
  const fileHit = (f) => !q || f.name.toLowerCase().includes(qlow());
  const hasHit = (id) => { const f = byFolder.get(id); return !q || (f && f.name.toLowerCase().includes(qlow())) || (tree.files.get(id) || []).some(fileHit) || (tree.kids.get(id) || []).some((k) => hasHit(k.id)); };

  const folderHtml = (f, depth, idx) => {
    if (!hasHit(f.id)) return '';
    const nameHit = q && f.name.toLowerCase().includes(qlow());
    const st = statOf(f.id), isOpen = q ? true : open.has(f.id);
    const subs = (tree.kids.get(f.id) || []).slice().sort((a, b) => a.name.localeCompare(b.name, 'ko'));
    const own = (tree.files.get(f.id) || []).filter((x) => nameHit || fileHit(x)).sort(sorters[sortBy]);
    return `
      <section class="grp${isOpen ? ' open' : ''}" data-fid="${f.id}" style="--i:${idx}">
        <div class="grp-head" draggable="true" data-drag-folder="${f.id}">
          <button class="grp-toggle" type="button" data-toggle="${f.id}" aria-expanded="${isOpen}" aria-controls="fb-${f.id}">
            <svg class="grp-chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>
            <span class="grp-folder">${icon('folder')}</span>
            <span class="grp-name">${esc(f.name)}</span>
            <span class="grp-meta">${st.n ? `${st.n}개 · ${fmtBytes(st.size)}` : '비어 있음'}</span>
          </button>
          <span class="grp-actions">
            <button class="ibtn" type="button" data-fadd="${f.id}" title="이 폴더에 파일 올리기" aria-label="${esc(f.name)}에 파일 올리기">${icon('upload')}</button>
            <button class="ibtn" type="button" data-fsub="${f.id}" title="안에 새 폴더 만들기" aria-label="${esc(f.name)} 안에 새 폴더">${icon('folderplus')}</button>
            <button class="ibtn" type="button" data-fren="${f.id}" title="이름 변경" aria-label="${esc(f.name)} 이름 변경">${icon('edit')}</button>
            <button class="ibtn" type="button" data-fmove="${f.id}" title="다른 폴더로 이동" aria-label="${esc(f.name)} 이동">${icon('move')}</button>
            <button class="ibtn danger" type="button" data-fdel="${f.id}" title="폴더 삭제 (안의 파일은 한 단계 위로)" aria-label="${esc(f.name)} 삭제">${icon('trash')}</button>
          </span>
        </div>
        <div class="grp-body" id="fb-${f.id}"><div class="grp-inner"><div class="grp-content">
          ${subs.map((s, i) => folderHtml(s, depth + 1, i)).join('')}
          ${own.length ? `<ul class="rows">${own.map((x, i) => row(x, i + subs.length, false)).join('')}</ul>` : ''}
          ${!subs.length && !own.length ? '<p class="grp-empty">비어 있어요. 파일을 끌어다 놓거나 위의 올리기 버튼을 눌러 보세요.</p>' : ''}
        </div></div></div>
      </section>`;
  };

  const render = () => {
    const top = (tree.kids.get('') || []).slice().sort((a, b) => a.name.localeCompare(b.name, 'ko'));
    const loose = (tree.files.get('') || []).filter(fileHit).sort(sorters[sortBy]);
    const html = top.map((f, i) => folderHtml(f, 0, i)).join('');
    const searching = q && !html && !loose.length;
    list.innerHTML = !files.length && !folders.length ? '<p class="empty-inline">아직 등록된 문서가 없어요. 위에 파일을 끌어다 놓아 보세요.</p>'
      : searching ? `<p class="empty-inline">"${esc(q)}"에 맞는 파일이나 폴더가 없어요.</p>`
      : `${html}${loose.length ? `${top.length ? '<p class="grp-loose-title">폴더 밖 파일</p>' : ''}<ul class="rows root-rows">${loose.map((f, i) => row(f, i, false)).join('')}</ul>` : ''}`;
    renderSel();
  };

  const renderSel = () => {
    const bar = $('#docSel');
    bar.hidden = !selected.size;
    if (!selected.size) return;
    bar.innerHTML = `<b>${selected.size}개 선택</b>
      <button class="btn btn-blue btn-sm" type="button" data-sel="move">${icon('move')}<span>폴더로 이동</span></button>
      <button class="btn btn-ghost btn-sm" type="button" data-sel="clear">선택 해제</button>`;
  };

  const act = async (fn, msg) => { try { await fn(); if (msg) toast(msg); hooks.show(); } catch (e) { toast(e.message, true); } };
  const moveFiles = (ids, folder_id, msg) => act(() => api('/files/move', jsonBody({ ids, folder_id: folder_id || null })), msg);
  const moveFolder = (id, parent_id, msg) => act(() => api(`/folders/${id}`, jsonBody({ parent_id: parent_id || null })), msg);
  const makeFolder = async (parent_id) => {
    const name = await askName({ title: parent_id ? '하위 폴더 만들기' : '새 폴더', text: parent_id ? `"${byFolder.get(parent_id).name}" 안에 만듭니다.` : '', ok: '만들기' });
    if (!name) { if (name === '') toast('폴더 이름을 입력해 주세요', true); return; }
    if (parent_id) { open.add(parent_id); saveOpen(open); }
    await act(async () => { const { folder } = await api('/folders', jsonBody({ kind: 'document', name, parent_id: parent_id || null })); open.add(folder.id); saveOpen(open); }, `"${name}" 폴더를 만들었어요`);
  };

  // 폴더에 파일 올리기
  const folderInput = document.createElement('input');
  folderInput.type = 'file'; folderInput.multiple = true; folderInput.hidden = true; folderInput.accept = (config.kinds?.document?.ext || []).join(',');
  document.body.appendChild(folderInput);
  lifecycle.cleanups.push(() => folderInput.remove());
  let addTo = '';
  folderInput.addEventListener('change', async () => {
    const picked = [...folderInput.files]; folderInput.value = '';
    if (!addTo || !picked.length) return;
    open.add(addTo); saveOpen(open);
    const last = await uploadFiles('document', picked, addTo);
    if (last) reload(last.id);
  });

  // ---- 위쪽 도구 ----
  $('#docQ').addEventListener('input', (e) => { q = e.target.value.trim(); render(); });
  $('#docSort').addEventListener('change', (e) => { sortBy = e.target.value; render(); });
  $('#docTools').addEventListener('click', (e) => {
    const a = e.target.closest('[data-top]')?.dataset.top;
    if (a === 'newfolder') makeFolder('');
    if (a === 'expand') { folders.forEach((f) => open.add(f.id)); saveOpen(open); render(); }
    if (a === 'collapse') { open.clear(); saveOpen(open); render(); }
  });
  $('#docSel').addEventListener('click', async (e) => {
    const a = e.target.closest('[data-sel]')?.dataset.sel;
    if (a === 'clear') { selected.clear(); list.querySelectorAll('[data-pick]').forEach((b) => { b.checked = false; }); return renderSel(); }
    if (a === 'move') {
      const ids = [...selected];
      const dest = await pickFolder({ title: '폴더로 이동', text: `선택한 ${ids.length}개 파일을 옮깁니다.`, ok: '이동', tree });
      if (dest !== null) moveFiles(ids, dest, `${ids.length}개 파일을 옮겼어요`);
    }
  });

  render();

  // ---- 목록 안의 동작 ----
  list.addEventListener('change', (e) => {
    const box = e.target.closest('[data-pick]');
    if (!box) return;
    if (box.checked) selected.add(box.dataset.pick); else selected.delete(box.dataset.pick);
    renderSel();
  });
  list.addEventListener('click', async (e) => {
    const t = (sel) => e.target.closest(sel);
    const tg = t('[data-toggle]');
    if (tg) {
      const sec = tg.closest('.grp'), on = !sec.classList.contains('open');
      sec.classList.toggle('open', on); tg.setAttribute('aria-expanded', String(on));
      if (on) open.add(tg.dataset.toggle); else open.delete(tg.dataset.toggle);
      return saveOpen(open);
    }
    const add = t('[data-fadd]'); if (add) { addTo = add.dataset.fadd; return folderInput.click(); }
    const sub = t('[data-fsub]'); if (sub) return makeFolder(sub.dataset.fsub);
    const ren = t('[data-fren]');
    if (ren) {
      const f = byFolder.get(ren.dataset.fren);
      const name = await askName({ title: '폴더 이름 변경', text: '', initial: f.name, ok: '변경' });
      if (name && name !== f.name) act(() => api(`/folders/${f.id}`, jsonBody({ name })), `"${name}"(으)로 바꿨어요`);
      return;
    }
    const mv = t('[data-fmove]');
    if (mv) {
      const f = byFolder.get(mv.dataset.fmove);
      const dest = await pickFolder({ title: `"${f.name}" 이동`, text: '이 폴더를 넣을 폴더를 고르세요.', ok: '이동', tree, exclude: descendants(f.id), current: byFolder.has(f.parent_id) ? f.parent_id : '' });
      if (dest !== null && dest !== (f.parent_id || '')) moveFolder(f.id, dest, `"${f.name}" 폴더를 옮겼어요`);
      return;
    }
    const fd = t('[data-fdel]');
    if (fd) { const f = byFolder.get(fd.dataset.fdel); if (await confirmDelete(f.name, '폴더')) act(() => api(`/folders/${f.id}`, { method: 'DELETE' }), `"${f.name}" 폴더를 삭제했어요`); return; }

    const ed = t('[data-edit]'); if (ed) return openEditor(byId.get(ed.dataset.edit), { onSaved: () => reload() });
    const view = t('[data-preview]'); if (view) return openPreview(byId.get(view.dataset.preview));
    const pdf = t('[data-pdf]');
    if (pdf) {
      pdf.disabled = true;
      try {
        const { file } = await api(`/files/${pdf.dataset.pdf}/pdf`, { method: 'POST' });
        toast(`${file.name} 파일을 만들었어요`);
        reload(file.id);
      } catch (err) { toast(err.message, true); pdf.disabled = false; }
      return;
    }
    const btn = t('[data-del]');
    if (!btn) return;
    const file = byId.get(btn.dataset.del);
    if (file && await deleteFile(file)) reload('');
  });

  // ---- 끌어서 옮기기 (파일/폴더 → 폴더 위, 또는 목록 바깥 빈 곳 = 최상위) ----
  let dragging = null;
  const clearOver = () => list.querySelectorAll('.drop-over').forEach((x) => x.classList.remove('drop-over'));
  list.addEventListener('dragstart', (e) => {
    const fr = e.target.closest?.('[data-drag-folder]'), fi = e.target.closest?.('.doc-row');
    if (fr) dragging = { type: 'folder', id: fr.dataset.dragFolder };
    else if (fi) { const id = fi.dataset.id; dragging = { type: 'file', ids: selected.has(id) ? [...selected] : [id] }; }
    else return;
    e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', 'doc-move');
    list.classList.add('dragging');
  });
  list.addEventListener('dragend', () => { dragging = null; list.classList.remove('dragging'); clearOver(); });
  list.addEventListener('dragover', (e) => {
    if (!dragging) return;
    const target = e.target.closest('.grp-head'); e.preventDefault(); clearOver();
    (target || list).classList.add('drop-over');
  });
  list.addEventListener('drop', (e) => {
    if (!dragging) return;
    e.preventDefault();
    const head = e.target.closest('.grp-head');
    const dest = head ? head.closest('.grp').dataset.fid : '';
    const d = dragging; dragging = null; clearOver(); list.classList.remove('dragging');
    if (d.type === 'file') moveFiles(d.ids, dest, `${d.ids.length}개 파일을 옮겼어요`);
    else if (d.id !== dest && !descendants(d.id).has(dest)) moveFolder(d.id, dest, '폴더를 옮겼어요');
  });

  // 검색이나 등록 직후 넘어온 파일을 잠깐 강조 (접힌 폴더 안이면 먼저 펼칩니다)
  const target = params.get('file') && list.querySelector(`[data-id="${CSS.escape(params.get('file'))}"]`);
  if (target) {
    let sec = target.closest('.grp'), nested = false;
    while (sec) {
      nested = true;
      if (!sec.classList.contains('open')) { sec.classList.add('open'); sec.querySelector(':scope > .grp-head [data-toggle]')?.setAttribute('aria-expanded', 'true'); open.add(sec.dataset.fid); }
      sec = sec.parentElement.closest('.grp');
    }
    saveOpen(open);
    target.classList.add('flash');
    setTimeout(() => target.scrollIntoView({ block: 'center', behavior: 'smooth' }), nested ? 500 : 0);
    setTimeout(() => target.classList.remove('flash'), 2400);
  }
}

export { mountDocuments, renderDocuments };
