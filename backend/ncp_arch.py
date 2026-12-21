"""One-page architecture drawing (SVG) from a collected NCP inventory. Pure function, no network.

Read it top to bottom like a request path: Internet -> entry (load balancers / NAT) ->
DMZ / WEB / APP / DB tiers -> management. Each tier is a band holding its servers.
Solid coloured lines = load balancer target groups (facts from the API);
dashed grey arrows = tier-to-tier flow inferred from subnet names (not an API fact).
Every name is XML-escaped.
"""
import re
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

W = 1120
PAD = 28
LABEL_W = 128
GAP = 12
CX0 = PAD + 14 + LABEL_W + 14           # cards start here
CX1 = W - PAD - 14
COLS = 4
CARD_W = (CX1 - CX0 - GAP * (COLS - 1)) // COLS
CARD_H = 88
BAND_GAP = 38
FONT = "Pretendard, 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
INK, MUTED, LINE = "#1f2733", "#6b7686", "#cfd5dc"
OK, WARN, BAD, BLUE = "#2f8f5b", "#d98a12", "#c62f34", "#2c6fb0"
LB_COLORS = ["#2c6fb0", "#c2571a", "#7a4fb5", "#17897f", "#b03a6b", "#6a7a1b"]

# (key, title, description, band background, accent)
TIERS = [("dmz", "DMZ", "인터넷 직접 노출", "#fff6f3", "#c2571a"),
         ("web", "WEB · Gateway", "요청을 받는 앞단", "#f3f8fd", "#2c6fb0"),
         ("app", "APP · WAS", "업무 로직 처리", "#f4f9f5", "#2f8f5b"),
         ("db", "DB", "데이터 저장", "#f8f4fc", "#7a4fb5"),
         ("mgt", "관리 · 운영", "접속·모니터링", "#f6f6f7", "#5b6472"),
         ("etc", "기타", "", "#f6f6f7", "#5b6472")]
WORDS = [("dmz", {"dmz"}), ("db", {"db", "rds", "mysql", "mariadb", "pg", "oracle", "mssql", "mongo", "redis", "cache"}),
         ("mgt", {"mgt", "mgmt", "bastion", "ops", "apm", "monitor", "mon", "admin"}),
         ("web", {"web", "front", "proxy", "filter", "nginx", "waf"}), ("app", {"ap", "app", "was", "api", "biz", "tomcat"})]


def t(s, n=24):
    s = str(s if s is not None else "")
    return escape(s if len(s) <= n else s[: n - 1] + "…")


def tw(s, size):
    return sum(size if ord(c) > 0x2E80 else size * 0.58 for c in str(s))


def text(x, y, s, size=12, color=INK, weight="400", anchor="start", n=200):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{t(s, n)}</text>'


