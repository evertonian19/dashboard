// Menu 12: 고객사 — 고객사를 고르면 NCP 구성(서버·스토리지·백업·네트워크)과 전체 아키텍처 한 장을 보여 줍니다.
import { api, jsonBody } from '../core/api.js';
import { $, esc, toast } from '../core/dom.js';
import { fmtDateTime } from '../core/format.js';
import { icon } from '../core/icons.js';
import { zoomView } from '../core/zoomview.js';

const TABS = [['overview', '개요'], ['servers', '서버'], ['storages', '스토리지'], ['backup', '백업·스냅샷'], ['network', '네트워크'], ['arch', '아키텍처']];
const LEVEL = { error: ['오류', 'ck-bad'], warn: ['주의', 'ck-warn'], info: ['참고', 'ck-info'] };

function renderCustomers(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">${esc(menu.label)}</h1>
        <p class="page-desc">고객사를 고르면 서버·스토리지·백업·네트워크 구성과 전체 아키텍처를 한 장으로 볼 수 있어요.</p>
      </div>
    </header>
    <section class="card cust-card">
      <div class="cust-bar">
        <select class="field cust-select" id="custSel" aria-label="고객사 선택"></select>
        <button class="btn btn-blue" type="button" id="custCollect">${icon('restore')} 지금 수집</button>
        <span class="muted" id="custAt"></span>
      </div>
      <nav class="tabs cat-tabs" id="custTabs" aria-label="구성 보기"></nav>
      <div id="custBody" class="cust-body"><p class="empty-inline">불러오는 중…</p></div>
    </section>`;
}

const table = (head, rows) => rows.length ? `<div class="cust-table-wrap"><table class="cust-table"><thead><tr>${head.map((h) => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : '<p class="empty-inline">해당하는 항목이 없어요.</p>';
const day = (s) => (s || '').slice(0, 10) || '-';
const stat = (k, v, sub = '') => `<div class="cust-stat"><span>${k}</span><b>${v}</b>${sub ? `<small>${sub}</small>` : ''}</div>`;
const gb = (n) => (n >= 1024 ? `${(n / 1024).toFixed(1)}TB` : `${Math.round(n)}GB`);

function mountCustomers() {
  const sel = $('#custSel'), body = $('#custBody'), tabs = $('#custTabs'), at = $('#custAt'), btn = $('#custCollect');
  let list = [], cur = null, tab = 'overview', busy = false;

  const drawTabs = () => { tabs.innerHTML = TABS.map(([id, l]) => `<a class="tab" href="#" data-t="${id}" ${tab === id ? 'aria-current="true"' : ''}>${l}</a>`).join(''); };

  const view = {
    overview(inv) {
      const bk = inv.servers.filter((s) => s.snapshots || s.images).length;
      return `<div class="cust-stats">${stat('서버', `${inv.servers.length}대`, `실행 ${inv.servers.filter((s) => s.status === 'RUN').length}`)}${stat('블록 스토리지', `${inv.storages.length}개`, gb(inv.storages.reduce((a, s) => a + (s.size_gb || 0), 0)))}${stat('백업 있는 서버', `${bk}/${inv.servers.length}`, '스냅샷·이미지 기준')}${stat('스냅샷', `${inv.snapshots.length}개`)}${stat('서버 이미지', `${inv.images.length}개`)}${stat('로드밸런서', `${inv.lbs.length}개`)}${stat('공인 IP', `${inv.publicips.length}개`)}${stat('VPC / 서브넷', `${inv.vpcs.length} / ${inv.subnets.length}`)}</div>
        <h3 class="cust-h">점검 결과</h3>
        ${inv.checks.length ? `<ul class="ck-list">${inv.checks.map((c) => `<li class="${LEVEL[c.level][1]}"><b>${LEVEL[c.level][0]}</b>${esc(c.text)}</li>`).join('')}</ul>` : '<p class="empty-inline">특별히 눈에 띄는 문제가 없어요.</p>'}
        <p class="ncp-note">백업은 공공 플랫폼에 일반 백업 API가 없어 <b>블록 스토리지 스냅샷 + 서버 이미지</b>로 판단해요. 데이터베이스 자체 백업은 포함되지 않아요.</p>`;
    },
    servers: (inv) => table(['서버', '상태', '스펙', '사설 IP', '공인 IP', 'ACG', '스토리지', '마지막 백업'], inv.servers.map((s) => [`<b>${esc(s.name)}</b>`, esc(s.status), `${esc(s.spec || '')} ${s.cpu || '?'}vCPU/${s.mem_gb || '?'}GB`, esc(s.private_ip || '-'), esc(s.public_ip || '-'), esc((s.acg || []).join(', ') || '-'), `${(s.storages || []).length}개`, s.last_backup ? day(s.last_backup) : '<span class="ck-bad-t">없음</span>'])),
    storages: (inv) => table(['스토리지', '서버', '크기', '타입', '상태', '스냅샷', '생성일'], inv.storages.map((s) => [`<b>${esc(s.name)}</b>`, esc(s.server_name || '-'), gb(s.size_gb || 0), esc(s.type || ''), esc(s.status || ''), `${s.snapshots || 0}개`, day(s.created)])),
    backup: (inv) => `<h3 class="cust-h">스냅샷 (${inv.snapshots.length})</h3>${table(['스냅샷', '원본 스토리지', '크기', '상태', '생성일'], inv.snapshots.map((s) => [`<b>${esc(s.name)}</b>`, esc((inv.storages.find((x) => x.no === s.storage) || {}).name || s.storage || '-'), gb(s.size_gb || 0), esc(s.status || ''), day(s.created)]))}
      <h3 class="cust-h">서버 이미지 (${inv.images.length})</h3>${table(['이미지', '원본 서버', '크기', '상태', '생성일'], inv.images.map((s) => [`<b>${esc(s.name)}</b>`, esc((inv.servers.find((x) => x.no === s.server) || {}).name || s.server || '-'), gb(s.size_gb || 0), esc(s.status || ''), day(s.created)]))}`,
    network: (inv) => `<h3 class="cust-h">VPC · 서브넷</h3>${table(['서브넷', 'VPC', 'CIDR', '구분', 'Zone'], inv.subnets.map((s) => [`<b>${esc(s.name)}</b>`, esc((inv.vpcs.find((v) => v.no === s.vpc) || {}).name || ''), esc(s.cidr || ''), esc(s.type || ''), esc(s.zone || '')]))}
      <h3 class="cust-h">로드밸런서 · NAT · 공인 IP</h3>${table(['종류', '이름', '주소', '비고'], [...inv.lbs.map((l) => ['로드밸런서', `<b>${esc(l.name)}</b>`, esc((l.ips || []).join(', ')), esc(`${l.type} · ${l.network}`)]), ...inv.nats.map((n) => ['NAT', `<b>${esc(n.name)}</b>`, esc(n.ip || ''), '']), ...inv.publicips.map((p) => ['공인 IP', esc(p.ip || ''), esc(p.target_name || '-'), ''])])}
      <h3 class="cust-h">ACG (${inv.acgs.length})</h3><p class="muted">${esc(inv.acgs.map((a) => a.name).join(', ') || '-')}</p>`,
  };

  const arch = () => `<div class="cust-arch-bar">
      <button class="btn btn-soft btn-sm" type="button" data-a="zoom">크게 보기</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="dl">SVG 받기</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="save">다이어그램 메뉴에 저장</button>
      <button class="btn btn-blue btn-sm" type="button" data-a="ai">Claude 요약·점검 ${cur.summary ? '다시 받기' : '받기'}</button>
    </div>
    <div class="cust-svg" id="custSvg">${cur.svg}</div>
    <section class="cust-ai"><h3 class="cust-h">Claude 요약·점검 ${cur.summary_at ? `<small class="muted">${fmtDateTime(cur.summary_at)}</small>` : ''}</h3>
      ${cur.summary ? `<pre class="cust-ai-text">${esc(cur.summary)}</pre>` : '<p class="empty-inline">버튼을 누르면 이 구성 정보(서버명·IP 포함)를 Claude에게 보내 요약과 점검 의견을 받아요. 누르기 전에는 아무것도 전송되지 않아요.</p>'}
    </section>`;

  const draw = () => {
    drawTabs();
    if (!cur) { body.innerHTML = list.length ? '<p class="empty-inline">고객사를 선택해 주세요.</p>' : '<p class="empty-inline">등록된 고객사가 없어요. <a href="#menu11">클라우드 메뉴</a>에서 고객사 인증키를 먼저 등록해 주세요.</p>'; at.textContent = ''; return; }
    if (!cur.inventory) { body.innerHTML = '<p class="empty-inline">아직 수집한 구성이 없어요. 위의 <b>지금 수집</b>을 눌러 주세요.</p>'; at.textContent = ''; return; }
    at.textContent = `${fmtDateTime(cur.inventory.collected_at)} 수집`;
    body.innerHTML = tab === 'arch' ? arch() : view[tab](cur.inventory);
  };

  const pick = async (id) => {
    cur = null; body.innerHTML = '<p class="empty-inline">불러오는 중…</p>';
    if (!id) return draw();
    try { cur = await api('/customers/' + id); } catch (e) { body.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; return; }
    draw();
  };
  const refreshList = async () => {
    list = (await api('/customers')).customers;
    const keep = sel.value;
    sel.innerHTML = list.length ? list.map((c) => `<option value="${c.id}">${esc(c.name)}${c.warnings ? ` · 주의 ${c.warnings}` : ''}</option>`).join('') : '<option value="">고객사 없음</option>';
    if (keep && list.some((c) => c.id === keep)) sel.value = keep;
  };
  const run = async (button, fn, label) => {
    if (busy) return; busy = true; const old = button.innerHTML; button.disabled = true; button.textContent = label;
    try { await fn(); } catch (e) { toast(e.message); } finally { busy = false; button.disabled = false; button.innerHTML = old; }
  };

  sel.addEventListener('change', () => pick(sel.value));
  tabs.addEventListener('click', (e) => { const a = e.target.closest('[data-t]'); if (!a) return; e.preventDefault(); tab = a.dataset.t; draw(); });
  btn.addEventListener('click', () => {
    if (!sel.value) return toast('고객사를 먼저 선택해 주세요');
    run(btn, async () => { cur = await api(`/customers/${sel.value}/collect`, jsonBody({})); await refreshList(); draw(); toast('구성을 수집했어요'); }, '수집 중… (최대 1분)');
  });
  body.addEventListener('click', (e) => {
    const b = e.target.closest('[data-a]'); if (!b || !cur) return;
    const svgUrl = () => URL.createObjectURL(new Blob([cur.svg], { type: 'image/svg+xml' }));
    if (b.dataset.a === 'zoom') zoomView(svgUrl(), `${cur.customer.name} 아키텍처`);
    else if (b.dataset.a === 'dl') { const a = document.createElement('a'); a.href = svgUrl(); a.download = `${cur.customer.name}_아키텍처.svg`; a.click(); }
    else if (b.dataset.a === 'save') run(b, async () => { const r = await api(`/customers/${cur.customer.id}/diagram`, jsonBody({})); toast(`다이어그램 메뉴에 저장했어요: ${r.name}`); }, '저장 중…');
    else if (b.dataset.a === 'ai') run(b, async () => { const r = await api(`/customers/${cur.customer.id}/summary`, jsonBody({})); cur.summary = r.summary; cur.summary_at = r.summary_at; draw(); }, 'Claude가 읽는 중… (최대 3분)');
  });

  (async () => {
    try { await refreshList(); await pick(sel.value); } catch (e) { body.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; }
  })();
}

export { mountCustomers, renderCustomers };
