"""Ask Claude (the local Claude Code CLI, headless, no tools) to summarise a customer's cloud configuration.

Only runs when the user presses the button. The prompt holds the collected inventory as-is
(names and IPs are not masked, by the user's choice) - never any access/secret key.
"""
import os
import shutil
import subprocess
import tempfile

CLAUDE = shutil.which("claude") or "/usr/local/bin/claude"
TIMEOUT = 180
MAX_SERVERS = 80

SYSTEM = ("너는 클라우드 인프라 운영 점검 도우미다. 주어진 구성 데이터만 근거로 한국어로 답하고, 데이터에 없는 것은 추측하지 말고 '확인 필요'라고 쓴다. "
          "마크다운 표는 쓰지 말고, 제목 줄과 '- ' 목록만 쓴다. 전체 25줄 이내로 간결하게 쓴다.")


def build_prompt(name, inv):
    sub = {s["no"]: s for s in inv["subnets"]}
    vpc = {v["no"]: v for v in inv["vpcs"]}
    lines = [f"고객사: {name}", f"수집 시각: {inv['collected_at']}", "플랫폼: NAVER Cloud Platform 공공 (일반 Backup 서비스 API 없음 → 백업은 스냅샷·서버 이미지로 판단)", ""]
    lines.append(f"VPC {len(inv['vpcs'])}개: " + ", ".join(f"{v['name']}({v['cidr']})" for v in inv["vpcs"]))
    lines.append(f"서버 {len(inv['servers'])}대, 블록 스토리지 {len(inv['storages'])}개, 스냅샷 {len(inv['snapshots'])}개, 서버 이미지 {len(inv['images'])}개, "
                 f"로드밸런서 {len(inv['lbs'])}개, 공인 IP {len(inv['publicips'])}개, NAT {len(inv['nats'])}개, NAS {len(inv['nas'])}개, DB {len(inv['dbs'])}개")
    lines.append("\n[서버] 이름 | 상태 | 스펙 | VPC/서브넷 | 사설IP | 공인IP | 스토리지 | 스냅샷 | 서버이미지 | 마지막 백업")
    for s in inv["servers"][:MAX_SERVERS]:
        sn = sub.get(s["subnet"], {})
        lines.append(f"{s['name']} | {s['status']} | {s['spec']} {s['cpu']}vCPU/{s['mem_gb']}GB | {vpc.get(s['vpc'], {}).get('name', '?')}/{sn.get('name', '?')} | "
                     f"{s['private_ip'] or '-'} | {s['public_ip'] or '-'} | {len(s['storages'])}개 | {s['snapshots']} | {s['images']} | {s['last_backup'] or '없음'}")
    if len(inv["servers"]) > MAX_SERVERS:
        lines.append(f"... 외 {len(inv['servers']) - MAX_SERVERS}대")
    lines.append("\n[로드밸런서] " + "; ".join(f"{lb['name']}({lb['type']}, {lb['network']}, {','.join(lb['ips'])})" for lb in inv["lbs"]))
    srv = {x["no"]: x["name"] for x in inv["servers"]}
    for lb in inv["lbs"]:
        for g in lb.get("groups", []):
            lines.append(f"[LB 연결] {lb['name']} → {g['name']}({g['protocol']}:{g['port']}) → " + (", ".join(srv.get(n, n) for n in g["targets"]) or "대상 없음"))
    lines.append("\n[계층별 서버] " + "; ".join(f"{k}: " + ", ".join(x["name"] for x in inv["servers"] if x.get("tier") == k) for k in ("dmz", "web", "app", "db", "mgt", "etc") if any(x.get("tier") == k for x in inv["servers"])))
    for a in inv["acgs"]:
        if a.get("exposed"):
            lines.append(f"[ACG 전체 개방] {a['name']}: " + ", ".join(f"{e['proto']} {e['ports']}" for e in a["exposed"]))
    lines.append("[자동 점검 결과]")
    lines += [f"- ({c['level']}) {c['text']}" for c in inv["checks"]] or ["- 없음"]
    lines.append("\n위 데이터로 다음을 작성해라.\n1) 구성 요약 (3~4줄)\n2) 백업·보호 현황 평가 (스냅샷·서버 이미지 기준)\n3) 점검 의견 (위험도 높은 순 3~5개, 근거 포함)\n4) 개선 제안 (실행 가능한 것 위주 3개 이내)")
    return "\n".join(lines)


def summarize(name, inv):
    prompt = build_prompt(name, inv)
    try:
        with tempfile.TemporaryDirectory() as cwd:   # 빈 폴더에서 실행: 프로젝트 파일·설정을 읽지 않게
            res = subprocess.run([CLAUDE, "-p", "--tools", "", "--no-session-persistence", "--setting-sources", "", "--model", "sonnet",
                                  "--output-format", "text", "--system-prompt", SYSTEM],
                                 input=prompt, capture_output=True, text=True, timeout=TIMEOUT, cwd=cwd)
    except FileNotFoundError:
        raise RuntimeError("이 PC에서 Claude Code(claude)를 찾을 수 없어요") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Claude 응답이 {TIMEOUT}초 안에 오지 않았어요. 잠시 뒤 다시 시도해 주세요") from None
    out = (res.stdout or "").strip()
    if res.returncode != 0 or not out:
        tail = (res.stderr or res.stdout or "").strip().splitlines()[-1:] or ["알 수 없는 오류"]
        raise RuntimeError(f"Claude 호출에 실패했어요: {tail[0][:160]}")
    return out