def rect(x, y, w, h, fill="#fff", stroke=LINE, r=8, sw=1, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>'


def pill(x, y, label, color, w=None):
    w = w or int(tw(label, 11.5) + 18)
    return (f'<rect x="{x}" y="{y}" width="{w}" height="20" rx="10" fill="{color}" fill-opacity="0.14" stroke="{color}" stroke-opacity="0.55"/>'
            f'<text x="{x + w / 2}" y="{y + 14}" font-size="11.5" fill="{color}" font-weight="600" text-anchor="middle">{escape(label)}</text>'), w


def backup_state(s, limit):
    if not s["snapshots"] and not s["images"]:
        return BAD, "백업 없음"
    if s["last_backup"] and s["last_backup"] < limit:
        return WARN, f"백업 {s['last_backup'][2:]}"
    return OK, f"백업 {(s['last_backup'] or '')[2:]}"


def tier_of(server, subnet):
    for source in ((subnet or {}).get("name"), server["name"]):
        toks = set(re.split(r"[^a-z0-9]+", (source or "").lower()))
        for key, words in WORDS:
            if toks & words:
                return key
    return "dmz" if (subnet or {}).get("type") == "PUBLIC" else "etc"


def server_card(x, y, s, st_by_server, limit, lb_lines, h):
    run = s["status"] in ("RUN", "")
    ip = (s["private_ip"] or "-") + (f"  · 공인 {s['public_ip']}" if s["public_ip"] else "")
    sts = st_by_server.get(s["no"], [])
    size = sum(v["size_gb"] or 0 for v in sts)
    color, label = backup_state(s, limit)
    b1, w1 = pill(x + 12, y + 63, f"▤ {len(sts)}개 {int(size)}GB" if sts else "▤ 없음", "#5b6472")
    b2, _ = pill(x + 12 + w1 + 6, y + 63, label, color)
    parts = [rect(x, y, CARD_W, h, "#fff", LINE, 7),
             f'<rect x="{x}" y="{y}" width="5" height="{h}" rx="2.5" fill="{OK if run else "#9aa3af"}"/>',
             text(x + 14, y + 22, s["name"], 14.5, INK, "700", n=24),
             text(x + 14, y + 40, f"{s['spec'] or ''} · {s['cpu'] or '?'}vCPU/{int(s['mem_gb'] or 0)}GB", 12, MUTED, n=34),
             text(x + 14, y + 57, ip, 12, BLUE if s["public_ip"] else "#3a4656", n=40), b1, b2]
    if lb_lines:
        parts.append(f'<line x1="{x + 12}" x2="{x + CARD_W - 12}" y1="{y + 90}" y2="{y + 90}" stroke="{LINE}"/>')
    for i, (c, label) in enumerate(lb_lines):
        parts.append(f'<circle cx="{x + 19}" cy="{y + 103 + 18 * i}" r="4.5" fill="{c}"/>' + text(x + 29, y + 107 + 18 * i, label, 11.5, "#2b3442", n=34))
    if not run:
        parts.append(f'<text x="{x + CARD_W - 12}" y="{y + 19}" font-size="10.5" fill="#9aa3af" text-anchor="end">{escape(s["status"])}</text>')
    return "".join(parts)


def lb_card_height(n_lines):
    return 66 + 17 * n_lines


def lb_card(x, y, lb, color, lines, extra_n):
    h = lb_card_height(len(lines) + (1 if extra_n else 0))
    kind = "공인" if lb["network"] == "PUBLIC" else "사설"
    parts = [rect(x, y, CARD_W, h, "#fff", color, 7, 1.6), f'<rect x="{x}" y="{y}" width="6" height="{h}" rx="3" fill="{color}"/>',
             text(x + 16, y + 22, lb["name"], 14.5, INK, "700", n=24),
             text(x + 16, y + 40, f"{kind} LB · {lb['type'].replace('_', ' ').title()}", 12, MUTED, n=34),
             text(x + 16, y + 56, ", ".join(lb["ips"]) or lb["domain"] or "", 12, BLUE if kind == "공인" else "#3a4656", n=40)]
    for i, ln in enumerate(lines):
        parts.append(text(x + 16, y + 76 + 17 * i, ln, 11.5, "#3a4656", n=40))
    if extra_n:
        parts.append(text(x + 16, y + 76 + 17 * len(lines), f"… 외 {extra_n}개", 11.5, MUTED))
    return "".join(parts), h


def draw(inv, name):
    limit = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    subnets = {s["no"]: s for s in inv["subnets"]}
    servers = {s["no"]: s for s in inv["servers"]}
    st_by_server = {}
    for st in inv["storages"]:
        if st["server"]:
            st_by_server.setdefault(st["server"], []).append(st)
    lb_color = {lb["no"]: LB_COLORS[i % len(LB_COLORS)] for i, lb in enumerate(inv["lbs"])}
    has_groups = "tgroups" in inv
    # lb -> {server_no: [ports]} and server -> [lb colours]
    lb_map = {}
    for lb in inv["lbs"]:
        m = {}
        for g in lb.get("groups", []):
            for sn in g["targets"]:
                if sn in servers:
                    m.setdefault(sn, [])
                    if g["port"] not in m[sn]:
                        m[sn].append(g["port"])
        lb_map[lb["no"]] = m
    def ports_txt(ports):
        ps = sorted(ports)
        return ":" + (",".join(str(p) for p in ps) if len(ps) <= 2 else f"{ps[0]} 외 {len(ps) - 1}")

    srv_chips = {}
    for lb in inv["lbs"]:
        for sn, ports in lb_map[lb["no"]].items():
            srv_chips.setdefault(sn, []).append((lb_color[lb["no"]], f"{lb['name']} {ports_txt(ports)}"))

    layer_bg, layer_lines, layer_cards = [], [], []
    y = 112
    vpcs = inv["vpcs"] or [{"no": None, "name": "VPC 정보 없음", "cidr": ""}]
    for vpc in vpcs:
        mine_srv = [s for s in inv["servers"] if s["vpc"] == vpc["no"] or vpc["no"] is None]
        mine_lb = [lb for lb in inv["lbs"] if lb["vpc"] == vpc["no"]]
        mine_nat = [n for n in inv["nats"] if n["vpc"] == vpc["no"]]
        top = y
        cur = top + 56
        pos = {}                      # server no -> (x, y) of its card
        lb_pos = {}                   # lb no -> (x, y, h)
        tiers = {}
        for s in mine_srv:
            tiers.setdefault(tier_of(s, subnets.get(s["subnet"])), []).append(s)

        pub_lbs = [lb for lb in mine_lb if lb["network"] == "PUBLIC"]
        pub_srv = [s for s in mine_srv if s["public_ip"]]
        inet_y = cur
        if pub_lbs or pub_srv:
            layer_cards.append(rect(CX0 + (CX1 - CX0) / 2 - 90, inet_y, 180, 30, "#eaf2fb", BLUE, 15, 1.4) +
                               text(CX0 + (CX1 - CX0) / 2, inet_y + 20, "인터넷 · 외부 사용자", 13, BLUE, "700", "middle"))
            cur += 30 + 34
        bands = []                    # (key, y0, y1, title, desc, subnets_text)
        # ---- entry band: load balancers + NAT
        if mine_lb or mine_nat:
            y0 = cur
            rows, cy, k = [], cur + 14, 0
            items = [("lb", lb) for lb in mine_lb] + [("nat", n) for n in mine_nat]
            for r0 in range(0, len(items), COLS):
                row = items[r0:r0 + COLS]
                row_cards, row_h = [], 0
                for c, (kind, obj) in enumerate(row):
                    cx = CX0 + c * (CARD_W + GAP)
                    if kind == "lb":
                        lines = [f"→ {servers[sn]['name']}  {ports_txt(ports)}" for sn, ports in lb_map[obj["no"]].items()]
                        shown = lines[:4]
                        svg, h = lb_card(cx, cy, obj, lb_color[obj["no"]], shown if has_groups else ["대상 정보 없음 (다시 수집)"], max(0, len(lines) - 4) if has_groups else 0)
                        lb_pos[obj["no"]] = (cx, cy, h)
                    else:
                        h = 88
                        svg = (rect(cx, cy, CARD_W, h, "#f1f8f3", OK, 7, 1.4) + f'<rect x="{cx}" y="{cy}" width="6" height="{h}" rx="3" fill="{OK}"/>' +
                               text(cx + 16, cy + 22, obj["name"], 14.5, INK, "700", n=24) + text(cx + 16, cy + 40, "NAT Gateway", 12, MUTED) +
                               text(cx + 16, cy + 57, f"서버 → 인터넷 (나가는 통신)", 11.5, "#3a4656") + text(cx + 16, cy + 74, obj["ip"] or "", 12, BLUE))
                    row_cards.append(svg)
                    row_h = max(row_h, h)
                layer_cards += row_cards
                cy += row_h + GAP
            cur = cy - GAP + 14
            bands.append(("entry", y0, cur, "진입 · 외부 연결", "로드밸런서 · NAT", ""))
            entry_span = (y0, cur)
            cur += BAND_GAP
        # ---- tier bands
        order = [k for k, *_ in TIERS if tiers.get(k)]
        first_tier_top = None
        chain = [k for k in order if k in ("web", "app", "db")]
        band_span = {}
        for key in order:
            title, desc, bg, accent = next((tt, dd, b, a) for kk, tt, dd, b, a in TIERS if kk == key)
            items = sorted(tiers[key], key=lambda s: s["name"])
            y0, cy = cur, cur + 14
            ch = CARD_H if not any(srv_chips.get(v["no"]) for v in items) else 92 + 18 * max(len(srv_chips.get(v["no"], [])) for v in items) + 4
            for i, s in enumerate(items):
                cx, cyy = CX0 + (i % COLS) * (CARD_W + GAP), cy + (i // COLS) * (ch + GAP)
                pos[s["no"]] = (cx, cyy)
                layer_cards.append(server_card(cx, cyy, s, st_by_server, limit, srv_chips.get(s["no"], []), ch))
            rows = (len(items) + COLS - 1) // COLS
            cur = y0 + 14 + rows * (ch + GAP) - GAP + 14
            sub_names = []
            for s in items:
                sn = subnets.get(s["subnet"])
                if sn and sn["name"] not in [x[0] for x in sub_names]:
                    sub_names.append((sn["name"], sn["cidr"]))
            bands.append((key, y0, cur, title, desc, sub_names, bg, accent))
            band_span[key] = (y0, cur)
            cur += BAND_GAP
        if not (mine_lb or mine_nat or order):
            cur += 6
            layer_cards.append(text(CX0, cur + 14, "이 VPC에는 서버·로드밸런서가 없어요", 13, MUTED))
            cur += 30
        else:
            cur -= BAND_GAP
        bottom = cur + 16
        # ---- band backgrounds + labels
        vbg = []
        for b in bands:
            if b[0] == "entry":
                _, y0, y1, title, desc, _x = b
                bg, accent, subs = "#fbfaf2", "#8a6d1c", []
            else:
                _, y0, y1, title, desc, subs, bg, accent = b
            vbg.append(rect(PAD + 14, y0, W - 2 * PAD - 28, y1 - y0, bg, accent, 8, 1.1, 'stroke-opacity=".45"') +
                            f'<rect x="{PAD + 14}" y="{y0}" width="5" height="{y1 - y0}" rx="2.5" fill="{accent}"/>' +
                            text(PAD + 28, y0 + 26, title, 14.5, accent, "800") + text(PAD + 28, y0 + 45, desc, 11, MUTED) +
                            "".join(text(PAD + 28, y0 + 68 + i * 14, n, 10.5, MUTED, n=19) for i, (n, c) in enumerate(subs[:4])))
        # ---- entry -> the first tier that really receives load balancer traffic (API fact)
        target_tier = next((k for k in order if any(srv_chips.get(v["no"]) for v in tiers[k])), None)
        if mine_lb and target_tier:
            xm = CX1 - 16
            ya, yb = entry_span[1], band_span[target_tier][0]
            layer_lines.append(f'<path d="M{xm} {ya + 2} V{yb - 4}" stroke="{BLUE}" stroke-width="2.4" fill="none" marker-end="url(#bar)"/>' +
                               text(xm - 10, (ya + yb) / 2 + 4, "로드밸런서 → 서버 (카드의 색 점 = 연결된 로드밸런서·포트)", 11, BLUE, anchor="end"))
        # ---- tier-to-tier inferred flow
        for a, b2 in zip(chain, chain[1:]):
            ya, yb = band_span[a][1], band_span[b2][0]
            xm = CX0 + (CX1 - CX0) / 2
            layer_lines.append(f'<path d="M{xm} {ya + 2} V{yb - 4}" stroke="#7b8594" stroke-width="2" stroke-dasharray="5 4" fill="none" marker-end="url(#gar)"/>' +
                               text(xm + 12, (ya + yb) / 2 + 4, "요청 흐름 (서브넷 이름으로 추정)", 11, "#7b8594"))
        # ---- internet -> public LBs, LB -> servers
        for lb in pub_lbs:
            lx, ly, lh = lb_pos[lb["no"]]
            ix = CX0 + (CX1 - CX0) / 2
            layer_lines.append(f'<path d="M{ix} {inet_y + 30} C{ix} {inet_y + 50} {lx + CARD_W / 2} {ly - 24} {lx + CARD_W / 2} {ly}" stroke="{BLUE}" stroke-width="1.6" fill="none" opacity=".7" marker-end="url(#bar)"/>')
        n_srv = len(mine_srv)
        head = (f'<text x="{PAD + 16}" y="{top + 30}" font-size="18" font-weight="800" fill="{INK}">{t(vpc["name"], 40)}</text>' +
                text(PAD + 16 + tw(vpc["name"] or "", 18) + 12, top + 30, " · ".join(x for x in ("VPC", vpc["cidr"], f"서버 {n_srv}대", f"로드밸런서 {len(mine_lb)}개") if x), 13, MUTED))
        layer_bg.append(rect(PAD, top, W - 2 * PAD, bottom - top, "#f6f8fb", "#aab4c0", 12, 1.4) + head + "".join(vbg))
        y = bottom + 22

    # ---- summary strip, legend
    tot_gb = sum(s["size_gb"] or 0 for s in inv["storages"])
    cells = [("서버", f"{len(inv['servers'])}대"), ("블록 스토리지", f"{len(inv['storages'])}개 · {tot_gb / 1024:.1f}TB"), ("스냅샷", f"{len(inv['snapshots'])}개"),
             ("서버 이미지", f"{len(inv['images'])}개"), ("로드밸런서", f"{len(inv['lbs'])}개"), ("공인 IP", f"{len(inv['publicips'])}개"),
             ("NAS", f"{len(inv['nas'])}개"), ("DB", f"{len(inv['dbs'])}개")]
    per = 4
    cw = (W - 2 * PAD - GAP * (per - 1)) / per
    strip = []
    for i, (k, v) in enumerate(cells):
        x = PAD + (i % per) * (cw + GAP)
        yy = y + (i // per) * 64
        strip.append(rect(x, yy, cw, 54, "#fff", LINE, 8) + text(x + 12, yy + 21, k, 12, MUTED) + text(x + 12, yy + 45, v, 16.5, INK, "800"))
    y += 64 * ((len(cells) + per - 1) // per) + 14
    legend, lx = "", PAD + 6
    legend += '<circle cx="%d" cy="%d" r="4.5" fill="%s"/>' % (lx + 5, y, LB_COLORS[0]) + '<circle cx="%d" cy="%d" r="4.5" fill="%s"/>' % (lx + 21, y, LB_COLORS[1])
    legend += text(lx + 34, y + 4, "서버 카드의 색 점 = 그 서버로 트래픽을 보내는 로드밸런서와 포트 (같은 색 = 같은 로드밸런서)", 11.5, MUTED)
    lx += 34 + int(tw("서버 카드의 색 점 = 그 서버로 트래픽을 보내는 로드밸런서와 포트 (같은 색 = 같은 로드밸런서)", 11.5)) + 22
    y += 24
    lx = PAD + 6
    legend += f'<path d="M{lx} {y} h30" stroke="#7b8594" stroke-width="2" stroke-dasharray="5 4" fill="none"/>' + text(lx + 38, y + 4, "계층 흐름 (이름으로 추정)", 11.5, MUTED)
    lx += 38 + int(tw("계층 흐름 (이름으로 추정)", 11.5)) + 22
    for color, shape, label in [(OK, "circle", "실행 중"), ("#9aa3af", "circle", "중지"), (OK, "pill", "백업 7일 이내"), (WARN, "pill", "백업 7일 초과"), (BAD, "pill", "백업 없음")]:
        if shape == "circle":
            legend += f'<circle cx="{lx + 5}" cy="{y}" r="5" fill="{color}"/>'; lx += 16
        else:
            legend += f'<rect x="{lx}" y="{y - 7}" width="22" height="14" rx="7" fill="{color}" fill-opacity="0.14" stroke="{color}" stroke-opacity="0.55"/>'; lx += 28
        legend += text(lx, y + 4, label, 11.5, MUTED); lx += int(tw(label, 11.5)) + 20
    legend += text(W - PAD, y + 4, "백업 = 스냅샷 + 서버 이미지 기준 · ▤ = 블록 스토리지", 11.5, MUTED, anchor="end")
    H = y + 28

    head = (f'<rect width="{W}" height="{H}" fill="#ffffff"/>' +
            f'<text x="{PAD}" y="42" font-size="26" font-weight="800" fill="{INK}">{t(name, 40)} 클라우드 아키텍처</text>' +
            text(PAD, 66, f"NAVER Cloud Platform · 공공 · {inv['collected_at'][:16].replace('T', ' ')} 수집 · 위에서 아래로 요청이 흐르는 순서", 12.5, MUTED))
    defs = ('<defs><marker id="gar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="#7b8594"/></marker>'
            f'<marker id="bar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="{BLUE}"/></marker></defs>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">'
            + defs + head + "".join(layer_bg) + "".join(layer_lines) + "".join(layer_cards) + "".join(strip) + legend + "</svg>")
