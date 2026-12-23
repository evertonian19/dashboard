// Menu 12: 고객사 — 고객사를 고르면 NCP 구성(서버·스토리지·백업·네트워크)과 전체 아키텍처 한 장을 보여 줍니다.
import { api, jsonBody } from '../core/api.js';
import { $, esc, toast } from '../core/dom.js';
import { fmtDateTime } from '../core/format.js';
import { icon } from '../core/icons.js';
import { zoomView } from '../core/zoomview.js';

const TABS = [['overview', '개요'], ['servers', '서버'], ['storages', '스토리지'], ['backup', '백업'], ['network', '네트워크'], ['lb', '로드밸런서'], ['security', '보안'], ['arch', '아키텍처']];
const LEVEL = { error: ['위험', 'ck-bad'], warn: ['주의', 'ck-warn'], info: ['참고', 'ck-info'] };
const TIER = { dmz: 'DMZ', web: 'WEB', app: 'APP·WAS', db: 'DB', mgt: '관리·운영', etc: '기타' };
const TIER_ORDER = ['dmz', 'web', 'app', 'db', 'mgt', 'etc'];

function renderCustomers(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">${esc(menu.label)}</h1>
        <p class="page-desc">고객사 카드를 누르면 서버·스토리지·백업·네트워크·로드밸런서·보안 구성과 전체 아키텍처를 볼 수 있어요.</p>
      </div>
    </header>
    <section class="card cust-card">
      <div class="cust-list" id="custList" role="list" aria-label="고객사 목록"></div>
    </section>
    <section class="card cust-card">
      <div class="cust-head">
        <div class="cust-title"><span class="cu-av" id="custAv" aria-hidden="true"></span><div class="cust-name"><h2 id="custName">고객사</h2><span class="muted" id="custAt"></span></div></div>
        <span class="cust-sev" id="custSev"></span>
        <button class="btn btn-blue" type="button" id="custCollect">${icon('restore')} 지금 수집</button>
      </div>
      <nav class="tabs cat-tabs" id="custTabs" aria-label="구성 보기"></nav>
      <div id="custBody" class="cust-body"><p class="empty-inline">불러오는 중…</p></div>
    </section>`;
}

const table = (head, rows, cls = '') => rows.length ? `<div class="cust-table-wrap"><table class="cust-table ${cls}"><thead><tr>${head.map((h) => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : '<p class="empty-inline">해당하는 항목이 없어요.</p>';
const day = (s) => (s || '').slice(0, 10) || '-';
const stat = (k, v, sub = '', tone = '') => `<div class="cust-stat ${tone}"><span>${k}</span><b>${v}</b>${sub ? `<small>${sub}</small>` : ''}</div>`;
const gb = (n) => (n >= 1024 ? `${(n / 1024).toFixed(1)}TB` : `${Math.round(n)}GB`);
const fmtOs = (img, os) => {
  const t = (img || '').split('.').slice(3, -1).join(' ').toUpperCase(); if (!t) return os || '';
  const v = (x) => `${x.slice(0, -2).replace(/^0/, '')}.${x.slice(-2).replace(/^0/, '') || '0'}`;
  let m;
  if ((m = t.match(/^(CNTOS|CENTOS) (\d{4})/))) return `CentOS ${v(m[2])}`;
  if ((m = t.match(/^ROCKY (\d{4})/))) return `Rocky Linux ${v(m[1])}`;
  if ((m = t.match(/^UBNTU (\d{4})/))) return `Ubuntu ${m[1].slice(0, 2)}.${m[1].slice(2)}`;
  if ((m = t.match(/^WND SVR(\d{4})/))) return `Windows Server ${m[1]}`;
  if ((m = t.match(/^WND (?:\S+ )?MSSQL (\d{4})/)) || (m = t.match(/MSSQL (\d{4})/))) return `Windows + MSSQL ${m[1]}`;
  return t.toLowerCase();
};
const chip = (t, tone = '') => `<span class="chip ${tone}">${esc(t)}</span>`;
const days = (iso) => (iso ? Math.floor((Date.now() - new Date(iso.slice(0, 10)).getTime()) / 86400000) : null);
const ageChip = (iso) => { const d = days(iso); if (d === null) return chip('없음', 'bad'); return chip(d <= 7 ? `${d}일 전` : d < 365 ? `${d}일 전` : `${(d / 365).toFixed(1)}년 전`, d <= 7 ? 'ok' : d <= 90 ? 'warn' : 'bad'); };
const statusChip = (st) => chip(st === 'RUN' ? '실행 중' : st === 'NSTOP' ? '중지' : st, st === 'RUN' ? 'ok' : 'mute');
const sect = (title, body, note = '') => `<section class="cust-sec"><h3 class="cust-h">${title}${note ? ` <small>${note}</small>` : ''}</h3>${body}</section>`;
const ruleTxt = (r, acgName) => `${esc(r.proto)} ${esc(r.ports || '전체')} ${r.dir === 'in' ? '←' : '→'} ${esc(r.cidr || acgName(r.src_acg) || '-')}`;

// 서버 한 대의 모든 정보를 구성 데이터에서 모아 옵니다
function serverFacts(inv, s) {
  const sub = inv.subnets.find((x) => x.no === s.subnet) || {}, vpc = inv.vpcs.find((x) => x.no === s.vpc) || {};
  const sts = inv.storages.filter((x) => x.server === s.no);
  const snaps = inv.snapshots.filter((x) => sts.some((st) => st.no === x.storage));
  const imgs = inv.images.filter((x) => x.server === s.no);
  const lbs = inv.lbs.map((lb) => ({ lb, groups: (lb.groups || []).filter((g) => (g.targets || []).includes(s.no)) })).filter((x) => x.groups.length);
  const acgs = (s.acg || []).map((n) => inv.acgs.find((a) => a.name === n)).filter(Boolean);
  return { sub, vpc, sts, snaps, imgs, lbs, acgs, nacl: (inv.nacls || []).find((n) => n.no === sub.nacl) };
}

function serverDetail(inv, s) {
  const f = serverFacts(inv, s), acgName = (no) => (inv.acgs.find((a) => a.no === no) || {}).name;
  const kv = (rows) => `<dl class="kv">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v ?? '-'}</dd>`).join('')}</dl>`;
  const pub = inv.publicips.find((p) => p.target === s.no);
  return `<div class="sd-grid">
    <div class="sd-card"><h4>기본</h4>${kv([['상태', statusChip(s.status)], ['계층', esc(TIER[s.tier] || '-')], ['OS', esc(fmtOs(s.image, s.os) || '-')], ['이미지 코드', `<small>${esc(s.image || '-')}</small>`], ['사양', `${esc(s.spec || '')} · ${s.cpu}vCPU / ${s.mem_gb}GB`], ['Zone', esc(s.zone || '-')], ['생성일', day(s.created)], ['마지막 부팅', esc(s.uptime || '-')], ['로그인 키', esc(s.key || '-')], ['삭제 방지', s.protect ? chip('켜짐', 'ok') : chip('꺼짐', 'warn')]])}</div>
    <div class="sd-card"><h4>네트워크</h4>${kv([['VPC', esc(f.vpc.name || '-')], ['서브넷', `${esc(f.sub.name || '-')} <small>${esc(f.sub.cidr || '')} · ${esc(f.sub.type || '')}</small>`], ['사설 IP', esc(s.private_ip || '-')], ['공인 IP', pub ? `<b class="pubip">${esc(pub.ip)}</b>` : '없음'], ['ACG', (s.acg || []).map((n) => chip(n)).join(' ') || '-'], ['NACL', esc(f.nacl ? f.nacl.name : '-')]])}</div>
    <div class="sd-card"><h4>스토리지 (${f.sts.length}개 · ${gb(f.sts.reduce((a, x) => a + (x.size_gb || 0), 0))})</h4>${f.sts.length ? `<ul class="sd-list">${f.sts.map((x) => `<li><b>${esc(x.name)}</b> ${gb(x.size_gb || 0)} <small>${esc(x.disk || x.type || '')} · ${esc(x.device || '')} · 스냅샷 ${x.snapshots || 0}</small></li>`).join('')}</ul>` : '<p class="muted">없음</p>'}</div>
    <div class="sd-card"><h4>백업 ${ageChip(s.last_backup)}</h4>${(f.snaps.length || f.imgs.length) ? `<ul class="sd-list">${[...f.snaps.map((x) => ['스냅샷', x]), ...f.imgs.map((x) => ['서버 이미지', x])].sort((a, b) => (b[1].created || '').localeCompare(a[1].created || '')).slice(0, 8).map(([k, x]) => `<li>${chip(k)} <b>${esc(x.name)}</b> <small>${day(x.created)} · ${gb(x.size_gb || 0)}</small></li>`).join('')}</ul>` : '<p class="ck-bad-t">스냅샷·서버 이미지가 없어요</p>'}</div>
    <div class="sd-card"><h4>로드밸런서 연결</h4>${f.lbs.length ? `<ul class="sd-list">${f.lbs.map((x) => `<li><b>${esc(x.lb.name)}</b> <small>${esc(x.lb.network)} · ${esc(x.lb.ips.join(', '))}</small><br>${x.groups.map((g) => chip(`${g.protocol} :${g.port}`)).join(' ')}</li>`).join('')}</ul>` : '<p class="muted">직접 연결된 로드밸런서 없음</p>'}</div>
    <div class="sd-card sd-wide"><h4>ACG 인바운드 규칙</h4>${f.acgs.length ? f.acgs.map((a) => `<p class="sd-acg"><b>${esc(a.name)}</b> ${(a.exposed || []).length ? chip('인터넷 전체 개방', 'bad') : ''}</p><p class="sd-rules">${(a.rules || []).filter((r) => r.dir === 'in').map((r) => `<span class="rule ${r.cidr === '0.0.0.0/0' ? 'rule-open' : ''}" title="${esc(r.desc)}">${ruleTxt(r, acgName)}</span>`).join('') || '<small class="muted">규칙 없음</small>'}</p>`).join('') : '<p class="muted">-</p>'}</div>
  </div>`;
}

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
  const rows = inv.servers.map((s) => `<tr><td>${esc(s.name)}</td><td>${esc(TIER[s.tier] || '-')}</td><td>${esc(s.status)}</td><td>${esc(s.spec || '')} ${s.cpu || ''}vCPU/${s.mem_gb || ''}GB</td><td>${esc(s.private_ip || '-')}</td><td>${esc(s.public_ip || '-')}</td><td>${gb((s.storages || []).reduce((a, n) => a + ((inv.storages.find((x) => x.no === n) || {}).size_gb || 0), 0))}</td><td>${esc(s.last_backup || '없음')}</td></tr>`).join('');
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>${name} 클라우드 구성 보고서</title>
<style>body{font-family:'Malgun Gothic',Pretendard,sans-serif;max-width:1120px;margin:30px auto;padding:0 20px;color:#1f2733;line-height:1.6}h1{font-size:26px;margin:0}h2{margin:30px 0 10px;padding-bottom:6px;border-bottom:2px solid #1f2733;font-size:18px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border:1px solid #d5dae1;padding:6px 9px;text-align:left}th{background:#f1f3f6}.kv span{display:inline-block;margin:0 18px 6px 0}.svg svg{width:100%;height:auto}.ai{white-space:pre-wrap;background:#f7f8fa;border:1px solid #d5dae1;border-radius:8px;padding:14px 18px}@media print{body{margin:0}}</style></head><body>
<h1>${name} 클라우드 구성 보고서</h1><p>NAVER Cloud Platform(공공) · ${esc(inv.collected_at.slice(0, 16).replace('T', ' '))} 수집</p>
<h2>1. 요약</h2><p class="kv"><span>서버 <b>${inv.servers.length}대</b></span><span>블록 스토리지 <b>${inv.storages.length}개 / ${gb(total)}</b></span><span>스냅샷 <b>${inv.snapshots.length}개</b></span><span>서버 이미지 <b>${inv.images.length}개</b></span><span>로드밸런서 <b>${inv.lbs.length}개</b></span><span>공인 IP <b>${inv.publicips.length}개</b></span></p>
<h2>2. 아키텍처</h2><div class="svg">${c.svg}</div>
<h2>3. 점검 결과</h2><ul>${inv.checks.length ? li(inv.checks.map((k) => `[${LEVEL[k.level][0]}] ${k.text}`)) : '<li>특이사항 없음</li>'}</ul>
<h2>4. 서버 · 스토리지 할당</h2><table><thead><tr><th>서버</th><th>계층</th><th>상태</th><th>스펙</th><th>사설 IP</th><th>공인 IP</th><th>할당 용량</th><th>마지막 백업</th></tr></thead><tbody>${rows}</tbody></table><p style="font-size:12px;color:#6b7686">할당 용량 기준이며 실제 디스크 사용률은 포함되지 않습니다. 백업은 스냅샷·서버 이미지 기준입니다.</p>
<h2>5. 로드밸런서</h2><table><thead><tr><th>이름</th><th>구분</th><th>주소</th><th>리스너 → 대상 그룹 → 서버</th></tr></thead><tbody>${inv.lbs.map((lb) => `<tr><td>${esc(lb.name)}</td><td>${lb.network === 'PUBLIC' ? '공인' : '사설'} · ${esc(lb.type)}</td><td>${esc((lb.ips || []).join(', '))}</td><td>${(lb.listeners || []).map((l) => `${esc(l.proto)} ${l.port} → ${esc(l.tgs.join(', ') || '-')} → ${esc((lb.groups || []).filter((g) => l.tgs.includes(g.name)).flatMap((g) => g.targets.map((n) => (inv.servers.find((x) => x.no === n) || {}).name || n)).join(', ') || '-')}`).join('<br>')}</td></tr>`).join('')}</tbody></table>
<h2>6. 보안 (ACG)</h2>${inv.acgs.filter((a) => (a.exposed || []).length).length ? `<ul>${inv.acgs.filter((a) => (a.exposed || []).length).map((a) => `<li><b>${esc(a.name)}</b>: 인터넷 전체(0.0.0.0/0) 개방 — ${a.exposed.map((e) => esc(e.proto + ' ' + e.ports)).join(', ')} (적용 서버: ${esc(inv.servers.filter((x) => (x.acg || []).includes(a.name)).map((x) => x.name).join(', ') || '없음')})</li>`).join('')}</ul>` : '<p>SSH·RDP·DB 포트나 넓은 범위가 인터넷 전체에 열린 ACG는 없습니다.</p>'}<p style="font-size:12px;color:#6b7686">ACG ${inv.acgs.length}개 · NACL ${(inv.nacls || []).length}개 · 라우팅 테이블 ${(inv.rtables || []).length}개를 수집했습니다.</p>
<h2>7. Claude 요약·점검 의견</h2>${c.summary ? `<div class="ai">${esc(c.summary)}</div>` : '<p>(아직 생성하지 않았어요)</p>'}
</body></html>`;
}

function mountCustomers() {
  const listEl = $('#custList'), nameEl = $('#custName'), body = $('#custBody'), tabs = $('#custTabs'), at = $('#custAt'), btn = $('#custCollect'), sev = $('#custSev');
  let list = [], cur = null, curId = '', tab = 'overview', busy = false, open = new Set();
  const flt = { q: '', tier: '', status: '', backup: '' };

  const drawTabs = () => {
    const inv = cur && cur.inventory;
    const n = inv ? { servers: inv.servers.length, storages: inv.storages.length, backup: inv.snapshots.length + inv.images.length, lb: inv.lbs.length, security: inv.acgs.length } : {};
    tabs.innerHTML = TABS.map(([id, l]) => `<a class="tab" href="#" data-t="${id}" ${tab === id ? 'aria-current="true"' : ''}>${l}${n[id] != null ? ` <small>${n[id]}</small>` : ''}</a>`).join('');
  };
  const sevCount = (inv, l) => inv.checks.filter((c) => c.level === l).length;

  // ---------- 개요
  const overview = (inv) => {
    const run = inv.servers.filter((s) => s.status === 'RUN').length;
    const bk = inv.servers.filter((s) => s.snapshots || s.images).length, noBk = inv.servers.length - bk;
    const stale = inv.servers.filter((s) => s.last_backup && days(s.last_backup) > 7).length;
    const group = (l) => { const c = inv.checks.filter((x) => x.level === l); return c.length ? `<div class="ck-group"><h4 class="ck-title ${LEVEL[l][1]}">${LEVEL[l][0]} <span>${c.length}</span></h4><ul class="ck-list">${c.map((x) => `<li class="${LEVEL[l][1]}"><span class="ck-tag">${LEVEL[l][0]}</span>${esc(x.text)}</li>`).join('')}</ul></div>` : ''; };
    const tiers = TIER_ORDER.map((k) => [k, inv.servers.filter((s) => s.tier === k)]).filter(([, v]) => v.length);
    const pubLbs = inv.lbs.filter((l) => l.network === 'PUBLIC');
    const exposure = [...pubLbs.map((l) => [chip('공인 LB', 'warn'), `<b>${esc(l.name)}</b>`, esc((l.ips || []).join(', ')), (l.listeners || []).map((x) => chip(`${x.proto} ${x.port}`)).join(' ') || '-']),
      ...inv.publicips.map((p) => [chip('공인 IP', 'bad'), `<b>${esc(p.target_name || '-')}</b>`, esc(p.ip), (inv.servers.find((s) => s.no === p.target) || {}).tier ? chip(TIER[inv.servers.find((s) => s.no === p.target).tier]) : ''])];
    return `${sect('한눈에 보기', `<div class="cust-stats">${stat('서버', `${inv.servers.length}대`, `실행 ${run} · 중지 ${inv.servers.length - run}`)}${stat('스토리지 할당', gb(inv.storages.reduce((a, x) => a + (x.size_gb || 0), 0)), `${inv.storages.length}개 디스크`)}${stat('백업 있는 서버', `${bk} / ${inv.servers.length}`, noBk ? `백업 없음 ${noBk}대` : stale ? `7일 초과 ${stale}대` : '최근 백업 있음', noBk ? 'tone-bad' : stale ? 'tone-warn' : 'tone-ok')}${stat('스냅샷 · 이미지', `${inv.snapshots.length} · ${inv.images.length}`)}${stat('로드밸런서', `${inv.lbs.length}개`, `공인 ${pubLbs.length}`)}${stat('공인 IP', `${inv.publicips.length}개`)}${stat('VPC · 서브넷', `${inv.vpcs.length} · ${inv.subnets.length}`)}${stat('ACG', `${inv.acgs.length}개`, `${inv.acgs.filter((a) => (a.exposed || []).length).length ? `전체 개방 ${inv.acgs.filter((a) => (a.exposed || []).length).length}` : '전체 개방 없음'}`)}</div>`)}
      ${sect('먼저 볼 것', inv.checks.length ? group('error') + group('warn') + group('info') : '<p class="empty-inline">특별히 눈에 띄는 문제가 없어요.</p>')}
      ${sect('계층별 서버', `<div class="tier-grid">${tiers.map(([k, v]) => `<div class="tier-card t-${k}"><h4>${TIER[k]} <span>${v.length}대</span></h4><ul>${v.map((x) => `<li class="${x.status === 'RUN' ? '' : 'is-off'}"><a href="#" data-goto="${x.no}">${esc(x.name)}</a>${x.status === 'RUN' ? '' : ' <small>중지</small>'}</li>`).join('')}</ul></div>`).join('')}</div>`, '서브넷·서버 이름으로 나눈 값이에요 · 이름을 누르면 서버 상세로 이동')}
      ${sect('외부 노출 현황', table(['구분', '대상', '주소', '포트 / 계층'], exposure), '인터넷에서 닿을 수 있는 입구')}
      ${sect('환경', table(['VPC', 'CIDR', '서버', '서브넷', 'Zone'], inv.vpcs.map((v) => [`<b>${esc(v.name)}</b>`, esc(v.cidr || ''), `${inv.servers.filter((s) => s.vpc === v.no).length}대`, `${inv.subnets.filter((x) => x.vpc === v.no).length}개`, esc([...new Set(inv.subnets.filter((x) => x.vpc === v.no).map((x) => x.zone))].join(', '))])))}
      <p class="ncp-note">백업은 공공 플랫폼에 일반 백업 API가 없어 <b>블록 스토리지 스냅샷 + 서버 이미지</b>로 판단해요. 디스크 실제 사용률, 데이터베이스 자체 백업, 모니터링 지표는 수집하지 않아요.</p>`;
  };

  // ---------- 서버
  const serversView = (inv) => {
    const tiersPresent = TIER_ORDER.filter((k) => inv.servers.some((s) => s.tier === k));
    return `<div class="cust-filters">
        <input class="field" id="fQ" type="search" placeholder="서버 이름·IP·ACG 검색" value="${esc(flt.q)}" aria-label="서버 검색">
        <select class="field" id="fTier" aria-label="계층"><option value="">계층 전체</option>${tiersPresent.map((k) => `<option value="${k}" ${flt.tier === k ? 'selected' : ''}>${TIER[k]}</option>`).join('')}</select>
        <select class="field" id="fStatus" aria-label="상태"><option value="">상태 전체</option><option value="RUN" ${flt.status === 'RUN' ? 'selected' : ''}>실행 중</option><option value="STOP" ${flt.status === 'STOP' ? 'selected' : ''}>중지</option></select>
        <select class="field" id="fBackup" aria-label="백업"><option value="">백업 전체</option><option value="none" ${flt.backup === 'none' ? 'selected' : ''}>백업 없음</option><option value="old" ${flt.backup === 'old' ? 'selected' : ''}>7일 초과</option></select>
        <span class="muted" id="fCount"></span></div>
      <div class="cust-table-wrap"><table class="cust-table srv-table"><thead><tr><th></th><th>서버</th><th>계층</th><th>상태</th><th>사양</th><th>사설 IP</th><th>공인 IP</th><th>디스크</th><th>마지막 백업</th><th>OS</th></tr></thead><tbody id="srvBody"></tbody></table></div>`;
  };
  const srvRows = (inv) => {
    const q = flt.q.trim().toLowerCase();
    const rows = inv.servers.filter((s) => (!q || [s.name, s.private_ip, s.public_ip, ...(s.acg || [])].join(' ').toLowerCase().includes(q))
      && (!flt.tier || s.tier === flt.tier) && (!flt.status || (flt.status === 'RUN' ? s.status === 'RUN' : s.status !== 'RUN'))
      && (!flt.backup || (flt.backup === 'none' ? !s.snapshots && !s.images : s.last_backup && days(s.last_backup) > 7)))
      .sort((a, b) => TIER_ORDER.indexOf(a.tier) - TIER_ORDER.indexOf(b.tier) || a.name.localeCompare(b.name));
    $('#fCount').textContent = `${rows.length} / ${inv.servers.length}대`;
    const perTier = {}; rows.forEach((s) => { perTier[s.tier] = (perTier[s.tier] || 0) + 1; });
    let lastTier = null;
    $('#srvBody').innerHTML = rows.map((s) => {
      const o = open.has(s.no), size = inv.storages.filter((x) => x.server === s.no).reduce((a, x) => a + (x.size_gb || 0), 0);
      const head = s.tier !== lastTier ? `<tr class="tier-row t-${s.tier}"><td colspan="10"><b>${TIER[s.tier] || '기타'}</b> <span>${perTier[s.tier]}대</span></td></tr>` : '';
      lastTier = s.tier;
      return `${head}<tr class="srv-row r-${s.tier} ${o ? 'is-open' : ''}" data-srv="${s.no}"><td class="srv-caret">${o ? '▾' : '▸'}</td><td><b>${esc(s.name)}</b></td><td>${chip(TIER[s.tier] || '-', `t-${s.tier}`)}</td><td>${statusChip(s.status)}</td><td>${esc(s.spec || '')} <small>${s.cpu}vCPU/${s.mem_gb}GB</small></td><td>${esc(s.private_ip || '-')}</td><td>${s.public_ip ? `<b class="pubip">${esc(s.public_ip)}</b>` : '-'}</td><td>${gb(size)}</td><td>${ageChip(s.last_backup)}</td><td><small>${esc(fmtOs(s.image, s.os))}</small></td></tr>${o ? `<tr class="srv-detail"><td colspan="10">${serverDetail(inv, s)}</td></tr>` : ''}`;
    }).join('') || '<tr><td colspan="10" class="empty-inline">조건에 맞는 서버가 없어요.</td></tr>';
  };

  // ---------- 스토리지 / 백업
  const storagesView = (inv) => {
    const total = inv.storages.reduce((a, x) => a + (x.size_gb || 0), 0) || 1;
    const att = inv.storages.filter((x) => x.server), loose = inv.storages.length - att.length, prot = inv.storages.filter((x) => x.snapshots).length;
    const byDisk = {}; inv.storages.forEach((x) => { const k = x.disk || x.type || '기타'; byDisk[k] = (byDisk[k] || 0) + (x.size_gb || 0); });
    const per = inv.servers.map((sv) => { const mine = inv.storages.filter((x) => x.server === sv.no); return { sv, n: mine.length, size: mine.reduce((a, x) => a + (x.size_gb || 0), 0), snap: mine.filter((x) => x.snapshots).length }; }).filter((x) => x.n).sort((x, y) => y.size - x.size);
    const max = per.length ? per[0].size || 1 : 1;
    return `${sect('할당 현황', `<div class="cust-stats">${stat('총 할당 용량', gb(total), `${inv.storages.length}개 디스크`)}${Object.entries(byDisk).map(([k, v]) => stat(esc(k), gb(v), `${Math.round(v / total * 100)}%`)).join('')}${stat('서버 연결', `${att.length}개`, loose ? `미연결 ${loose}개` : '모두 연결', loose ? 'tone-warn' : '')}${stat('스냅샷 보호', `${prot} / ${inv.storages.length}`, '스냅샷 있는 디스크')}</div><p class="ncp-note">NCP API는 <b>할당 용량</b>만 알려 줘요. 디스크 안의 실제 사용률(%)은 서버 에이전트나 Cloud Insight 지표로 확인해야 해요.</p>`)}
      ${sect('서버별 할당 용량', table(['서버', '할당 용량', '전체 대비', '디스크', '스냅샷 보호'], per.map((x) => [`<b>${esc(x.sv.name)}</b>`, gb(x.size), `<span class="bar"><i style="width:${Math.max(3, Math.round(x.size / max * 100))}%"></i></span> <small>${Math.round(x.size / total * 100)}%</small>`, `${x.n}개`, x.snap ? `${x.snap}/${x.n}` : chip('없음', 'bad')])))}
      ${sect('디스크 목록', table(['스토리지', '서버', '크기', '타입', '장치', '암호화', '상태', '스냅샷', '생성일'], inv.storages.map((x) => [`<b>${esc(x.name)}</b>`, esc(x.server_name || '-'), gb(x.size_gb || 0), esc(x.disk || x.type || ''), esc(x.device || ''), x.encrypted ? chip('암호화', 'ok') : '-', esc(x.status || ''), `${x.snapshots || 0}개`, day(x.created)])))}`;
  };
  const backupView = (inv) => {
    const rows = [...inv.servers].sort((a, b) => (a.last_backup || '').localeCompare(b.last_backup || '')).map((s) => [`<b>${esc(s.name)}</b>`, chip(TIER[s.tier] || '-', `t-${s.tier}`), ageChip(s.last_backup), s.last_backup ? day(s.last_backup) : '-', `${s.snapshots}개`, `${s.images}개`, statusChip(s.status)]);
    return `${sect('서버별 백업 현황', table(['서버', '계층', '경과', '마지막 백업', '스냅샷', '서버 이미지', '상태'], rows), '오래된 순 · 7일 이내 초록 / 90일 이내 주황 / 그 이상 빨강')}
      ${sect(`스냅샷 (${inv.snapshots.length})`, table(['스냅샷', '원본 스토리지', '서버', '크기', '상태', '생성일'], inv.snapshots.map((x) => { const st = inv.storages.find((y) => y.no === x.storage) || {}; return [`<b>${esc(x.name)}</b>`, esc(st.name || x.storage || '-'), esc(st.server_name || '-'), gb(x.size_gb || 0), esc(x.status || ''), day(x.created)]; })))}
      ${sect(`서버 이미지 (${inv.images.length})`, table(['이미지', '원본 서버', '크기', '상태', '생성일'], [...inv.images].sort((a, b) => (b.created || '').localeCompare(a.created || '')).map((x) => [`<b>${esc(x.name)}</b>`, esc((inv.servers.find((y) => y.no === x.server) || {}).name || x.server || '-'), gb(x.size_gb || 0), esc(x.status || ''), day(x.created)])))}`;
  };

  // ---------- 네트워크 / 로드밸런서 / 보안
  const networkView = (inv) => {
    const vpcName = (no) => (inv.vpcs.find((v) => v.no === no) || {}).name || '';
    const nacl = (no) => (inv.nacls || []).find((n) => n.no === no);
    return `${sect('VPC · 서브넷', table(['서브넷', 'VPC', 'CIDR', '구분', 'Zone', 'NACL', '서버'], inv.subnets.map((x) => [`<b>${esc(x.name)}</b>`, esc(vpcName(x.vpc)), esc(x.cidr || ''), chip(x.type === 'PUBLIC' ? 'Public' : 'Private', x.type === 'PUBLIC' ? 'warn' : ''), esc(x.zone || ''), esc((nacl(x.nacl) || {}).name || '-'), `${inv.servers.filter((s) => s.subnet === x.no).length}대`])))}
      ${sect('공인 IP · NAT', table(['종류', '이름 / 대상', '주소', '내부 주소'], [...inv.publicips.map((p) => ['공인 IP', `<b>${esc(p.target_name || '-')}</b>`, `<b class="pubip">${esc(p.ip)}</b>`, esc(p.private_ip || '')]), ...inv.nats.map((n) => ['NAT Gateway', `<b>${esc(n.name)}</b>`, `<b class="pubip">${esc(n.ip || '')}</b>`, esc(n.private_ip || '')])]))}
      ${sect('라우팅 테이블', (inv.rtables || []).length ? (inv.rtables || []).map((t) => `<details class="cust-det"><summary><b>${esc(t.name)}</b> <small>${esc(vpcName(t.vpc))} · ${esc(t.type)} · 경로 ${t.routes.length}개</small></summary>${table(['목적지', '다음 홉', '이름'], t.routes.map((r) => [esc(r.dest), chip(r.type, r.type === 'LOCAL' ? 'mute' : r.type === 'SSLVPN' || r.type === 'IPSECVPN' ? 'warn' : ''), esc(r.target)]))}</details>`).join('') : '<p class="empty-inline">정보가 없어요.</p>', 'NAT·VPN 같은 외부 연결 경로를 확인할 수 있어요')}
      ${sect('NACL (서브넷 방화벽)', (inv.nacls || []).length ? (inv.nacls || []).map((n) => `<details class="cust-det"><summary><b>${esc(n.name)}</b> <small>${esc(vpcName(n.vpc))} · 규칙 ${n.rules.length}개 · 서브넷 ${inv.subnets.filter((x) => x.nacl === n.no).length}개</small></summary>${table(['우선순위', '방향', '동작', '프로토콜', '포트', '대상', '설명'], n.rules.map((r) => [r.prio, r.dir === 'in' ? '인바운드' : '아웃바운드', chip(r.action === 'ALLOW' ? '허용' : '거부', r.action === 'ALLOW' ? 'ok' : 'bad'), esc(r.proto), esc(r.ports || '전체'), esc(r.cidr), esc(r.desc)]))}</details>`).join('') : '<p class="empty-inline">정보가 없어요.</p>')}`;
  };
  const lbView = (inv) => inv.lbs.length ? inv.lbs.map((lb) => `<div class="lb-card"><div class="lb-head"><b>${esc(lb.name)}</b> ${chip(lb.network === 'PUBLIC' ? '공인' : '사설', lb.network === 'PUBLIC' ? 'warn' : '')} ${chip(lb.type.replace(/_/g, ' '))} <small>${esc((lb.ips || []).join(', '))} ${esc(lb.domain || '')}</small></div>
      ${table(['리스너', '인증서', '→ 대상 그룹', '→ 서버 (포트)'], (lb.listeners || []).map((l) => { const gs = (lb.groups || []).filter((g) => l.tgs.includes(g.name)); return [`<b>${esc(l.proto)} ${l.port}</b>`, l.proto === 'HTTPS' || l.proto === 'TLS' ? (l.cert ? chip('적용', 'ok') : chip('없음', 'bad')) : '-', esc(l.tgs.join(', ') || '-'), gs.flatMap((g) => g.targets.map((n) => `${esc((inv.servers.find((s) => s.no === n) || {}).name || n)} <small>:${g.port}</small>`)).join('<br>') || '-']; }))}</div>`).join('') : '<p class="empty-inline">로드밸런서가 없어요.</p>';
  const securityView = (inv) => {
    const acgName = (no) => (inv.acgs.find((a) => a.no === no) || {}).name;
    const users = (a) => inv.servers.filter((s) => (s.acg || []).includes(a.name));
    const bad = inv.acgs.filter((a) => (a.exposed || []).length && users(a).length);
    return `${sect('인터넷 전체(0.0.0.0/0) 개방', bad.length ? `<ul class="ck-list">${bad.map((a) => `<li class="ck-bad"><b>${esc(a.name)}</b> — ${a.exposed.map((e) => `${esc(e.proto)} ${esc(e.ports)} ${e.hits.length ? `(${esc(e.hits.slice(0, 4).join(', '))})` : ''}`).join(' · ')}<br><small>적용 서버: ${esc(users(a).map((s) => s.name).join(', '))}</small></li>`).join('')}</ul>` : '<p class="empty-inline">SSH·RDP·DB 포트나 넓은 범위가 인터넷 전체에 열린 ACG는 없어요.</p>', 'SSH·RDP·DB 포트 또는 1000개 이상 포트 범위')}
      ${sect(`ACG (${inv.acgs.length})`, inv.acgs.map((a) => `<details class="cust-det"><summary><b>${esc(a.name)}</b> <small>서버 ${users(a).length}대 · 인바운드 ${a.rules.filter((r) => r.dir === 'in').length} / 아웃바운드 ${a.rules.filter((r) => r.dir !== 'in').length}</small> ${(a.exposed || []).length ? chip('전체 개방', 'bad') : ''}</summary>
        <p class="muted">적용 서버: ${esc(users(a).map((s) => s.name).join(', ') || '없음')}</p>${table(['방향', '프로토콜', '포트', '대상(소스)', '설명'], a.rules.map((r) => [r.dir === 'in' ? '인바운드' : '아웃바운드', esc(r.proto), esc(r.ports || '전체'), r.cidr === '0.0.0.0/0' ? chip('0.0.0.0/0', 'bad') : esc(r.cidr || acgName(r.src_acg) || '-'), esc(r.desc)]))}</details>`).join('') || '<p class="empty-inline">ACG 정보가 없어요.</p>')}`;
  };

  const arch = () => `${'tgroups' in cur.inventory ? '' : '<p class="ncp-note" style="margin:0 0 10px">로드밸런서 → 서버 연결 정보가 아직 없어요. <b>지금 수집</b>을 한 번 더 눌러 주세요.</p>'}<div class="cust-arch-bar">
      <button class="btn btn-soft btn-sm" type="button" data-a="zoom">크게 보기</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="dl">SVG 받기</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="drawio">draw.io 파일 받기</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="save">draw.io로 저장 (다이어그램 메뉴)</button>
      <button class="btn btn-soft btn-sm" type="button" data-a="report">보고서 받기 (HTML)</button>
      <button class="btn btn-blue btn-sm" type="button" data-a="ai">Claude 요약·점검 ${cur.summary ? '다시 받기' : '받기'}</button>
    </div>
    <div class="cust-svg" id="custSvg">${cur.svg}</div>
    <section class="cust-ai"><h3 class="cust-h">Claude 요약·점검 ${cur.summary_at ? `<small class="muted">${fmtDateTime(cur.summary_at)}</small>` : ''}</h3>
      ${cur.summary ? aiCards(cur.summary) : '<p class="empty-inline">버튼을 누르면 이 구성 정보(서버명·IP 포함)를 Claude에게 보내 요약과 점검 의견을 받아요. 누르기 전에는 아무것도 전송되지 않아요.</p>'}
    </section>`;

  const VIEWS = { overview, servers: serversView, storages: storagesView, backup: backupView, network: networkView, lb: lbView, security: securityView };

  const rel = (iso) => {
    if (!iso) return '';
    const m = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
    return m < 1 ? '방금 수집' : m < 60 ? `${m}분 전 수집` : m < 1440 ? `${Math.floor(m / 60)}시간 전 수집` : `${Math.floor(m / 1440)}일 전 수집`;
  };
  const ini = (n) => [...String(n || '').replace(/^[^\p{L}\p{N}]+/u, '')][0] || '?';
  const renderList = () => {
    const add = '<a class="cust-item cust-add" role="listitem" href="#menu11"><span class="cust-plus">+</span><span>고객사 추가</span></a>';
    listEl.innerHTML = list.length ? list.map((c) => {
      const tone = !c.collected_at ? 'none' : c.errors ? 'bad' : c.warns ? 'warn' : 'ok';
      const badges = !c.collected_at ? '<span class="sevb none">미수집</span>' : `${c.errors ? `<span class="sevb bad">위험 ${c.errors}</span>` : ''}${c.warns ? `<span class="sevb warn">주의 ${c.warns}</span>` : ''}${!c.errors && !c.warns ? '<span class="sevb ok">이상 없음</span>' : ''}`;
      const meta = c.counts ? `서버 ${c.counts.servers} · 스토리지 ${c.counts.storages} · LB ${c.counts.lbs}` : '아직 수집하지 않았어요';
      return `<button type="button" role="listitem" class="cust-item tone-${tone} ${c.id === curId ? 'is-active' : ''}" data-id="${c.id}" ${c.id === curId ? 'aria-current="true"' : ''}>
        <span class="ci-top"><span class="cu-av">${esc(ini(c.name))}</span><span class="ci-id"><span class="ci-name">${esc(c.name)}</span><span class="ci-meta">${meta}</span></span></span>
        <span class="ci-foot"><span class="ci-sev">${badges}</span><span class="ci-at">${rel(c.collected_at)}</span></span></button>`;
    }).join('') + add : '<p class="empty-inline">등록된 고객사가 없어요. <a href="#menu11">클라우드 메뉴</a>에서 고객사 인증키를 먼저 등록해 주세요.</p>';
  };

  const draw = () => {
    drawTabs();
    nameEl.textContent = cur ? cur.customer.name : '고객사';
    $('#custAv').textContent = cur ? ini(cur.customer.name) : '';
    btn.disabled = !curId;
    if (!cur) { body.innerHTML = list.length ? '<p class="empty-inline">고객사를 선택해 주세요.</p>' : '<p class="empty-inline">등록된 고객사가 없어요. <a href="#menu11">클라우드 메뉴</a>에서 고객사 인증키를 먼저 등록해 주세요.</p>'; at.textContent = ''; sev.innerHTML = ''; return; }
    if (!cur.inventory) { body.innerHTML = '<p class="empty-inline">아직 수집한 구성이 없어요. 위의 <b>지금 수집</b>을 눌러 주세요.</p>'; at.textContent = ''; sev.innerHTML = ''; return; }
    const inv = cur.inventory;
    at.textContent = `${fmtDateTime(inv.collected_at)} 수집`;
    sev.innerHTML = ['error', 'warn', 'info'].map((l) => `<span class="sev ${LEVEL[l][1]}">${LEVEL[l][0]} ${sevCount(inv, l)}</span>`).join('');
    body.innerHTML = tab === 'arch' ? arch() : VIEWS[tab](inv);
    if (tab === 'servers') srvRows(inv);
  };

  const pick = async (id) => {
    curId = id; renderList();
    cur = null; open = new Set(); body.innerHTML = '<p class="empty-inline">불러오는 중…</p>';
    if (!id) return draw();
    try { cur = await api('/customers/' + id); } catch (e) { body.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; return; }
    draw();
  };
  const refreshList = async () => {
    list = (await api('/customers')).customers;
    if (!list.some((c) => c.id === curId)) curId = list.length ? list[0].id : '';
    renderList();
  };
  const run = async (button, fn, label) => {
    if (busy) return; busy = true; const old = button.innerHTML; button.disabled = true; button.textContent = label;
    try { await fn(); } catch (e) { toast(e.message); } finally { busy = false; button.disabled = false; button.innerHTML = old; }
  };

  listEl.addEventListener('click', (e) => { const b = e.target.closest('[data-id]'); if (b && b.dataset.id !== curId) pick(b.dataset.id); });
  tabs.addEventListener('click', (e) => { const a = e.target.closest('[data-t]'); if (!a) return; e.preventDefault(); tab = a.dataset.t; draw(); });
  btn.addEventListener('click', () => {
    if (!curId) return toast('고객사를 먼저 선택해 주세요');
    run(btn, async () => { cur = await api(`/customers/${curId}/collect`, jsonBody({})); await refreshList(); draw(); toast('구성을 수집했어요'); }, '수집 중… (최대 1분)');
  });
  body.addEventListener('input', (e) => {
    const m = { fQ: 'q', fTier: 'tier', fStatus: 'status', fBackup: 'backup' }[e.target.id];
    if (m && cur) { flt[m] = e.target.value; srvRows(cur.inventory); }
  });
  body.addEventListener('click', (e) => {
    const go = e.target.closest('[data-goto]');
    if (go && cur) { e.preventDefault(); open.add(go.dataset.goto); flt.q = ''; flt.tier = flt.status = flt.backup = ''; tab = 'servers'; draw(); document.querySelector(`[data-srv="${go.dataset.goto}"]`)?.scrollIntoView({ block: 'center' }); return; }
    const row = e.target.closest('[data-srv]');
    if (row && cur) { const id = row.dataset.srv; open.has(id) ? open.delete(id) : open.add(id); srvRows(cur.inventory); return; }
    const b = e.target.closest('[data-a]'); if (!b || !cur) return;
    const svgUrl = () => URL.createObjectURL(new Blob([cur.svg], { type: 'image/svg+xml' }));
    if (b.dataset.a === 'zoom') zoomView(svgUrl(), `${cur.customer.name} 아키텍처`);
    else if (b.dataset.a === 'report') { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([buildReport(cur)], { type: 'text/html' })); a.download = `${cur.customer.name}_클라우드_구성_보고서_${cur.inventory.collected_at.slice(0, 10)}.html`; a.click(); }
    else if (b.dataset.a === 'dl') { const a = document.createElement('a'); a.href = svgUrl(); a.download = `${cur.customer.name}_아키텍처.svg`; a.click(); }
    else if (b.dataset.a === 'drawio') { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([cur.drawio], { type: 'application/xml' })); a.download = `${cur.customer.name}_아키텍처.drawio`; a.click(); }
    else if (b.dataset.a === 'save') run(b, async () => { const r = await api(`/customers/${cur.customer.id}/diagram`, jsonBody({})); toast(`다이어그램 메뉴에 저장했어요: ${r.name}`); }, '저장 중…');
    else if (b.dataset.a === 'ai') run(b, async () => { const r = await api(`/customers/${cur.customer.id}/summary`, jsonBody({})); cur.summary = r.summary; cur.summary_at = r.summary_at; draw(); }, 'Claude가 읽는 중… (최대 3분)');
  });

  (async () => {
    try { await refreshList(); await pick(curId); } catch (e) { body.innerHTML = `<p class="empty-inline">${esc(e.message)}</p>`; }
  })();
}

export { mountCustomers, renderCustomers };
