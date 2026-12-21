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

// Claude 답변을 "# 제목" 단위 카드로 나눠 보여 줍니다
function aiCards(text) {
  const parts = []; let cur = null;
  text.split('\n').forEach((ln) => {
    const h = ln.match(/^#{1,3}\s*(.+)/);
    if (h) { cur = { t: h[1], items: [] }; parts.push(cur); return; }
    if (!ln.trim()) return;
    if (!cur) { cur = { t: '', items: [] }; parts.push(cur); }
    cur.items.push(ln.replace(/^\s*[-•]\s*/, ''));
  });
  const tag = (t) => (t.startsWith('높음') ? '<em class="ai-hi">높음</em>' : t.startsWith('중간') ? '<em class="ai-mid">중간</em>' : t.startsWith('낮음') ? '<em class="ai-lo">낮음</em>' : '');
  return `<div class="ai-grid">${parts.map((p) => `<div class="ai-card"><h4>${esc(p.t)}</h4><ul>${p.items.map((i) => `<li>${tag(i)}${esc(tag(i) ? i.replace(/^(높음|중간|낮음)\s*[:：]\s*/, '') : i)}</li>`).join('')}</ul></div>`).join('')}</div>`;
}

// 고객에게 건넬 수 있는 한 파일짜리 보고서 (도식 + 점검 + 스토리지 + Claude 요약)
function buildReport(c) {
  const inv = c.inventory, name = esc(c.customer.name), total = inv.storages.reduce((a, s) => a + (s.size_gb || 0), 0);
  const li = (a) => a.map((x) => `<li>${esc(x)}</li>`).join('');
  const rows = inv.servers.map((s) => `<tr><td>${esc(s.name)}</td><td>${esc(s.status)}</td><td>${esc(s.spec || '')} ${s.cpu || ''}vCPU/${s.mem_gb || ''}GB</td><td>${esc(s.private_ip || '-')}</td><td>${gb((s.storages || []).reduce((a, n) => a + ((inv.storages.find((x) => x.no === n) || {}).size_gb || 0), 0))}</td><td>${esc(s.last_backup || '없음')}</td></tr>`).join('');
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>${name} 클라우드 구성 보고서</title>
<style>body{font-family:'Malgun Gothic',Pretendard,sans-serif;max-width:1120px;margin:30px auto;padding:0 20px;color:#1f2733;line-height:1.6}h1{font-size:26px;margin:0}h2{margin:30px 0 10px;padding-bottom:6px;border-bottom:2px solid #1f2733;font-size:18px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border:1px solid #d5dae1;padding:6px 9px;text-align:left}th{background:#f1f3f6}.kv span{display:inline-block;margin:0 18px 6px 0}.svg svg{width:100%;height:auto}.ai{white-space:pre-wrap;background:#f7f8fa;border:1px solid #d5dae1;border-radius:8px;padding:14px 18px}@media print{body{margin:0}}</style></head><body>
<h1>${name} 클라우드 구성 보고서</h1><p>NAVER Cloud Platform(공공) · ${esc(inv.collected_at.slice(0, 16).replace('T', ' '))} 수집</p>
<h2>1. 요약</h2><p class="kv"><span>서버 <b>${inv.servers.length}대</b></span><span>블록 스토리지 <b>${inv.storages.length}개 / ${gb(total)}</b></span><span>스냅샷 <b>${inv.snapshots.length}개</b></span><span>서버 이미지 <b>${inv.images.length}개</b></span><span>로드밸런서 <b>${inv.lbs.length}개</b></span><span>공인 IP <b>${inv.publicips.length}개</b></span></p>
<h2>2. 아키텍처</h2><div class="svg">${c.svg}</div>
<h2>3. 점검 결과</h2><ul>${inv.checks.length ? li(inv.checks.map((k) => `[${LEVEL[k.level][0]}] ${k.text}`)) : '<li>특이사항 없음</li>'}</ul>
<h2>4. 서버 · 스토리지 할당</h2><table><thead><tr><th>서버</th><th>상태</th><th>스펙</th><th>사설 IP</th><th>할당 용량</th><th>마지막 백업</th></tr></thead><tbody>${rows}</tbody></table><p style="font-size:12px;color:#6b7686">할당 용량 기준이며 실제 디스크 사용률은 포함되지 않습니다. 백업은 스냅샷·서버 이미지 기준입니다.</p>
<h2>5. Claude 요약·점검 의견</h2>${c.summary ? `<div class="ai">${esc(c.summary)}</div>` : '<p>(아직 생성하지 않았어요)</p>'}
</body></html>`;
}

function mountCustomers() {
  const sel = $('#custSel'), body = $('#custBody'), tabs = $('#custTabs'), at = $('#custAt'), btn = $('#custCollect');
  let list = [], cur = null, tab = 'overview', busy = false;

  const drawTabs = () => { tabs.innerHTML = TABS.map(([id, l]) => `<a class="tab" href="#" data-t="${id}" ${tab === id ? 'aria-current="true"' : ''}>${l}</a>`).join(''); };

  const view = {
    overview(inv) {
      const bk = inv.servers.filter((s) => s.snapshots || s.images).length, noBk = inv.servers.length - bk;
      const run = inv.servers.filter((s) => s.status === 'RUN').length;
      const sev = (l) => inv.checks.filter((c) => c.level === l);
      const group = (l) => sev(l).length ? `<div class="ck-group"><h4 class="ck-title ${LEVEL[l][1]}">${LEVEL[l][0]} <span>${sev(l).length}</span></h4><ul class="ck-list">${sev(l).map((c) => `<li class="${LEVEL[l][1]}">${esc(c.text)}</li>`).join('')}</ul></div>` : '';
      return `<h3 class="cust-h cust-h-first">한눈에 보기</h3>
        <div class="cust-stats">${stat('서버', `${inv.servers.length}대`, `실행 ${run} · 중지 ${inv.servers.length - run}`)}${stat('블록 스토리지', `${inv.storages.length}개`, `할당 ${gb(inv.storages.reduce((a, s) => a + (s.size_gb || 0), 0))}`)}${stat('백업 있는 서버', `${bk} / ${inv.servers.length}`, noBk ? `<span class="ck-bad-t">백업 없음 ${noBk}대</span>` : '모두 있음')}${stat('스냅샷 · 이미지', `${inv.snapshots.length} · ${inv.images.length}`, '스냅샷 · 서버 이미지')}${stat('로드밸런서', `${inv.lbs.length}개`)}${stat('공인 IP', `${inv.publicips.length}개`)}${stat('VPC · 서브넷', `${inv.vpcs.length} · ${inv.subnets.length}`)}${stat('NAT · NAS · DB', `${inv.nats.length} · ${inv.nas.length} · ${inv.dbs.length}`)}</div>
        <h3 class="cust-h">점검 결과</h3>
        ${inv.checks.length ? group('error') + group('warn') + group('info') : '<p class="empty-inline">특별히 눈에 띄는 문제가 없어요.</p>'}
        <p class="ncp-note">백업은 공공 플랫폼에 일반 백업 API가 없어 <b>블록 스토리지 스냅샷 + 서버 이미지</b>로 판단해요. 데이터베이스 자체 백업은 포함되지 않아요.</p>`;
    },
    storages(inv) {
      const total = inv.storages.reduce((a, s) => a + (s.size_gb || 0), 0) || 1;
      const att = inv.storages.filter((s) => s.server), loose = inv.storages.length - att.length;
      const prot = inv.storages.filter((s) => s.snapshots).length;
      const byDisk = {}; inv.storages.forEach((s) => { const k = s.disk || s.type || '기타'; byDisk[k] = (byDisk[k] || 0) + (s.size_gb || 0); });
      const per = inv.servers.map((sv) => { const mine = inv.storages.filter((s) => s.server === sv.no); return { sv, n: mine.length, size: mine.reduce((a, s) => a + (s.size_gb || 0), 0), snap: mine.filter((s) => s.snapshots).length }; }).sort((x, y) => y.size - x.size);
      const max = per.length ? per[0].size || 1 : 1;
      return `<h3 class="cust-h cust-h-first">할당 현황</h3>
        <div class="cust-stats">${stat('총 할당 용량', gb(total), `${inv.storages.length}개 디스크`)}${Object.entries(byDisk).map(([k, v]) => stat(esc(k), gb(v), `${Math.round(v / total * 100)}%`)).join('')}${stat('서버 연결', `${att.length}개`, loose ? `<span class="ck-warn-t">미연결 ${loose}개</span>` : '모두 연결')}${stat('스냅샷 보호', `${prot} / ${inv.storages.length}`, '스냅샷 있는 디스크')}</div>
        <p class="ncp-note">NCP API는 <b>할당 용량</b>만 알려 줘요. 디스크 안의 실제 사용량(사용률 %)은 서버에 에이전트를 깔거나 Cloud Insight 지표로 봐야 해서 여기서는 표시하지 않아요.</p>
        <h3 class="cust-h">서버별 할당 용량</h3>
        ${table(['서버', '할당 용량', '전체 대비', '디스크', '스냅샷 보호'], per.filter((x) => x.n).map((x) => [`<b>${esc(x.sv.name)}</b>`, gb(x.size), `<span class="bar"><i style="width:${Math.max(3, Math.round(x.size / max * 100))}%"></i></span> <small>${Math.round(x.size / total * 100)}%</small>`, `${x.n}개`, x.snap ? `${x.snap}/${x.n}` : '<span class="ck-bad-t">없음</span>']))}
        <h3 class="cust-h">디스크 목록</h3>
        ${table(['스토리지', '서버', '크기', '타입', '상태', '스냅샷', '생성일'], inv.storages.map((s) => [`<b>${esc(s.name)}</b>`, esc(s.server_name || '-'), gb(s.size_gb || 0), esc(s.disk || s.type || ''), esc(s.status || ''), `${s.snapshots || 0}개`, day(s.created)]))}`;
    },
    servers: (inv) => table(['서버', '상태', '스펙', '사설 IP', '공인 IP', 'ACG', '스토리지', '마지막 백업'], inv.servers.map((s) => [`<b>${esc(s.name)}</b>`, esc(s.status), `${esc(s.spec || '')} ${s.cpu || '?'}vCPU/${s.mem_gb || '?'}GB`, esc(s.private_ip || '-'), esc(s.public_ip || '-'), esc((s.acg || []).join(', ') || '-'), `${(s.storages || []).length}개`, s.last_backup ? day(s.last_backup) : '<span class="ck-bad-t">없음</span>'])),
    backup: (inv) => `<h3 class="cust-h">스냅샷 (${inv.snapshots.length})</h3>${table(['스냅샷', '원본 스토리지', '크기', '상태', '생성일'], inv.snapshots.map((s) => [`<b>${esc(s.name)}</b>`, esc((inv.storages.find((x) => x.no === s.storage) || {}).name || s.storage || '-'), gb(s.size_gb || 0), esc(s.status || ''), day(s.created)]))}
      <h3 class="cust-h">서버 이미지 (${inv.images.length})</h3>${table(['이미지', '원본 서버', '크기', '상태', '생성일'], inv.images.map((s) => [`<b>${esc(s.name)}</b>`, esc((inv.servers.find((x) => x.no === s.server) || {}).name || s.server || '-'), gb(s.size_gb || 0), esc(s.status || ''), day(s.created)]))}`,
    network: (inv) => `<h3 class="cust-h">VPC · 서브넷</h3>${table(['서브넷', 'VPC', 'CIDR', '구분', 'Zone'], inv.subnets.map((s) => [`<b>${esc(s.name)}</b>`, esc((inv.vpcs.find((v) => v.no === s.vpc) || {}).name || ''), esc(s.cidr || ''), esc(s.type || ''), esc(s.zone || '')]))}
      <h3 class="cust-h">로드밸런서 · NAT · 공인 IP</h3>${table(['종류', '이름', '주소', '비고'], [...inv.lbs.map((l) => ['로드밸런서', `<b>${esc(l.name)}</b>`, esc((l.ips || []).join(', ')), esc(`${l.type} · ${l.network}`)]), ...inv.nats.map((n) => ['NAT', `<b>${esc(n.name)}</b>`, esc(n.ip || ''), '']), ...inv.publicips.map((p) => ['공인 IP', esc(p.ip || ''), esc(p.target_name || '-'), ''])])}
      <h3 class="cust-h">ACG (${inv.acgs.length})</h3><p class="muted">${esc(inv.acgs.map((a) => a.name).join(', ') || '-')}</p>`,
  };

  const arch = () => `${'tgroups' in cur.inventory ? '' : '<p class="ncp-note" style="margin:0 0 10px">로드밸런서 → 서버 연결 정보가 아직 없어요. <b>지금 수집</b>을 한 번 더 눌러 주세요.</p>'}<div class="cust-arch-bar">
      <button class="btn btn-soft btn-sm" type="button" data-a="zoom">크게 보기</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="dl">SVG 받기</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="save">다이어그램 메뉴에 저장</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="report">보고서 받기 (HTML)</button>
      <button class="btn btn-blue btn-sm" type="button" data-a="ai">Claude 요약·점검 ${cur.summary ? '다시 받기' : '받기'}</button>
    </div>
    <div class="cust-svg" id="custSvg">${cur.svg}</div>
    <section class="cust-ai"><h3 class="cust-h">Claude 요약·점검 ${cur.summary_at ? `<small class="muted">${fmtDateTime(cur.summary_at)}</small>` : ''}</h3>
      ${cur.summary ? aiCards(cur.summary) : '<p class="empty-inline">버튼을 누르면 이 구성 정보(서버명·IP 포함)를 Claude에게 보내 요약과 점검 의견을 받아요. 누르기 전에는 아무것도 전송되지 않아요.</p>'}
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
    else if (b.dataset.a === 'report') { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([buildReport(cur)], { type: 'text/html' })); a.download = `${cur.customer.name}_클라우드_구성_보고서_${cur.inventory.collected_at.slice(0, 10)}.html`; a.click(); }
    else if (b.dataset.a === 'dl') { const a = document.createElement('a'); a.href = svgUrl(); a.download = `${cur.customer.name}_아키텍처.svg`; a.click(); }
    else if (b.dataset.a === 'save') run(b, async () => { const r = await api(`/customers/${cur.customer.id}/diagram`, jsonBody({})); toast(`다이어그램 메뉴에 저장했어요: ${r.name}`); }, '저장 중…');
    else if (b.dataset.a === 'ai') run(b, async () => { const r = await api(`/customers/${cur.customer.id}/summary`, jsonBody({})); cur.summary = r.summary; cur.summary_at = r.summary_at; draw(); }, 'Claude가 읽는 중… (최대 3분)');
  });

  (async () => {
    try { await refreshList(); await pick(sel.value); } catch (e) { body.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; }
  })();
}

export { mountCustomers, renderCustomers };
