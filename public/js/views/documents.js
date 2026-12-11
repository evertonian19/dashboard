// Menu 4: 문서
import { api, jsonBody } from '../core/api.js';
import { $, esc, toast } from '../core/dom.js';
import { extBadge, fmtBytes, fmtDateTime } from '../core/format.js';
import { hooks } from '../core/hooks.js';
import { icon } from '../core/icons.js';
import { config, lifecycle } from '../core/state.js';
import { deleteFile, extListOf, uploadFiles, wireUploader } from '../core/uploads.js';

/* ------------------------------------------------------------------
   Menu 4: 문서 (hwp, word, ppt …)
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
        <p class="page-desc">문서 파일을 등록하고 내려받을 수 있어요. PDF, 이미지, 텍스트는 바로 미리 볼 수 있습니다.</p>
      </div>
      <button class="btn btn-blue" type="button" id="docAdd">${icon('upload')} 파일 등록</button>
    </header>
    <section class="drop" id="docDrop">
      <div class="card-icon">${icon('upload')}</div>
      <p class="drop-title">여기에 파일을 끌어다 놓으세요</p>
      <p class="drop-sub">${esc(extListOf('document'))}</p>
    </section>
    <section class="card" style="margin-top:16px">
      <div class="card-head"><h2 class="card-title">등록된 문서</h2><span class="muted" id="docCount"></span></div>
      <div class="sel-bar" id="docSel" hidden></div>
      <div id="docList"><p class="empty-inline">불러오는 중…</p></div>
    </section>`;
}

// 묶음 이름을 묻는 창 (비우면 묶지 않음). 취소하면 null
function askGroup({ title, text, initial = '', ok = '확인', groups = [] }) {
  const dlg = document.createElement('dialog');
  dlg.className = 'dialog';
  dlg.innerHTML = `<form method="dialog">
    <h2>${esc(title)}</h2><p>${esc(text)}</p>
    <input class="field" id="grpName" list="grpNames" maxlength="60" autocomplete="off" placeholder="묶음 이름" aria-label="묶음 이름" value="${esc(initial)}">
    <datalist id="grpNames">${groups.map((g) => `<option value="${esc(g)}"></option>`).join('')}</datalist>
    <div class="dialog-actions" style="margin-top:18px"><button class="btn btn-soft" value="cancel">취소</button><button class="btn btn-blue" value="ok">${esc(ok)}</button></div>
  </form>`;
  document.body.appendChild(dlg);
  return new Promise((resolve) => {
    const input = dlg.querySelector('#grpName');
    dlg.addEventListener('close', () => { const v = dlg.returnValue === 'ok' ? input.value.trim() : null; dlg.remove(); resolve(v); });
    dlg.showModal();
    input.focus(); input.select();
  });
}

const OPEN_KEY = 'docGroupsOpen';
const loadOpen = () => { try { return new Set(JSON.parse(sessionStorage.getItem(OPEN_KEY) || '[]')); } catch { return new Set(); } };
const saveOpen = (set) => { try { sessionStorage.setItem(OPEN_KEY, JSON.stringify([...set])); } catch { /* 저장 못 해도 동작에는 문제 없음 */ } };

