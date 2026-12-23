"""One-page architecture drawing (SVG) from a collected NCP inventory. Pure function, no network.

Top to bottom = the request path:  Internet -> load balancers -> WEB -> APP -> DB.
Each tier is one wide band with its servers as large cards (several per row); a load balancer sits
directly above the first tier it feeds, joined by a coloured arrow (API fact: target groups).
Grey dashed arrows between tiers are flow inferred from subnet names. Servers outside that path
(DMZ, management) and external links (NAT, VPN) follow in their own bands.
Backup age is a filled pill on every card, so a missing backup is visible from across the room.
Every name is XML-escaped.
"""
import re
from datetime import datetime
from math import ceil
from xml.sax.saxutils import escape

W = 1200
PAD = 24
IX0 = PAD + 20
IX1 = W - PAD - 20
CARD_H = 82            # server card; +PUB_H when a card in the band has a public IP
PUB_H = 18
CARD_GAP = 14
MIN_CARD_W = 250
BAND_PAD = 16
LB_H = 84
GUT = 46               # vertical gap that carries the arrows
MAX_NODES = 24         # servers drawn per band (the rest is "+N대")
FONT = "Pretendard, 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
INK, MUTED, SOFT, LINE = "#1b2430", "#586374", "#475467", "#c3ccd6"
OK, BLUE = "#2f8f5b", "#2c6fb0"
LB_COLORS = ["#2c6fb0", "#c2571a", "#7a4fb5", "#17897f", "#b03a6b", "#6a7a1b"]
# backup pill: (text, fill)
STATE = {"ok": ("#17653a", "#dff3e7"), "warn": ("#8a4f00", "#fdecc8"), "bad": ("#a3231a", "#fddcd8")}

# key: (title, description, background, accent)
TIERS = {"dmz": ("DMZ", "인터넷 직접 노출", "#fff4ee", "#b8501a"),
         "web": ("WEB · Gateway", "요청을 가장 먼저 받는 앞단", "#eef5fd", "#2262a5"),
         "app": ("APP · WAS", "업무 로직 처리", "#eef8f1", "#25794d"),
         "db": ("DB", "데이터 저장", "#f5f0fb", "#6b3fa6"),
         "mgt": ("관리 · 운영", "접속·모니터링·배치", "#f1f3f6", "#4a5565"),
         "etc": ("기타", "", "#f1f3f6", "#4a5565")}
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
    """('백업 2.1년 전', state) for a backup date; None date -> no backup."""
    if not date:
        return "백업 없음", "bad"
    try:
        d = (datetime.now() - datetime.strptime(date[:10], "%Y-%m-%d")).days
    except ValueError:
        return "백업 날짜 불명", "warn"
    label = f"{d}일 전" if d < 365 else f"{d / 365:.1f}년 전"
    return f"백업 {label}", "ok" if d <= 7 else ("warn" if d <= 90 else "bad")


def pill(x, y, label, state=None, fg=None, bg=None, size=12, anchor="start"):
    """Rounded label, filled. `state` picks the backup colours; returns (svg, width)."""
    if state:
        fg, bg = STATE[state]
    w = tw(label, size) + 16
    if anchor == "end":
        x -= w
    return rect(x, y, w, 21, bg, fg, 10.5, 1) + text(x + 8, y + 15, label, size, fg, "800"), w


def card(x, y, w, h, s, size_gb, has_pub):
    run = s["status"] in ("RUN", "")
    label, state = age(s["last_backup"] if (s["snapshots"] or s["images"]) else None)
    spec = f"{int(s['cpu'] or 0)}vCPU · {int(s['mem_gb'] or 0)}GB · {s['private_ip'] or '-'}"
    parts = [rect(x, y, w, h, "#fff", "#aeb9c6", 9, 1.3), f'<rect x="{x}" y="{y}" width="7" height="{h}" rx="3.5" fill="{OK if run else "#9aa3af"}"/>',
             text(x + 20, y + 26, s["name"], 15.5, INK, "800", n=int((w - 40 - (0 if run else 50)) / 8.4)), text(x + 20, y + 46, spec, 12.5, SOFT, n=int((w - 30) / 6.6))]
    if not run:
        parts.append(pill(x + w - 12, y + 9, "중지", fg="#667085", bg="#eceff3", size=11.5, anchor="end")[0])
    if has_pub and s["public_ip"]:
        parts.append(text(x + 20, y + 65, f"공인 IP {s['public_ip']}", 12.5, BLUE, "800", n=int((w - 30) / 6.6)))
    by = y + h - 32
    parts.append(text(x + 20, by + 15, f"{int(size_gb)}GB", 12.5, MUTED, "600"))
    parts.append(pill(x + w - 12, by, label, state, anchor="end")[0])
    return "".join(parts)


