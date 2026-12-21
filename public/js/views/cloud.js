// Menu 11: 클라우드 — 고객사별 NCP(공공) 계정 키를 등록하고, 이후 구성 조회·아키텍처 화면의 바탕이 됩니다.
import { api, jsonBody } from '../core/api.js';
import { confirmDelete } from '../core/dialogs.js';
import { $, esc, toast } from '../core/dom.js';
import { fmtDateTime } from '../core/format.js';
import { icon } from '../core/icons.js';

function renderCloud(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">${esc(menu.label)}</h1>
        <p class="page-desc">고객사마다 NAVER Cloud(공공) 계정의 API 인증키를 등록해 두면, 서버·스토리지·백업 구성을 고객사별로 조회할 수 있어요.</p>
      </div>
    </header>
    <section class="card cloud-card">
      <div class="card-head"><h2 class="card-title">고객사 계정 <span class="muted" id="ncpCount"></span></h2></div>
      <div class="ncp-list" id="ncpList"><p class="empty-inline">불러오는 중…</p></div>
    </section>
    <form class="card ncp-form" id="ncpForm" autocomplete="off" style="margin-top:16px">
      <div class="card-head"><h2 class="card-title" id="ncpFormTitle">고객사 추가</h2></div>
      <div class="ncp-fields">
        <input class="field" id="ncpName" type="text" maxlength="40" placeholder="고객사 이름 (예: 서울연구원)" aria-label="고객사 이름" autocomplete="off" required>
        <input class="field" id="ncpAccess" type="text" maxlength="200" placeholder="Access Key ID (예: ncp_iam_…)" aria-label="Access Key ID" autocomplete="off" spellcheck="false">
        <input class="field" id="ncpSecret" type="password" maxlength="200" placeholder="Secret Key" aria-label="Secret Key" autocomplete="new-password" spellcheck="false">
        <div class="ncp-actions">
          <button class="btn btn-blue" type="submit" id="ncpSave">${icon('plus')} 연결 확인 후 저장</button>
          <button class="btn btn-ghost" type="button" id="ncpCancel" hidden>취소</button>
        </div>
      </div>
      <p class="ncp-note">조회만 하는 <b>읽기 전용 권한</b>의 키를 권장해요. Secret Key는 저장 후 다시 보이지 않고 이 서버의 보호된 파일에만 보관돼요. 저장 전에 실제로 연결해 보고, 실패하면 저장하지 않아요.</p>
    </form>`;
}

function mountCloud() {
  const list = $('#ncpList'), form = $('#ncpForm');
  let accounts = [], editing = null;
  const resetForm = () => {
    editing = null; form.reset(); $('#ncpFormTitle').textContent = '고객사 추가';
    $('#ncpSave').lastChild.textContent = ' 연결 확인 후 저장'; $('#ncpCancel').hidden = true;
  };
  const draw = () => {
    $('#ncpCount').textContent = accounts.length ? `${accounts.length}곳` : '';
    list.innerHTML = accounts.length ? accounts.map((a) => `
      <div class="ncp-row" data-id="${a.id}">
        <div class="ncp-main">
          <p class="ncp-name">${esc(a.name)}</p>
          <p class="ncp-sub">${esc(a.access_key)}${a.checked_at ? ` · 서버 ${a.servers ?? '?'}대 · ${fmtDateTime(a.checked_at)} 확인` : ''}</p>
        </div>
        <div class="ncp-btns">
          <button class="btn btn-soft btn-sm" type="button" data-test="${a.id}">연결 테스트</button>
          <button class="icon-btn icon-btn-sm" type="button" data-edit="${a.id}" aria-label="${esc(a.name)} 수정" title="수정">${icon('edit')}</button>
          <button class="icon-btn icon-btn-sm" type="button" data-del="${a.id}" aria-label="${esc(a.name)} 삭제" title="삭제">${icon('close')}</button>
        </div>
      </div>`).join('') : '<p class="empty-inline">아직 등록된 고객사가 없어요. 아래에서 고객사 이름과 인증키를 추가해 보세요.</p>';
  };
  const load = async () => {
    try { accounts = (await api('/ncp/accounts')).accounts; draw(); }
    catch (e) { list.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; }
  };
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = $('#ncpSave'); btn.disabled = true;
    try {
      const body = { name: $('#ncpName').value, access_key: $('#ncpAccess').value, secret_key: $('#ncpSecret').value };
      await api(editing ? `/ncp/accounts/${editing}` : '/ncp/accounts', jsonBody(body));
      toast(editing ? '저장했어요' : '연결을 확인하고 저장했어요');
      resetForm(); await load();
    } catch (err) { toast(err.message, true); }
    btn.disabled = false;
    $('#ncpSecret').value = '';
  });
  $('#ncpCancel').addEventListener('click', resetForm);
  list.addEventListener('click', async (e) => {
    const t = e.target.closest('[data-test],[data-edit],[data-del]'); if (!t) return;
    const id = t.dataset.test || t.dataset.edit || t.dataset.del, a = accounts.find((x) => x.id === id); if (!a) return;
    if (t.dataset.test) {
      t.disabled = true; t.textContent = '확인 중…';
      try { const { account } = await api(`/ncp/accounts/${id}/test`, jsonBody({})); accounts = accounts.map((x) => (x.id === id ? account : x)); toast(`${a.name}: 연결 정상 (서버 ${account.servers}대)`); }
      catch (err) { toast(`${a.name}: ${err.message}`, true); }
      draw();
    } else if (t.dataset.edit) {
      editing = id; $('#ncpName').value = a.name; $('#ncpAccess').value = ''; $('#ncpSecret').value = '';
      $('#ncpFormTitle').textContent = `${a.name} 수정 (키를 바꿀 때만 두 칸을 모두 입력)`;
      $('#ncpSave').lastChild.textContent = ' 저장'; $('#ncpCancel').hidden = false; $('#ncpName').focus();
    } else if (await confirmDelete(a.name, '고객사 계정')) {
      try { await api(`/ncp/accounts/${id}`, { method: 'DELETE' }); if (editing === id) resetForm(); await load(); }
      catch (err) { toast(err.message, true); }
    }
  });
  load();
}

export { mountCloud, renderCloud };
