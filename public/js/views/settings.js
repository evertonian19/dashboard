// Menu 5: 설정
import { api, jsonBody } from '../core/api.js';
import { confirmDelete } from '../core/dialogs.js';
import { $, esc, fill, toast } from '../core/dom.js';
import { extBadge, fmtBytes, fmtDateTime } from '../core/format.js';
import { hooks } from '../core/hooks.js';
import { icon } from '../core/icons.js';
import { KIND_LABEL, MENUS } from '../core/registry.js';
import { config } from '../core/state.js';
import qrcode from '../vendor/qrcode.js?v=1';

/* ------------------------------------------------------------------
   Menu 5: 설정 — 메뉴 이름 · 날씨 지역 · 휴지통 · 로그인 기록
------------------------------------------------------------------- */
function renderSettings(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">설정</h1>
      </div>
    </header>
    <form class="card" id="menuForm">
      <div class="card-head"><h2 class="card-title">메뉴 이름</h2><button class="btn btn-blue btn-sm" type="submit">저장</button></div>
      <div class="menu-names">${MENUS.map((m) => `
        <label><span>${icon(m.icon)} ${esc(m.base)}</span><input class="field" type="text" name="${m.id}" maxlength="20" value="${esc(m.label)}" placeholder="${esc(m.base)}"></label>`).join('')}</div>
      <p class="card-note">비워 두면 원래 이름으로 돌아갑니다.</p>
    </form>
    <form class="card" id="cityForm" style="margin-top:16px">
      <div class="card-head"><h2 class="card-title">날씨 지역</h2><span class="muted" id="cityNow"></span></div>
      <div class="inline-form" style="margin-top:0">
        <input class="field" id="cityName" type="text" maxlength="40" placeholder="도시 이름 (예: 대구)" aria-label="도시 이름" autocomplete="off" required>
        <button class="btn btn-soft" type="submit">변경</button>
      </div>
    </form>
    <section class="card" style="margin-top:16px">
      <div class="card-head"><h2 class="card-title">휴지통</h2><button class="btn btn-ghost btn-sm" type="button" id="trashEmpty" hidden>휴지통 비우기</button></div>
      <ul class="rows" id="trash"><li class="empty-inline">불러오는 중…</li></ul>
      <p class="card-note">삭제한 파일과 게시글은 ${config.trash_days || 30}일 동안 보관된 뒤 자동으로 완전히 삭제됩니다.</p>
    </section>
    <section class="card" style="margin-top:16px" id="tfCard">
      <div class="card-head"><h2 class="card-title">2단계 인증 (Authenticator)</h2><span class="chip" id="tfState">…</span></div>
      <div id="tfBody"><p class="empty-inline">불러오는 중…</p></div>
    </section>
    <section class="card" style="margin-top:16px">
      <div class="card-head"><h2 class="card-title">로그인 기록</h2><span class="muted">최근 30건</span></div>
      <ul class="rows" id="logins"><li class="empty-inline">불러오는 중…</li></ul>
    </section>`;
}

function mountSettings() {
  $('#menuForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const labels = {};
    new FormData(e.target).forEach((v, k) => { if (String(v).trim()) labels[k] = String(v).trim(); });
    try {
      config.menus = (await api('/settings/menus', jsonBody({ labels }))).menus;
      hooks.applyMenuNames();
      hooks.show();
      toast('메뉴 이름을 저장했어요');
    } catch (err) { toast(err.message, true); }
  });

  api('/weather').then((w) => { if ($('#cityNow')) $('#cityNow').textContent = `현재: ${w.city}`; }).catch(() => {});
  $('#cityForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const w = await api('/settings/weather', jsonBody({ city: $('#cityName').value }));
      $('#cityNow').textContent = `현재: ${w.city}`;
      $('#cityName').value = '';
      toast(`날씨 지역을 ${w.city}(으)로 바꿨어요`);
    } catch (err) { toast(err.message, true); }
  });

  let items = [];
  const loadTrash = async () => {
    try {
      items = (await api('/trash')).items;
      if (!$('#trash')) return;
      $('#trashEmpty').hidden = !items.length;
      $('#trash').innerHTML = items.length ? items.map((t, i) => `
        <li class="row">
          ${t.type === 'file' ? extBadge(t.name.includes('.') ? t.name.split('.').pop() : '') : `<span class="mini-icon">${icon('note')}</span>`}
          <div class="row-main">
            <p class="row-title" title="${esc(t.name)}">${esc(t.name)}</p>
            <p class="row-sub">${esc(KIND_LABEL[t.kind] || '첨부')}${t.type === 'file' ? ` · ${fmtBytes(t.size)}` : ''} · ${fmtDateTime(t.deleted_at)} 삭제</p>
          </div>
          <div class="row-actions">
            <button class="btn btn-soft btn-sm" type="button" data-restore="${i}">${icon('restore')}<span>복구</span></button>
            <button class="btn btn-ghost btn-sm" type="button" data-purge="${i}">${icon('trash')}<span>완전 삭제</span></button>
          </div>
        </li>`).join('') : '<li class="empty-inline">휴지통이 비어 있어요.</li>';
    } catch (e) { fill('#trash', `<li class="empty-inline">${esc(e.message)}</li>`); }
  };
  $('#trash').addEventListener('click', async (e) => {
    const restore = e.target.closest('[data-restore]'), purge = e.target.closest('[data-purge]');
    const item = items[(restore || purge)?.dataset[restore ? 'restore' : 'purge']];
    if (!item) return;
    try {
      if (restore) { await api('/trash/restore', jsonBody({ type: item.type, id: item.id })); toast(`${item.name} 복구했어요`); }
      else if (await confirmDelete(item.name, '영구 삭제')) { await api(`/trash/${item.type}/${item.id}`, { method: 'DELETE' }); toast('완전히 삭제했어요'); }
      else return;
      loadTrash();
    } catch (err) { toast(err.message, true); }
  });
  $('#trashEmpty').addEventListener('click', async () => {
    if (!(await confirmDelete('', '휴지통 비우기', '비우기'))) return;
    try { await api('/trash', { method: 'DELETE' }); toast('휴지통을 비웠어요'); loadTrash(); }
    catch (err) { toast(err.message, true); }
  });
  loadTrash();
  mountTotp();

  api('/logins').then(({ logins }) => fill('#logins', logins.length ? logins.map((l) => `
    <li class="row">
      <span class="chip ${l.ok ? 'add' : 'del'}">${l.ok ? '성공' : '실패'}</span>
      <div class="row-main">
        <p class="row-title">${esc(l.username || '(빈 아이디)')}</p>
        <p class="row-sub">${fmtDateTime(l.at)} · ${esc(l.ip)}</p>
      </div>
    </li>`).join('') : '<li class="empty-inline">기록이 없어요.</li>'))
    .catch((e) => fill('#logins', `<li class="empty-inline">${esc(e.message)}</li>`));
}

/* 2단계 인증: 비밀번호 확인 → 키 등록 → 6자리 확인 → 복구코드 */
function mountTotp() {
  const body = $('#tfBody');
  const spaced = (k) => k.replace(/(.{4})/g, '$1 ').trim();
  const copy = (t) => navigator.clipboard.writeText(t).then(() => toast('복사했어요')).catch(() => toast('복사하지 못했어요', true));
  const ask = (path, data) => api(path, jsonBody(data));

  async function home() {
    let st;
    try { st = await api('/totp/status'); } catch (e) { body.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; return; }
    $('#tfState').textContent = st.enabled ? '사용 중' : '꺼짐';
    $('#tfState').className = `chip ${st.enabled ? 'add' : 'del'}`;
    body.innerHTML = `
      <p class="card-note">크롬 확장 Authenticator나 Google Authenticator 앱에서 만든 6자리 코드로 로그인해요.${st.enabled ? ` 남은 복구코드 ${st.recovery_left}개.` : ''}</p>
      <form class="inline-form" id="tfStart">
        <input class="field" id="tfPw" type="password" placeholder="비밀번호 확인" autocomplete="current-password" required>
        <button class="btn btn-blue" type="submit">${st.enabled ? '새 기기로 다시 등록' : '등록 시작'}</button>
      </form>
      ${st.enabled ? `<form class="inline-form" id="tfOff">
        <input class="field" id="tfOffPw" type="password" placeholder="비밀번호" autocomplete="current-password" required>
        <input class="field" id="tfOffCode" type="text" placeholder="앱의 6자리 또는 복구코드" autocomplete="off" required>
        <button class="btn btn-ghost" type="submit">끄기</button></form>` : ''}`;
    $('#tfStart').addEventListener('submit', async (e) => {
      e.preventDefault();
      try { begin(await ask('/totp/setup', { password: $('#tfPw').value })); } catch (err) { toast(err.message, true); }
    });
    const off = $('#tfOff');
    if (off) off.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!window.confirm('2단계 인증을 끌까요? 비밀번호만으로 로그인하게 돼요.')) return;
      try { await ask('/totp/disable', { password: $('#tfOffPw').value, code: $('#tfOffCode').value }); toast('2단계 인증을 껐어요'); home(); }
      catch (err) { toast(err.message, true); }
    });
  }

  function qrImg(text) {
    const q = qrcode(0, 'M');
    q.addData(text);
    q.make();
    return `data:image/svg+xml;utf8,${encodeURIComponent(q.createSvgTag(5, 4))}`;
  }

  function begin({ secret, uri }) {
    body.innerHTML = `
      <ol class="card-note" style="padding-left:18px;line-height:1.8">
        <li>크롬 확장 <b>Authenticator</b>를 열고 <b>스캔 아이콘</b>(QR 모양)을 눌러요.</li>
        <li>아래 QR 위로 영역을 끌어 선택하면 등록돼요.</li>
        <li>앱에 뜬 6자리 코드를 아래에 입력해요.</li>
      </ol>
      <div style="background:#fff;padding:10px;width:max-content;border-radius:8px;margin:8px 0"><img src="${qrImg(uri)}" alt="등록 QR 코드" style="display:block;width:220px;height:220px;image-rendering:pixelated"></div>
      <p class="card-note">스캔이 안 되면 키를 직접 입력하세요.</p>
      <div class="inline-form"><input class="field" readonly value="${esc(spaced(secret))}" aria-label="등록 키" style="font-family:monospace;letter-spacing:.06em"><button class="btn btn-soft" type="button" id="tfCopy">키 복사</button></div>
      <form class="inline-form" id="tfConfirm">
        <input class="field" id="tfCode" type="text" inputmode="numeric" maxlength="7" placeholder="6자리 코드" autocomplete="one-time-code" required>
        <button class="btn btn-blue" type="submit">확인</button>
        <button class="btn btn-ghost" type="button" id="tfCancel">취소</button>
      </form>`;
    $('#tfCopy').addEventListener('click', () => copy(secret));
    $('#tfCancel').addEventListener('click', home);
    $('#tfConfirm').addEventListener('submit', async (e) => {
      e.preventDefault();
      try { done((await ask('/totp/enable', { code: $('#tfCode').value })).recovery); } catch (err) { toast(err.message, true); }
    });
  }

  function done(codes) {
    $('#tfState').textContent = '사용 중';
    $('#tfState').className = 'chip add';
    body.innerHTML = `
      <p class="card-note"><b>복구코드</b>예요. 앱을 잃어버렸을 때 한 번씩 쓸 수 있어요. 지금 안전한 곳에 저장하세요. 다시 볼 수 없어요.</p>
      <pre class="card-note" style="font-size:15px;line-height:1.9;user-select:all">${codes.map(esc).join('\n')}</pre>
      <div class="inline-form"><button class="btn btn-soft" type="button" id="tfCopyCodes">복사</button><button class="btn btn-blue" type="button" id="tfDone">저장했어요</button></div>`;
    $('#tfCopyCodes').addEventListener('click', () => copy(codes.join('\n')));
    $('#tfDone').addEventListener('click', home);
  }
  home();
}

export { mountSettings, renderSettings };