def ports_txt(ports):
    ps = sorted(ports)
    return ":" + (",".join(str(p) for p in ps) if len(ps) <= 2 else f"{ps[0]} 외 {len(ps) - 1}")


def grid(w):
    """(columns, card width) for a band of width w."""
    inner = w - 2 * BAND_PAD
    cols = max(1, int((inner + CARD_GAP) // (MIN_CARD_W + CARD_GAP)))
    return cols, (inner - (cols - 1) * CARD_GAP) / cols


def band_frame(x, y, w, h, bg, acc, title, count, desc):
    return (rect(x, y, w, h, bg, acc, 12, 1.6, 'stroke-opacity=".7"') + f'<rect x="{x}" y="{y}" width="8" height="{h}" rx="4" fill="{acc}"/>' +
            text(x + 24, y + 32, title, 19, acc, "800") + (text(x + 24 + tw(title, 19) + 12, y + 32, count, 15, SOFT, "700") if count else "") +
            text(x + w - 18, y + 32, desc, 12.5, MUTED, anchor="end"))


def draw(inv, name):
    subnets = {s["no"]: s for s in inv["subnets"]}
    servers = {s["no"]: s for s in inv["servers"]}
    disk = {}
    for st in inv["storages"]:
        if st["server"]:
            disk[st["server"]] = disk.get(st["server"], 0) + (st["size_gb"] or 0)
    lb_color = {lb["no"]: LB_COLORS[i % len(LB_COLORS)] for i, lb in enumerate(inv["lbs"])}
    BX, BW = IX0, IX1 - IX0
    CX = (IX0 + IX1) / 2

    bg_out, line_out, node_out = [], [], []
    y = 100
    vpcs = inv["vpcs"] or [{"no": None, "name": "VPC 정보 없음", "cidr": ""}]

    def arrow(x1, y1, x2, y2, color, dashed=False, mid=None, label=None, marker=None):
        d = f"M{x1} {y1} V{mid} H{x2} V{y2}" if mid is not None else f"M{x1} {y1} L{x2} {y2}"
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        line_out.append(f'<path d="{d}" stroke="{color}" stroke-width="2.4" fill="none"{dash} marker-end="url(#{marker})"/>')
        if label:
            line_out.append(text(x2 + 9, (y1 + y2) / 2 + 4, label, 12.5, color, "800"))

    def band_cards(cur, items, head, has_pub):
        ch = CARD_H + (PUB_H if has_pub else 0)
        cols, cw = grid(BW)
        for i, s in enumerate(items):
            node_out.append(card(BX + BAND_PAD + (i % cols) * (cw + CARD_GAP), cur + head + (i // cols) * (ch + CARD_GAP), cw, ch, s, disk.get(s["no"], 0), has_pub))

    def band_height(n, head, has_pub, more):
        ch = CARD_H + (PUB_H if has_pub else 0)
        cols, _ = grid(BW)
        return head + ceil(n / cols) * (ch + CARD_GAP) - CARD_GAP + (28 if more else 0) + BAND_PAD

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
        reach = {}            # lb no -> {tier: set(ports)}
        for lb in lbs:
            m = {}
            for g in lb.get("groups", []):
                for sn in g["targets"]:
                    s = servers.get(sn)
                    if s:
                        m.setdefault(tier_of(s, subnets.get(s["subnet"])), set()).add(g["port"])
            reach[lb["no"]] = m
        # each LB sits right above the first tier it feeds; the others go above the whole chain
        above = {}
        for lb in lbs:
            hit = [k for k in chain if k in reach[lb["no"]]]
            above.setdefault(hit[0] if hit else None, []).append(lb)

        top = y
        cur = top + 70
        seq = []
        if any(lb["network"] == "PUBLIC" for lb in lbs):
            seq.append(("internet", None))
        if above.get(None):
            seq.append(("lbs", above[None]))
        for k in chain:
            if above.get(k):
                seq.append(("lbs", above[k]))
            seq.append(("tier", k))

        prev = None           # what the arrows start from: {"kind", "bottom", ...}
        for kind, arg in seq:
            if kind == "internet":
                bg_out.append(f'<ellipse cx="{CX}" cy="{cur + 28}" rx="96" ry="28" fill="#e6f0fb" stroke="{BLUE}" stroke-width="2"/>' +
                              text(CX, cur + 26, "인터넷", 17, BLUE, "800", "middle") + text(CX, cur + 44, "외부 사용자", 11.5, BLUE, "600", "middle"))
                prev = {"kind": "internet", "bottom": cur + 56}
                cur += 56 + GUT
            elif kind == "lbs":
                n = len(arg)
                lw = min(380, (BW - (n - 1) * 20) / n)
                x0 = CX - (n * lw + (n - 1) * 20) / 2
                centers = {}
                for i, lb in enumerate(arg):
                    lx, col = x0 + i * (lw + 20), lb_color[lb["no"]]
                    centers[lb["no"]] = lx + lw / 2
                    lp = sorted({li["port"] for li in lb.get("listeners", [])})
                    ports = " · ".join(str(p) for p in lp[:5]) + (f" 외 {len(lp) - 5}" if len(lp) > 5 else "")
                    kind_txt = "공인 로드밸런서" if lb["network"] == "PUBLIC" else "사설 로드밸런서"
                    node_out.append(rect(lx, cur, lw, LB_H, "#fff", col, 10, 2.2) + f'<rect x="{lx}" y="{cur}" width="8" height="{LB_H}" rx="4" fill="{col}"/>' +
                                    text(lx + 22, cur + 27, lb["name"], 16, INK, "800", n=int((lw - 40) / 8.6)) +
                                    text(lx + 22, cur + 47, f"{kind_txt} · {lb['type'].replace('_', ' ').title()}", 12.5, MUTED, n=int((lw - 40) / 6.8)) +
                                    text(lx + 22, cur + 69, f"포트 {ports}" if ports else ", ".join(lb["ips"]), 13.5, col, "800", n=int((lw - 40) / 7.4)))
                if prev and prev["kind"] == "internet":
                    for lb in arg:
                        if lb["network"] == "PUBLIC":
                            arrow(CX, prev["bottom"], centers[lb["no"]], cur - 3, BLUE, mid=prev["bottom"] + GUT / 2, marker="bar")
                elif prev and prev["kind"] == "tier":
                    for lb in arg:
                        arrow(centers[lb["no"]], prev["bottom"], centers[lb["no"]], cur - 3, "#7b8594", dashed=True, marker="gar")
                prev = {"kind": "lbs", "bottom": cur + LB_H, "centers": centers, "lbs": arg}
                cur += LB_H + GUT
            else:
                k = arg
                items = tiers[k][:MAX_NODES]
                title, desc, bgc, acc = TIERS[k]
                has_pub = any(s["public_ip"] for s in items)
                chips = [lb for lb in lbs if k in reach[lb["no"]]]
                head = 52 + (28 if chips else 0)
                h = band_height(len(items), head, has_pub, len(tiers[k]) > MAX_NODES)
                if prev and prev["kind"] == "internet":
                    arrow(CX, prev["bottom"], CX, cur - 3, BLUE, marker="bar")
                elif prev and prev["kind"] == "tier":
                    arrow(CX, prev["bottom"], CX, cur - 3, "#7b8594", dashed=True, marker="gar")
                elif prev and prev["kind"] == "lbs":
                    drawn = 0
                    for lb in prev["lbs"]:
                        ports = reach[lb["no"]].get(k)
                        if ports:
                            c = prev["centers"][lb["no"]]
                            arrow(c, prev["bottom"], c, cur - 3, lb_color[lb["no"]], label=ports_txt(ports), marker=f"a{LB_COLORS.index(lb_color[lb['no']])}")
                            drawn += 1
                    if not drawn:
                        for lb in prev["lbs"]:
                            c = prev["centers"][lb["no"]]
                            arrow(c, prev["bottom"], c, cur - 3, "#7b8594", dashed=True, marker="gar")
                bg_out.append(band_frame(BX, cur, BW, h, bgc, acc, title, f"{len(tiers[k])}대", desc))
                cx = BX + 24
                for lb in chips:
                    lab = f"{lb['name']} {ports_txt(reach[lb['no']][k])}"
                    node_out.append(f'<circle cx="{cx + 6}" cy="{cur + 61}" r="6" fill="{lb_color[lb["no"]]}"/>' + text(cx + 18, cur + 66, lab, 13, SOFT, "600", n=40))
                    cx += 18 + tw(lab, 13) + 26
                band_cards(cur, items, head, has_pub)
                if len(tiers[k]) > MAX_NODES:
                    node_out.append(text(BX + 24, cur + h - BAND_PAD - 4, f"+ {len(tiers[k]) - MAX_NODES}대 더 있어요 (서버 탭에서 확인)", 13, MUTED, "600"))
                prev = {"kind": "tier", "bottom": cur + h}
                cur += h + GUT
        if not seq:
            bg_out.append(text(BX + 20, cur + 24, "이 VPC에는 요청 경로(WEB·APP·DB)에 속한 서버가 없어요", 14, MUTED))
            cur += 46
        else:
            cur += 6 - GUT     # no arrow follows the last element

        # ---- servers outside the request path, then external links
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
        if strips or ext:
            cur += 18
            bg_out.append(text(BX + 4, cur + 12, "요청 경로 밖", 14, MUTED, "800") + f'<path d="M{BX + 4 + tw("요청 경로 밖", 14) + 12} {cur + 7} H{BX + BW}" stroke="{LINE}" stroke-width="1.4"/>')
            cur += 30
        for k, all_items in strips:
            items = all_items[:MAX_NODES]
            title, desc, bgc, acc = TIERS[k]
            has_pub = any(s["public_ip"] for s in items)
            h = band_height(len(items), 52, has_pub, len(all_items) > MAX_NODES)
            bg_out.append(band_frame(BX, cur, BW, h, bgc, acc, title, f"{len(all_items)}대", desc))
            band_cards(cur, items, 52, has_pub)
            if len(all_items) > MAX_NODES:
                node_out.append(text(BX + 24, cur + h - BAND_PAD - 4, f"+ {len(all_items) - MAX_NODES}대 더 있어요 (서버 탭에서 확인)", 13, MUTED, "600"))
            cur += h + 14
        if ext:
            cols, cw = grid(BW)
            h = 52 + ceil(len(ext) / cols) * (60 + CARD_GAP) - CARD_GAP + BAND_PAD
            bg_out.append(band_frame(BX, cur, BW, h, "#fbf8ec", "#7a5f12", "외부 연결", "", "NAT · VPN"))
            for i, (n, d) in enumerate(ext):
                ex, ey = BX + BAND_PAD + (i % cols) * (cw + CARD_GAP), cur + 52 + (i // cols) * (60 + CARD_GAP)
                node_out.append(rect(ex, ey, cw, 60, "#fff", "#aeb9c6", 9, 1.3) + text(ex + 18, ey + 25, n, 15, INK, "800", n=int((cw - 30) / 8.4)) + text(ex + 18, ey + 46, d, 12.5, SOFT, n=int((cw - 30) / 6.6)))
            cur += h + 14
        bottom = cur + 10
        vhead = (f'<text x="{PAD + 20}" y="{top + 38}" font-size="22" font-weight="800" fill="{INK}">{t(vpc["name"], 40)}</text>' +
                 text(PAD + 20 + tw(vpc["name"] or "", 22) + 14, top + 38, " · ".join(x for x in ("VPC", vpc["cidr"], f"서버 {len(mine)}대", f"로드밸런서 {len(lbs)}개") if x), 14, MUTED, "600"))
        bg_out.insert(0, rect(PAD, top, W - 2 * PAD, bottom - top, "#f7f9fb", "#8f9bab", 14, 1.6) + vhead)
        y = bottom + 26

    # ---- footer: counts, then legend
    tot = sum(s["size_gb"] or 0 for s in inv["storages"])
    footer = text(PAD, y + 6, f"서버 {len(inv['servers'])}대 · 블록 스토리지 {len(inv['storages'])}개 {tot / 1024:.1f}TB · 스냅샷 {len(inv['snapshots'])}개 · 서버 이미지 {len(inv['images'])}개 · 로드밸런서 {len(inv['lbs'])}개 · 공인 IP {len(inv['publicips'])}개", 13.5, INK, "700")
    y += 36
    lx, legend = PAD + 2, ""
    for state, lab in (("ok", "백업 7일 이내"), ("warn", "90일 이내"), ("bad", "90일 초과·없음")):
        svg, w = pill(lx, y - 11, lab, state, size=12)
        legend += svg
        lx += w + 12
    lx += 14
    legend += text(lx, y + 4, "공인 IP", 12.5, BLUE, "800")
    lx += tw("공인 IP", 12.5) + 24
    legend += f'<path d="M{lx} {y} h30" stroke="{LB_COLORS[1]}" stroke-width="2.4"/>' + text(lx + 38, y + 4, "로드밸런서 → 서버 계층 (API 확인)", 12.5, MUTED)
    lx += 38 + int(tw("로드밸런서 → 서버 계층 (API 확인)", 12.5)) + 24
    legend += f'<path d="M{lx} {y} h30" stroke="#7b8594" stroke-width="2.4" stroke-dasharray="6 5"/>' + text(lx + 38, y + 4, "계층 간 흐름 (이름으로 추정)", 12.5, MUTED)
    H = y + 30

    head = (f'<rect width="{W}" height="{H}" fill="#ffffff"/>' +
            f'<text x="{PAD}" y="42" font-size="27" font-weight="800" fill="{INK}">{t(name, 40)} 클라우드 아키텍처</text>' +
            text(PAD, 70, f"NAVER Cloud Platform · 공공 · {inv['collected_at'][:16].replace('T', ' ')} 수집 · 위에서 아래로 요청이 흐릅니다 (인터넷 → 로드밸런서 → WEB → APP → DB)", 13.5, MUTED))
    markers = "".join(f'<marker id="a{i}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>' for i, c in enumerate(LB_COLORS))
    defs = ('<defs><marker id="gar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="#7b8594"/></marker>'
            f'<marker id="bar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="{BLUE}"/></marker>{markers}</defs>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">'
            + defs + head + "".join(bg_out) + "".join(line_out) + "".join(node_out) + footer + legend + "</svg>")
