// 암호 메모 (Menu 9): 메모마다 암호를 걸어 브라우저에서 암호화해 저장합니다.
import { api, jsonBody } from '../core/api.js';
import { confirmDelete } from '../core/dialogs.js';
import { $, esc, toast } from '../core/dom.js';
import { fmtDateTime } from '../core/format.js';
import { icon } from '../core/icons.js';
import { lifecycle } from '../core/state.js';
import { cryptoAvailable, decrypt, encrypt } from '../core/vault-crypto.js';

/* ------------------------------------------------------------------
   암호 메모
   - 제목은 그대로, 내용만 암호화해서 서버에 저장 (서버는 암호도 평문도 모릅니다)
   - 열어 둔 평문과 암호는 이 화면의 메모리에만 있고, 5분 지나거나 화면을 떠나면 지웁니다
------------------------------------------------------------------- */
const AUTO_LOCK_MS = 5 * 60 * 1000;
const MAX_BODY = 4000;

function ago(iso) {
  const sec = (Date.now() - new Date(iso).getTime()) / 1000;
  if (!(sec >= 0) || sec > 7 * 86400) return fmtDateTime(iso);
  if (sec < 60) return '방금 전';
  if (sec < 3600) return `${Math.floor(sec / 60)}분 전`;
  if (sec < 86400) return `${Math.floor(sec / 3600)}시간 전`;
  return `${Math.floor(sec / 86400)}일 전`;
}

