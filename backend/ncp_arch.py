"""One-page architecture drawing (SVG) from a collected NCP inventory. Pure function, no network.

Left to right = the request path:  Internet -> load balancers -> WEB -> APP -> DB.
Below it, strips for servers outside that path (DMZ, management) and external links (NAT, VPN).
Coloured elbow lines = load balancer target groups (API facts); dashed grey arrows between
tier boxes = flow inferred from subnet names.  Each server is one small node: name, spec/IP, disk + backup age.
Every name is XML-escaped.
"""
import re
from datetime import datetime
from xml.sax.saxutils import escape

W = 1120
PAD = 24
IX0 = PAD + 18
IX1 = W - PAD - 18
NODE_H = 66
NODE_GAP = 9
MAX_NODES = 8          # 한 계층에 그리는 서버 수 (나머지는 "+N대")
LB_W = 200
BOX_GAP = 34
FONT = "Pretendard, 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
INK, MUTED, LINE = "#1f2733", "#667085", "#cfd5dc"
OK, WARN, BAD, BLUE = "#2f8f5b", "#d98a12", "#c62f34", "#2c6fb0"
LB_COLORS = ["#2c6fb0", "#c2571a", "#7a4fb5", "#17897f", "#b03a6b", "#6a7a1b"]

# key: (title, description, background, accent)
TIERS = {"dmz": ("DMZ", "인터넷 직접 노출", "#fff6f3", "#c2571a"),
         "web": ("WEB · Gateway", "요청을 가장 먼저 받는 앞단", "#f1f7fd", "#2c6fb0"),
         "app": ("APP · WAS", "업무 로직 처리", "#f2f9f4", "#2f8f5b"),
         "db": ("DB", "데이터 저장", "#f7f3fc", "#7a4fb5"),
         "mgt": ("관리 · 운영", "접속·모니터링·배치", "#f4f5f7", "#5b6472"),
         "etc": ("기타", "", "#f4f5f7", "#5b6472")}
WORDS = [("dmz", {"dmz"}), ("db", {"db", "rds", "mysql", "mariadb", "pg", "oracle", "mssql", "mongo", "redis", "cache"}),
         ("mgt", {"mgt", "mgmt", "bastion", "ops", "apm", "monitor", "mon", "admin"}),
         ("web", {"web", "front", "proxy", "filter", "nginx", "waf"}), ("app", {"ap", "app", "was", "api", "biz", "tomcat"})]
VPN_TYPES = ("SSLVPN", "IPSECVPN", "VPNGW", "VPN")


def t(s, n=24):
    s = str(s if s is not None else "")
    return escape(s if len(s) <= n else s[: n - 1] + "…")


def tw(s, size):
    return sum(size if ord(c) > 0x2E80 else size * 0.58 for c in str(s))


def text(x, y, s, size=12, color=INK, weight="400", anchor="start", n=200):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{t(s, n)}</text>'