async function mountDocuments(menu, params) {
  const reload = (id) => { const h = `#menu4${id ? `?file=${id}` : ''}`; if (location.hash === h) hooks.show(); else location.hash = h; };
  const list = $('#docList');
  let files;
  try { files = (await api('/files?kind=document')).files; }
  catch (e) { list.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; return; }
  if (!list.isConnected) return;
  const groupNames = () => [...new Set(files.map((f) => f.grp).filter(Boolean))];

  // 여러 개를 한꺼번에 올리면 묶을지 물어봅니다 (하나만 올리면 바로 등록)
  wireUploader({
    kind: 'document', button: $('#docAdd'), dropZone: $('#docDrop'), onDone: (f) => reload(f.id),
    beforeUpload: async (picked) => picked.length < 2 ? '' : askGroup({ title: '묶어서 올릴까요?', text: `${picked.length}개 파일을 하나의 묶음으로 등록합니다. 비워 두면 묶지 않고 각각 등록해요.`, ok: '등록', groups: groupNames() }),
  });

  $('#docCount').textContent = files.length ? `${files.length}개 · ${fmtBytes(files.reduce((s, f) => s + f.size, 0))}` : '';
  if (!files.length) { list.innerHTML = '<p class="empty-inline">아직 등록된 문서가 없어요.</p>'; return; }

  const byId = new Map(files.map((f) => [f.id, f]));
  const selected = new Set();
  const open = loadOpen();
  const groups = groupNames().map((name) => ({ name, items: files.filter((f) => f.grp === name) }));   // 목록은 최신순이라 묶음도 최신 파일 순
  const loose = files.filter((f) => !f.grp);

  const row = (f, i = 0) => `
    <li class="row" data-id="${f.id}" style="--i:${i}">
      <label class="pick"><input type="checkbox" data-pick="${f.id}" aria-label="${esc(f.name)} 선택"${selected.has(f.id) ? ' checked' : ''}></label>
      ${extBadge(f.ext)}
      <div class="row-main">
        <p class="row-title" title="${esc(f.name)}">${esc(f.name)}</p>
        <p class="row-sub">${fmtBytes(f.size)} · ${fmtDateTime(f.created_at)} 등록</p>
      </div>
      <div class="row-actions">
        ${PREVIEW_EXT.includes(f.ext) ? `<button class="btn btn-soft btn-sm" type="button" data-preview="${f.id}" aria-label="${esc(f.name)} 미리보기">${icon('eye')}<span>미리보기</span></button>` : ''}
        ${(config.pdf_sources || []).includes(f.ext) ? `<button class="btn btn-soft btn-sm" type="button" data-pdf="${f.id}" aria-label="${esc(f.name)} PDF로 변환">${icon('pdf')}<span>PDF로 변환</span></button>` : ''}
        <a class="btn btn-soft btn-sm" href="/api/files/${f.id}/raw?download" download aria-label="${esc(f.name)} 내려받기">${icon('download')}<span>내려받기</span></a>
        <button class="btn btn-ghost btn-sm" type="button" data-del="${f.id}" aria-label="${esc(f.name)} 삭제">${icon('trash')}<span>삭제</span></button>
      </div>
    </li>`;

  const render = () => {
    list.innerHTML = `
      ${groups.map((g, gi) => `
        <section class="grp${open.has(g.name) ? ' open' : ''}" data-gi="${gi}">
          <div class="grp-head">
            <button class="grp-toggle" type="button" data-toggle="${gi}" aria-expanded="${open.has(g.name)}" aria-controls="grp-body-${gi}">
              <svg class="grp-chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>
              <span class="grp-name">${esc(g.name)}</span>
              <span class="grp-meta">${g.items.length}개 · ${fmtBytes(g.items.reduce((n, f) => n + f.size, 0))}</span>
            </button>
            <span class="grp-actions">
              <button class="btn btn-soft btn-sm" type="button" data-gadd="${gi}">${icon('upload')}<span>파일 추가</span></button>
              <button class="btn btn-soft btn-sm" type="button" data-gren="${gi}"><span>이름 변경</span></button>
              <button class="btn btn-ghost btn-sm" type="button" data-gfree="${gi}"><span>묶음 해제</span></button>
            </span>
          </div>
          <div class="grp-body" id="grp-body-${gi}"><div class="grp-inner"><ul class="rows">${g.items.map((f, i) => row(f, i)).join('')}</ul></div></div>
        </section>`).join('')}
      ${loose.length ? `${groups.length ? '<p class="grp-loose-title">묶이지 않은 파일</p>' : ''}<ul class="rows">${loose.map((f) => row(f)).join('')}</ul>` : ''}`;
    renderSel();
  };

  const renderSel = () => {
    const bar = $('#docSel');
    bar.hidden = !selected.size;
    if (!selected.size) return;
    const anyGrouped = [...selected].some((id) => byId.get(id)?.grp);
    bar.innerHTML = `<b>${selected.size}개 선택</b>
      <button class="btn btn-blue btn-sm" type="button" data-sel="group">묶기</button>
      ${anyGrouped ? '<button class="btn btn-soft btn-sm" type="button" data-sel="free">묶음에서 빼기</button>' : ''}
      <button class="btn btn-ghost btn-sm" type="button" data-sel="clear">선택 해제</button>`;
  };

  const setGroup = async (ids, group, msg) => {
    try { await api('/files/group', jsonBody({ ids, group })); toast(msg); hooks.show(); }
    catch (err) { toast(err.message, true); }
  };
  const groupInput = document.createElement('input');   // 묶음에 파일 추가용
  groupInput.type = 'file'; groupInput.multiple = true; groupInput.hidden = true; groupInput.accept = (config.kinds?.document?.ext || []).join(',');
  document.body.appendChild(groupInput);
  lifecycle.cleanups.push(() => groupInput.remove());
  let addTo = null;
  groupInput.addEventListener('change', async () => {
    const picked = [...groupInput.files]; groupInput.value = '';
    if (!addTo || !picked.length) return;
    open.add(addTo); saveOpen(open);
    const last = await uploadFiles('document', picked, addTo);
    if (last) reload(last.id);
  });

  list.addEventListener('change', (e) => {
    const box = e.target.closest('[data-pick]');
    if (!box) return;
    if (box.checked) selected.add(box.dataset.pick); else selected.delete(box.dataset.pick);
    renderSel();
  });
  $('#docSel').addEventListener('click', async (e) => {
    const act = e.target.closest('[data-sel]')?.dataset.sel;
    if (!act) return;
    if (act === 'clear') { selected.clear(); list.querySelectorAll('[data-pick]').forEach((b) => { b.checked = false; }); return renderSel(); }
    const ids = [...selected];
    if (act === 'free') return setGroup(ids, '', `${ids.length}개를 묶음에서 뺐어요`);
    const first = ids.map((id) => byId.get(id)?.grp).find(Boolean) || '';
    const name = await askGroup({ title: '묶음으로 묶기', text: `선택한 ${ids.length}개 파일을 하나의 묶음으로 만듭니다. 이미 있는 묶음 이름을 쓰면 그 묶음에 들어가요.`, initial: first, ok: '묶기', groups: groupNames() });
    if (!name) { if (name === '') toast('묶음 이름을 입력해 주세요', true); return; }
    open.add(name); saveOpen(open);
    setGroup(ids, name, `"${name}" 묶음으로 묶었어요`);
  });

  render();

  list.addEventListener('click', async (e) => {
    const tg = e.target.closest('[data-toggle]');
    if (tg) {
      const g = groups[+tg.dataset.toggle], sec = tg.closest('.grp');
      const on = !sec.classList.contains('open');
      sec.classList.toggle('open', on); tg.setAttribute('aria-expanded', String(on));
      if (on) open.add(g.name); else open.delete(g.name);
      saveOpen(open); return;
    }
    const add = e.target.closest('[data-gadd]');
    if (add) { addTo = groups[+add.dataset.gadd].name; groupInput.click(); return; }
    const ren = e.target.closest('[data-gren]');
    if (ren) {
      const g = groups[+ren.dataset.gren];
      const name = await askGroup({ title: '묶음 이름 변경', text: '묶음 안의 모든 파일에 새 이름이 적용돼요. 이미 있는 묶음 이름을 쓰면 합쳐집니다.', initial: g.name, ok: '변경', groups: groupNames() });
      if (!name || name === g.name) return;
      if (open.delete(g.name)) open.add(name);
      saveOpen(open);
      return setGroup(g.items.map((f) => f.id), name, `"${name}"(으)로 바꿨어요`);
    }
    const free = e.target.closest('[data-gfree]');
    if (free) { const g = groups[+free.dataset.gfree]; return setGroup(g.items.map((f) => f.id), '', `"${g.name}" 묶음을 풀었어요 (파일은 그대로예요)`); }

    const view = e.target.closest('[data-preview]');
    if (view) return openPreview(files.find((f) => f.id === view.dataset.preview));
    const pdf = e.target.closest('[data-pdf]');
    if (pdf) {
      const label = pdf.querySelector('span');
      pdf.disabled = true; label.textContent = '변환 중…';
      try {
        const { file } = await api(`/files/${pdf.dataset.pdf}/pdf`, { method: 'POST' });
        toast(`${file.name} 파일을 만들었어요`);
        reload(file.id);
      } catch (err) {
        toast(err.message, true);
        pdf.disabled = false; label.textContent = 'PDF로 변환';
      }
      return;
    }
    const btn = e.target.closest('[data-del]');
    if (!btn) return;
    const file = files.find((f) => f.id === btn.dataset.del);
    if (file && await deleteFile(file)) reload('');
  });

  // 검색이나 등록 직후 넘어온 파일을 잠깐 강조 (접힌 묶음 안이면 먼저 펼칩니다)
  const target = params.get('file') && list.querySelector(`[data-id="${CSS.escape(params.get('file'))}"]`);
  if (target) {
    const sec = target.closest('.grp');
    if (sec && !sec.classList.contains('open')) {
      sec.classList.add('open'); sec.querySelector('[data-toggle]').setAttribute('aria-expanded', 'true');
      open.add(groups[+sec.dataset.gi].name); saveOpen(open);
    }
    target.classList.add('flash');
    setTimeout(() => target.scrollIntoView({ block: 'center', behavior: 'smooth' }), sec ? 450 : 0);
    setTimeout(() => target.classList.remove('flash'), 2400);
  }
}

export { mountDocuments, renderDocuments };