function renderVault(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">${esc(menu.label)}</h1>
        <p class="page-desc">계정 비밀번호처럼 남에게 보이면 안 되는 짧은 메모예요. 메모마다 암호를 걸어 브라우저에서 암호화한 뒤 저장하고, 암호를 입력해야 볼 수 있어요.</p>
      </div>
      <button class="btn btn-blue" type="button" id="vaultNew">${icon('plus')} 새 암호 메모</button>
    </header>
    <p class="vault-warn" id="vaultNoCrypto" hidden>이 주소에서는 암호화를 쓸 수 없어요. <b>localhost</b> 또는 <b>https</b> 주소로 접속해 주세요.</p>
    <form class="card vault-form" id="vaultForm" hidden autocomplete="off">
      <div class="card-head"><h2 class="card-title">새 암호 메모</h2></div>
      <div class="vault-fields">
      <input class="field" id="vTitle" type="text" maxlength="60" placeholder="제목 (예: 네이버 계정)" aria-label="제목" autocomplete="off" required>
      <textarea class="field" id="vBody" rows="5" maxlength="${MAX_BODY}" placeholder="내용 (이 부분만 암호화돼요)" aria-label="내용" required></textarea>
      <div class="vault-pw">
        <input class="field" id="vPw" type="password" placeholder="암호" aria-label="암호" autocomplete="new-password" required>
        <input class="field" id="vPw2" type="password" placeholder="암호 확인" aria-label="암호 확인" autocomplete="new-password" required>
      </div>
      <p class="vault-warn">암호를 잊으면 <b>아무도 복구할 수 없어요.</b> 서버에는 암호가 저장되지 않아요.</p>
      <div class="vault-actions"><span class="spacer"></span>
        <button class="btn btn-ghost" type="button" id="vCancel">취소</button>
        <button class="btn btn-blue" type="submit" id="vSave">암호화해서 저장</button></div>
      </div>
    </form>
    <section class="card" style="margin-top:16px">
      <div class="card-head"><h2 class="card-title">내 암호 메모 <span class="muted" id="vaultCount"></span></h2></div>
      <ul class="rows vault-list" id="vaultList"><li class="empty-inline">불러오는 중…</li></ul>
    </section>`;
}

function mountVault(menu, params) {
  const list = $('#vaultList');
  let notes = [];
  // 열려 있는 메모 하나: { id, mode: 'unlock'|'view'|'edit', rec, pw, body, err, busy }
  let st = null;
  let timer = null;

  const lock = () => { clearTimeout(timer); st = null; draw(); };
  const touch = () => {   // 입력이 있을 때마다 자동 잠금 시간을 다시 잰다
    clearTimeout(timer);
    if (st && st.mode !== 'unlock') timer = setTimeout(() => { lock(); toast('자동으로 잠겼어요'); }, AUTO_LOCK_MS);
  };
  const onHidden = () => { if (document.hidden && st && st.mode !== 'unlock') lock(); };
  document.addEventListener('visibilitychange', onHidden);
  lifecycle.cleanups.push(() => { document.removeEventListener('visibilitychange', onHidden); clearTimeout(timer); st = null; });

  const panel = (n) => {
    if (!st || st.id !== n.id) return '';
    if (st.mode === 'unlock') {
      return `<form class="vault-unlock" data-unlock="${n.id}" autocomplete="off">
        <input class="field" type="password" data-vpw placeholder="이 메모의 암호" aria-label="${esc(n.title)} 암호" autocomplete="off" required>
        <button class="btn btn-blue" type="submit" ${st.busy ? 'disabled' : ''}>${st.busy ? '여는 중…' : '열기'}</button>
        <button class="btn btn-ghost" type="button" data-vclose>닫기</button>
        ${st.err ? `<span class="vault-err" role="alert">${esc(st.err)}</span>` : ''}
      </form>`;
    }
    if (st.mode === 'edit') {
      return `<form class="vault-edit" data-save="${n.id}" autocomplete="off">
        <input class="field" data-etitle type="text" maxlength="60" value="${esc(n.title)}" aria-label="제목" required>
        <textarea class="field" data-ebody rows="5" maxlength="${MAX_BODY}" aria-label="내용" required>${esc(st.body)}</textarea>
        <input class="field" data-enew type="password" placeholder="새 암호 (바꿀 때만 입력, 비우면 지금 암호 그대로)" aria-label="새 암호" autocomplete="new-password">
        ${st.err ? `<span class="vault-err" role="alert">${esc(st.err)}</span>` : ''}
        <div class="vault-actions"><span class="spacer"></span>
          <button class="btn btn-ghost" type="button" data-ecancel>취소</button>
          <button class="btn btn-blue" type="submit" ${st.busy ? 'disabled' : ''}>${st.busy ? '저장 중…' : '암호화해서 저장'}</button></div>
      </form>`;
    }
    return `<div class="vault-open">
      <div class="vault-body" id="vaultBody">${esc(st.body)}</div>
      <div class="vault-actions">
        <span class="muted">5분 동안 입력이 없으면 자동으로 잠겨요</span><span class="spacer"></span>
        <button class="btn btn-ghost btn-sm" type="button" data-vcopy>복사</button>
        <button class="btn btn-ghost btn-sm" type="button" data-vedit>수정</button>
        <button class="btn btn-ghost btn-sm" type="button" data-vdel>삭제</button>
        <button class="btn btn-soft btn-sm" type="button" data-vlock>${icon('lock')} 잠금</button>
      </div></div>`;
  };

  function draw(focus) {
    $('#vaultCount').textContent = notes.length ? `${notes.length}개` : '';
    list.innerHTML = notes.map((n) => `
      <li class="vault-item${st && st.id === n.id ? ' is-open' : ''}" data-id="${n.id}">
        <button class="vault-row" type="button" data-toggle="${n.id}" aria-expanded="${st && st.id === n.id ? 'true' : 'false'}">
          <span class="vault-ico">${icon('lock')}</span>
          <span class="vault-title">${esc(n.title)}</span>
          <span class="vault-when">${ago(n.updated_at)}</span>
        </button>
        ${panel(n)}
      </li>`).join('') || '<li class="empty-inline">아직 암호 메모가 없어요. 위의 “새 암호 메모”로 만들어 보세요.</li>';
    if (focus) { const el = list.querySelector(focus); if (el) el.focus(); }
  }

  const load = async () => {
    try { ({ notes } = await api('/vault')); }
    catch (e) { list.innerHTML = `<li class="empty-inline">${esc(e.message)}</li>`; return; }
    if (!list.isConnected) return;
    draw();
  };

  // ---- 새 메모
  const form = $('#vaultForm');
  const closeForm = () => { form.hidden = true; form.reset(); };
  const openForm = () => { form.hidden = false; $('#vTitle').focus(); };
  $('#vaultNew').addEventListener('click', openForm);
  $('#vCancel').addEventListener('click', closeForm);
  form.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeForm(); });
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if ($('#vPw').value !== $('#vPw2').value) { toast('암호와 암호 확인이 달라요', true); return; }
    if ($('#vPw').value.length < 4) { toast('암호는 4자 이상으로 해 주세요', true); return; }
    const btn = $('#vSave'); btn.disabled = true; btn.textContent = '암호화 중…';
    try {
      const blob = await encrypt($('#vBody').value, $('#vPw').value);
      await api('/vault', jsonBody({ title: $('#vTitle').value, ...blob }));
      closeForm(); toast('암호 메모를 저장했어요'); await load();
    } catch (err) { toast(err.message, true); }
    btn.disabled = false; btn.textContent = '암호화해서 저장';
  });

  // ---- 목록: 열기·잠금·수정·삭제
  list.addEventListener('input', touch);
  list.addEventListener('click', async (e) => {
    touch();
    const tog = e.target.closest('[data-toggle]');
    if (tog) {
      const id = tog.dataset.toggle;
      if (st && st.id === id) { lock(); return; }
      clearTimeout(timer);
      st = { id, mode: 'unlock' }; draw('[data-vpw]');
      return;
    }
    if (e.target.closest('[data-vclose]') || e.target.closest('[data-vlock]')) { lock(); return; }
    if (e.target.closest('[data-vedit]')) { st.mode = 'edit'; st.err = ''; draw('[data-ebody]'); return; }
    if (e.target.closest('[data-ecancel]')) { st.mode = 'view'; st.err = ''; draw(); return; }
    if (e.target.closest('[data-vcopy]')) {
      try { await navigator.clipboard.writeText(st.body); toast('복사했어요'); }
      catch (err) {   // 클립보드를 못 쓰면 내용을 선택해 둔다
        const r = document.createRange(); r.selectNodeContents($('#vaultBody'));
        const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
        toast('복사하지 못했어요. 선택된 내용을 Ctrl+C 로 복사해 주세요', true);
      }
      return;
    }
    if (e.target.closest('[data-vdel]')) {
      const n = notes.find((x) => x.id === st.id);
      if (!(await confirmDelete(n.title, '암호 메모'))) return;
      try { await api(`/vault/${st.id}`, { method: 'DELETE' }); lock(); toast('암호 메모를 삭제했어요'); await load(); }
      catch (err) { toast(err.message, true); }
    }
  });

  list.addEventListener('submit', async (e) => {
    e.preventDefault();
    touch();
    const unlock = e.target.closest('[data-unlock]');
    if (unlock && st && st.mode === 'unlock' && !st.busy) {
      const pw = unlock.querySelector('[data-vpw]').value;
      st.busy = true; st.err = ''; draw();
      try {
        const { note } = await api(`/vault/${st.id}`);
        const body = await decrypt(note, pw);
        Object.assign(st, { mode: 'view', rec: note, pw, body, busy: false });
        touch(); draw();
      } catch (err) { if (st) { st.busy = false; st.err = err.message; draw('[data-vpw]'); } }
      return;
    }
    const save = e.target.closest('[data-save]');
    if (save && st && st.mode === 'edit' && !st.busy) {
      const title = save.querySelector('[data-etitle]').value;
      const body = save.querySelector('[data-ebody]').value;
      const next = save.querySelector('[data-enew]').value;
      if (next && next.length < 4) { st.err = '새 암호는 4자 이상으로 해 주세요'; draw(); return; }
      st.busy = true; st.err = ''; draw();
      try {
        const pw = next || st.pw;
        const blob = await encrypt(body, pw);
        await api(`/vault/${st.id}`, jsonBody({ title, ...blob }));
        Object.assign(st, { mode: 'view', pw, body, busy: false });
        toast('저장했어요'); await load(); touch();
      } catch (err) { if (st) { st.busy = false; st.err = err.message; draw(); } }
    }
  });

  if (!cryptoAvailable()) {
    $('#vaultNoCrypto').hidden = false;
    $('#vaultNew').disabled = true;
  }
  load().then(() => {
    if (params && params.get('open') && notes.some((n) => n.id === params.get('open'))) {
      st = { id: params.get('open'), mode: 'unlock' }; draw('[data-vpw]');
      list.querySelector('.is-open')?.scrollIntoView({ block: 'center' });
    }
  });
  if (params && params.get('new')) openForm();
}

export { mountVault, renderVault };