def rect(x, y, w, h, fill="#fff", stroke=LINE, r=8, sw=1, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>'


def tier_of(server, subnet):
    for source in ((subnet or {}).get("name"), server["name"]):
        toks = set(re.split(r"[^a-z0-9]+", (source or "").lower()))
        for key, words in WORDS:
            if toks & words:
                return key
    return "dmz" if (subnet or {}).get("type") == "PUBLIC" else "etc"


def age(date):
    """('2.1년 전', colour) for a backup date; None date -> no backup."""
    if not date:
        return "백업 없음", BAD
    try:
        d = (datetime.now() - datetime.strptime(date[:10], "%Y-%m-%d")).days
    except ValueError:
        return "백업 날짜 불명", WARN
    label = f"{d}일 전" if d < 365 else f"{d / 365:.1f}년 전"
    return f"백업 {label}", OK if d <= 7 else (WARN if d <= 90 else BAD)


def node(x, y, w, s, size_gb, wide=False):
    run = s["status"] in ("RUN", "")
    h = NODE_H + (16 if wide and s["public_ip"] else 0)
    label, color = age(s["last_backup"] if (s["snapshots"] or s["images"]) else None)
    spec = f"{int(s['cpu'] or 0)}vCPU·{int(s['mem_gb'] or 0)}GB"
    parts = [rect(x, y, w, h, "#fff", LINE, 7), f'<rect x="{x}" y="{y}" width="5" height="{h}" rx="2.5" fill="{OK if run else "#9aa3af"}"/>',
             text(x + 14, y + 20, s["name"], 13.5, INK, "700", n=24), text(x + 14, y + 37, f"{spec} · {s['private_ip'] or '-'}", 11.5, "#475467", n=40)]
    ly = y + 55
    if wide and s["public_ip"]:
        parts.append(text(x + 14, y + 54, f"공인 IP {s['public_ip']}", 11.5, BLUE, "700"))
        ly += 16
    parts += [text(x + 14, ly, f"{int(size_gb)}GB", 11.5, MUTED), text(x + 14 + tw(f"{int(size_gb)}GB", 11.5) + 10, ly, label, 11.5, color, "700")]
    if s["public_ip"] and not wide:
        parts.append(f'<circle cx="{x + w - 12}" cy="{y + 14}" r="5" fill="{BLUE}"/>')
    if not run:
        parts.append(text(x + w - 10, y + 20, "중지", 11, "#98a2b3", anchor="end"))
    return "".join(parts), h


def ports_txt(ports):
    ps = sorted(ports)
    return ":" + (",".join(str(p) for p in ps) if len(ps) <= 2 else f"{ps[0]} 외 {len(ps) - 1}")


def draw(inv, name):
    subnets = {s["no"]: s for s in inv["subnets"]}
    servers = {s["no"]: s for s in inv["servers"]}
    disk = {}
    for st in inv["storages"]:
        if st["server"]:
            disk[st["server"]] = disk.get(st["server"], 0) + (st["size_gb"] or 0)
    lb_color = {lb["no"]: LB_COLORS[i % len(LB_COLORS)] for i, lb in enumerate(inv["lbs"])}
    has_groups = "tgroups" in inv

    out_bg, out_lines, out_nodes = [], [], []
    y = 96
    vpcs = inv["vpcs"] or [{"no": None, "name": "VPC 정보 없음", "cidr": ""}]
    for vpc in vpcs:
        mine = [s for s in inv["servers"] if s["vpc"] == vpc["no"] or vpc["no"] is None]
        lbs = [lb for lb in inv["lbs"] if lb["vpc"] == vpc["no"]]
        nats = [n for n in inv["nats"] if n["vpc"] == vpc["no"]]
        tiers = {}
        for s in mine:
            tiers.setdefault(tier_of(s, subnets.get(s["subnet"])), []).append(s)
        for k in tiers:
            tiers[k].sort(key=lambda s: s["name"])
        chain = [k for k in ("web", "app", "db") if tiers.get(k)]
        side = [k for k in ("dmz", "mgt", "etc") if tiers.get(k)]
        top = y
        # which tier each load balancer reaches (server -> ports)
        reach = {}            # lb no -> {tier: set(ports)}
        for lb in lbs:
            m = {}
            for g in lb.get("groups", []):
                for sn in g["targets"]:
                    s = servers.get(sn)
                    if s:
                        m.setdefault(tier_of(s, subnets.get(s["subnet"])), set()).add(g["port"])
            reach[lb["no"]] = m
        flows = [(lb, tr) for lb in lbs for tr in reach[lb["no"]] if tr in chain]
        has_lb = bool(lbs)
        lane_n = sum(1 for _lb, tr in flows if tr != (chain[0] if chain else None))
        lane_h = 18 + 10 * lane_n if lane_n else 0
        main_top = top + 56 + lane_h
        # ---- geometry of columns
        lb_x = IX0 + 96
        tx0 = (lb_x + LB_W + 44) if has_lb else IX0
        nbox = max(1, len(chain))
        box_w = min(280, int((IX1 - tx0 - BOX_GAP * (nbox - 1)) / nbox))
        node_w = box_w - 20
        # content heights
        chips_n = {k: len({lb["no"] for lb, tr in flows if tr == k}) for k in chain}
        box_content = {k: 40 + 16 * chips_n[k] + min(len(tiers[k]), MAX_NODES) * (NODE_H + NODE_GAP) + (24 if len(tiers[k]) > MAX_NODES else 0) + 4 for k in chain}
        lb_h = len(lbs) * (NODE_H + 8) + 8
        main_h = max([lb_h if has_lb else 0] + list(box_content.values()) + [60])
        # ---- tier boxes
        box_x = {}
        for i, k in enumerate(chain):
            bx = tx0 + i * (box_w + BOX_GAP)
            box_x[k] = bx
            title, desc, bg, acc = TIERS[k]
            out_bg.append(rect(bx, main_top, box_w, main_h, bg, acc, 10, 1.4, 'stroke-opacity=".55"') +
                          text(bx + 12, main_top + 24, title, 15, acc, "800") + text(bx + 12 + tw(title, 15) + 8, main_top + 24, f"{len(tiers[k])}대", 12, MUTED))
            cy = main_top + 36
            for lb in lbs:
                if k in reach[lb["no"]]:
                    out_bg.append(f'<circle cx="{bx + 17}" cy="{cy + 5}" r="4.5" fill="{lb_color[lb["no"]]}"/>' +
                                  text(bx + 27, cy + 9, f"{lb['name']} {ports_txt(reach[lb['no']][k])}", 11, "#475467", n=int(box_w / 6.4)))
                    cy += 16
            for s in tiers[k][:MAX_NODES]:
                out_nodes.append(node(bx + 10, cy + 4, node_w, s, disk.get(s["no"], 0))[0])
                cy += NODE_H + NODE_GAP
            if len(tiers[k]) > MAX_NODES:
                out_nodes.append(text(bx + 14, cy + 18, f"+ {len(tiers[k]) - MAX_NODES}대 더 있어요 (서버 탭에서 확인)", 12, MUTED, n=int(box_w / 6.3)))
        for a, b in zip(chain, chain[1:]):
            x1, x2, ym = box_x[a] + box_w, box_x[b], main_top + main_h / 2
            out_lines.append(f'<path d="M{x1 + 2} {ym} H{x2 - 4}" stroke="#7b8594" stroke-width="2.2" stroke-dasharray="5 4" fill="none" marker-end="url(#gar)"/>')
        # ---- internet -> LB column
        lb_pos = {}
        if has_lb:
            for i, lb in enumerate(lbs):
                ly = main_top + 6 + i * (NODE_H + 8)
                lb_pos[lb["no"]] = ly
                col = lb_color[lb["no"]]
                kind = "공인" if lb["network"] == "PUBLIC" else "사설"
                lp = sorted({li["port"] for li in lb.get("listeners", [])})
                ports = " · ".join(str(p) for p in lp[:4]) + (f" 외 {len(lp) - 4}" if len(lp) > 4 else "")
                out_nodes.append(rect(lb_x, ly, LB_W, NODE_H, "#fff", col, 7, 1.8) + f'<rect x="{lb_x}" y="{ly}" width="6" height="{NODE_H}" rx="3" fill="{col}"/>' +
                                 text(lb_x + 16, ly + 20, lb["name"], 13.5, INK, "700", n=24) +
                                 text(lb_x + 16, ly + 37, f"{kind} LB · {lb['type'].replace('_', ' ').title()}", 11.5, MUTED, n=34) +
                                 text(lb_x + 16, ly + 55, (ports or (", ".join(lb["ips"]))), 11.5, col, "700", n=34))
            pub = [lb for lb in lbs if lb["network"] == "PUBLIC"]
            if pub:
                iy = main_top + main_h / 2
                out_nodes.append(f'<ellipse cx="{IX0 + 38}" cy="{iy}" rx="40" ry="32" fill="#eaf2fb" stroke="{BLUE}" stroke-width="1.6"/>' +
                                 text(IX0 + 38, iy - 2, "인터넷", 14, BLUE, "800", "middle") + text(IX0 + 38, iy + 15, "외부 사용자", 10.5, BLUE, "400", "middle"))
                for lb in pub:
                    ty = lb_pos[lb["no"]] + NODE_H / 2
                    out_lines.append(f'<path d="M{IX0 + 78} {iy} C{IX0 + 92} {iy} {IX0 + 82} {ty} {lb_x - 2} {ty}" stroke="{BLUE}" stroke-width="2" fill="none" opacity=".75" marker-end="url(#bar)"/>')
            first = chain[0] if chain else None
            adj = [(lb, tr) for lb, tr in flows if tr == first]
            far = [(lb, tr) for lb, tr in flows if tr != first]
            for k, (lb, tr) in enumerate(adj):
                col = lb_color[lb["no"]]
                sy = lb_pos[lb["no"]] + NODE_H / 2
                ay = main_top + 44 + k * 9
                x1, x2 = lb_x + LB_W, box_x[tr]
                out_lines.append(f'<path d="M{x1} {sy} C{x1 + 26} {sy} {x2 - 26} {ay} {x2 - 2} {ay}" stroke="{col}" stroke-width="2.2" fill="none" opacity=".85" marker-end="url(#a{LB_COLORS.index(col)})"/>')
            order = sorted(range(len(far)), key=lambda i: lb_pos[far[i][0]["no"]])
            arrive = {}
            for rank, i in enumerate(order):
                lb, tr = far[i]
                col = lb_color[lb["no"]]
                lane_y = main_top - 12 - (len(far) - 1 - rank) * 10
                slot_x = lb_x + LB_W + 10 + rank * 9
                k = arrive.get(tr, 0)
                arrive[tr] = k + 1
                ax = box_x[tr] + box_w - 24 - k * 12
                sy = lb_pos[lb["no"]] + NODE_H / 2
                out_lines.append(f'<path d="M{lb_x + LB_W} {sy} H{slot_x} V{lane_y} H{ax} V{main_top - 3}" stroke="{col}" stroke-width="2.2" fill="none" opacity=".85" marker-end="url(#a{LB_COLORS.index(col)})"/>')
        elif not chain:
            out_bg.append(text(IX0, main_top + 24, "이 VPC에는 서버가 없어요", 13, MUTED))
        cur = main_top + main_h + 20
        # ---- side strips: DMZ / management / other, then external links
        strips = [(k, tiers[k]) for k in side]
        ext = [(n["name"], f"NAT Gateway · {n['ip'] or ''}") for n in nats]
        seen = set()
        for rt in inv.get("rtables", []):
            if rt["vpc"] != vpc["no"]:
                continue
            for r in rt["routes"]:
                if r["type"] in VPN_TYPES and (r["target"], r["dest"]) not in seen:
                    seen.add((r["target"], r["dest"]))
                    ext.append((r["target"] or r["type"], f"{r['type']} · {r['dest']}"))
        lane_x = IX0 + 150
        wide_w = 236
        per_row = max(1, int((IX1 - lane_x + 10) // (wide_w + 10)))
        for k, all_items in strips:
            items = all_items[:MAX_NODES]
            title, desc, bg, acc = TIERS[k]
            rows = (len(items) + per_row - 1) // per_row
            row_h = NODE_H + 16 + NODE_GAP if any(v["public_ip"] for v in items) else NODE_H + NODE_GAP
            h = 14 + rows * row_h + 5
            out_bg.append(rect(IX0, cur, IX1 - IX0, h, bg, acc, 10, 1.3, 'stroke-opacity=".5"') + text(IX0 + 14, cur + 26, title, 15, acc, "800") +
                          text(IX0 + 14, cur + 45, desc, 11, MUTED, n=14) + text(IX0 + 14, cur + 62, f"{len(all_items)}대" + (f" (일부만 표시)" if len(all_items) > MAX_NODES else ""), 12, MUTED, n=16))
            for i, s in enumerate(items):
                out_nodes.append(node(lane_x + (i % per_row) * (wide_w + 10), cur + 10 + (i // per_row) * row_h, wide_w, s, disk.get(s["no"], 0), True)[0])
            cur += h + 12
        if ext:
            rows = (len(ext) + per_row - 1) // per_row
            h = 14 + rows * (46 + 8) + 5
            out_bg.append(rect(IX0, cur, IX1 - IX0, h, "#fbfaf2", "#8a6d1c", 10, 1.3, 'stroke-opacity=".5"') + text(IX0 + 14, cur + 26, "외부 연결", 15, "#8a6d1c", "800") +
                          text(IX0 + 14, cur + 45, "NAT · VPN", 11, MUTED))
            for i, (n, d) in enumerate(ext):
                ex, ey = lane_x + (i % per_row) * (wide_w + 10), cur + 10 + (i // per_row) * 54
                out_nodes.append(rect(ex, ey, wide_w, 46, "#fff", LINE, 7) + text(ex + 12, ey + 19, n, 13, INK, "700", n=24) + text(ex + 12, ey + 36, d, 11.5, MUTED, n=36))
            cur += h + 12
        bottom = cur + 2
        n_srv = len(mine)
        head = (f'<text x="{PAD + 16}" y="{top + 28}" font-size="18" font-weight="800" fill="{INK}">{t(vpc["name"], 40)}</text>' +
                text(PAD + 16 + tw(vpc["name"] or "", 18) + 12, top + 28, " · ".join(x for x in ("VPC", vpc["cidr"], f"서버 {n_srv}대", f"로드밸런서 {len(lbs)}개") if x), 13, MUTED))
        out_bg.insert(0, rect(PAD, top, W - 2 * PAD, bottom - top, "#f7f9fb", "#aab4c0", 12, 1.4) + head)
        y = bottom + 20

    # ---- footer: one line of counts + legend
    tot = sum(s["size_gb"] or 0 for s in inv["storages"])
    footer = text(PAD, y + 6, f"서버 {len(inv['servers'])}대 · 블록 스토리지 {len(inv['storages'])}개 {tot / 1024:.1f}TB · 스냅샷 {len(inv['snapshots'])}개 · 서버 이미지 {len(inv['images'])}개 · 로드밸런서 {len(inv['lbs'])}개 · 공인 IP {len(inv['publicips'])}개", 12.5, INK, "700")
    y += 28
    lx, items = PAD + 2, [(OK, "백업 7일 이내"), (WARN, "백업 90일 이내"), (BAD, "백업 90일 초과·없음")]
    legend = ""
    for col, lab in items:
        legend += f'<rect x="{lx}" y="{y - 7}" width="14" height="14" rx="3" fill="{col}"/>' + text(lx + 20, y + 5, lab, 11.5, MUTED)
        lx += 20 + int(tw(lab, 11.5)) + 22
    legend += f'<circle cx="{lx + 5}" cy="{y}" r="5" fill="{BLUE}"/>' + text(lx + 16, y + 5, "공인 IP 보유", 11.5, MUTED)
    lx += 16 + int(tw("공인 IP 보유", 11.5)) + 24
    legend += f'<path d="M{lx} {y} h26" stroke="{LB_COLORS[1]}" stroke-width="2"/>' + text(lx + 32, y + 5, "로드밸런서 → 서버 계층 (API 확인)", 11.5, MUTED)
    lx += 32 + int(tw("로드밸런서 → 서버 계층 (API 확인)", 11.5)) + 22
    legend += f'<path d="M{lx} {y} h26" stroke="#7b8594" stroke-width="2" stroke-dasharray="5 4"/>' + text(lx + 32, y + 5, "계층 간 흐름 (이름으로 추정)", 11.5, MUTED)
    H = y + 26

    head = (f'<rect width="{W}" height="{H}" fill="#ffffff"/>' +
            f'<text x="{PAD}" y="40" font-size="25" font-weight="800" fill="{INK}">{t(name, 40)} 클라우드 아키텍처</text>' +
            text(PAD, 64, f"NAVER Cloud Platform · 공공 · {inv['collected_at'][:16].replace('T', ' ')} 수집 · 왼쪽(인터넷)에서 오른쪽(DB)으로 요청이 흐릅니다", 12.5, MUTED))
    markers = "".join(f'<marker id="a{i}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>' for i, c in enumerate(LB_COLORS))
    defs = ('<defs><marker id="gar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="#7b8594"/></marker>'
            f'<marker id="bar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="{BLUE}"/></marker>{markers}</defs>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">'
            + defs + head + "".join(out_bg) + "".join(out_lines) + "".join(out_nodes) + footer + legend + "</svg>")
