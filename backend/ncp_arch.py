"""One-page architecture drawing (SVG) from a collected NCP inventory. Pure function, no network.

Internet -> VPC -> subnet bands (public first) -> server / load balancer / NAT cards,
each server card carrying its storage and backup badges, plus a summary strip.
Every name is XML-escaped.
"""
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

W = 1120
PAD = 28
CARD_W, CARD_H, GAP = 228, 92, 12
FONT = "Pretendard, 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
MAX_CARDS = 36            # 서브넷 하나에 그리는 카드 수 (넘으면 "+N개")
INK, MUTED, LINE = "#1f2733", "#6b7686", "#cfd5dc"
OK, WARN, BAD = "#2f8f5b", "#d98a12", "#c62f34"


def t(s, n=24):
    s = str(s if s is not None else "")
    return escape(s if len(s) <= n else s[: n - 1] + "…")


def text(x, y, s, size=12, color=INK, weight="400", anchor="start", n=200):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{t(s, n)}</text>'


def rect(x, y, w, h, fill="#fff", stroke=LINE, r=8, sw=1, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>'


def tw(s, size):
    """Rough rendered width: Hangul/wide glyphs are full-size, the rest about 0.56 of it."""
    return sum(size if ord(c) > 0x2E80 else size * 0.58 for c in str(s))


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


def server_card(x, y, s, st_by_server, limit):
    run = s["status"] in ("RUN", "")
    parts = [rect(x, y, CARD_W, CARD_H, "#fff", LINE, 7),
             f'<rect x="{x}" y="{y}" width="5" height="{CARD_H}" rx="2.5" fill="{OK if run else "#9aa3af"}"/>',
             text(x + 14, y + 22, s["name"], 14.5, INK, "700", n=22),
             text(x + 14, y + 42, f"{s['spec'] or ''} · {s['cpu'] or '?'}vCPU/{int(s['mem_gb'] or 0)}GB", 12, MUTED, n=34),
             text(x + 14, y + 60, (s["private_ip"] or "-") + (f"  ▸ {s['public_ip']}" if s["public_ip"] else ""), 12, "#3a4656", n=36)]
    sts = st_by_server.get(s["no"], [])
    size = sum(v["size_gb"] or 0 for v in sts)
    color, label = backup_state(s, limit)
    b1, w1 = pill(x + 12, y + 67, f"▤ {len(sts)}개 {int(size)}GB" if sts else "▤ 없음", "#5b6472")
    b2, _ = pill(x + 12 + w1 + 6, y + 67, label, color)
    parts += [b1, b2]
    if not run:
        parts.append(f'<text x="{x + CARD_W - 10}" y="{y + 19}" font-size="10" fill="#9aa3af" text-anchor="end">{escape(s["status"])}</text>')
    return "".join(parts)


def small_card(x, y, title, l1, l2, accent):
    return (rect(x, y, CARD_W, CARD_H, "#fffaf0" if accent == WARN else "#f1f8f3", accent, 7, 1.2) +
            f'<rect x="{x}" y="{y}" width="5" height="{CARD_H}" rx="2.5" fill="{accent}"/>' +
            text(x + 14, y + 24, title, 14.5, INK, "700", n=22) + text(x + 14, y + 47, l1, 12, MUTED, n=36) + text(x + 14, y + 67, l2, 12, "#3a4656", n=36))


def draw(inv, name):
    limit = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    subnets = {s["no"]: s for s in inv["subnets"]}
    st_by_server = {}
    for st in inv["storages"]:
        if st["server"]:
            st_by_server.setdefault(st["server"], []).append(st)
    by_subnet = {}
    for s in inv["servers"]:
        by_subnet.setdefault(s["subnet"], []).append(("srv", s))
    for lb in inv["lbs"]:
        for sn in (lb["subnets"] or [None])[:1]:
            by_subnet.setdefault(sn, []).append(("lb", lb))
    for nat in inv["nats"]:
        by_subnet.setdefault(nat["subnet"], []).append(("nat", nat))

    body, y = [], 150                      # y: current drawing position below the header/internet band
    vpcs = inv["vpcs"] or [{"no": None, "name": "VPC 정보 없음", "cidr": "", "status": ""}]
    vpc_tops = []
    left, right = PAD + 14, W - PAD - 14
    for vpc in vpcs:
        mine = [sn for sn in inv["subnets"] if sn["vpc"] == vpc["no"]] if vpc["no"] else []
        used = sorted([sn for sn in mine if by_subnet.get(sn["no"])], key=lambda sn: (sn["type"] != "PUBLIC", sn["cidr"] or ""))
        empty = len(mine) - len(used)
        top = y
        vpc_tops.append(top)
        # lay the subnet boxes out left to right, wrapping to a new row (each box is as wide as its cards)
        placed, cx0, row_y, row_h = [], left, top + 46, 0
        for sn in used:
            items = by_subnet[sn["no"]]
            shown = items[:MAX_CARDS]
            cb = min(len(shown), 2 if len(shown) <= 6 else (3 if len(shown) <= 12 else 4))
            bw = cb * CARD_W + (cb - 1) * GAP + 28
            bw = max(bw, int(tw(sn["name"] or "", 12.5)) + 40, 180)
            rows = (len(shown) + cb - 1) // cb
            bh = 42 + rows * (CARD_H + GAP) + 2 + (22 if len(items) > MAX_CARDS else 0)
            if cx0 + bw > right and cx0 > left:
                cx0, row_y, row_h = left, row_y + row_h + 12, 0
            placed.append((sn, items, shown, cb, cx0, row_y, bw, bh))
            cx0 += bw + 12
            row_h = max(row_h, bh)
        bands = []
        for sn, items, shown, cb, bx, by, bw, bh in placed:
            pub = sn["type"] == "PUBLIC"
            accent = "#3b82c4" if pub else "#5b6472"
            b = [rect(bx, by, bw, bh, "#ffffff", accent, 8, 1, 'stroke-dasharray="5 4"'),
                 text(bx + 14, by + 20, sn["name"], 14, accent, "700", n=30),
                 text(bx + 14, by + 33, f"{sn['cidr']} · {'Public' if pub else 'Private'} · {sn['zone']}", 11.5, MUTED)]
            for i, (kind, obj) in enumerate(shown):
                cx = bx + 14 + (i % cb) * (CARD_W + GAP)
                cy = by + 46 + (i // cb) * (CARD_H + GAP)
                if kind == "srv":
                    b.append(server_card(cx, cy, obj, st_by_server, limit))
                elif kind == "lb":
                    b.append(small_card(cx, cy, obj["name"], f"LB · {obj['type'].replace('_', ' ').title()} · {obj['network'].title()}", ", ".join(obj["ips"]) or obj["domain"] or "", WARN))
                else:
                    b.append(small_card(cx, cy, obj["name"], "NAT Gateway", f"{obj['ip'] or ''}", OK))
            if len(items) > MAX_CARDS:
                cy = by + 46 + ((len(shown) + cb - 1) // cb) * (CARD_H + GAP)
                b.append(text(bx + 14, cy + 20, f"+ {len(items) - MAX_CARDS}개 더 있어요 (서버 탭에서 확인)", 12, MUTED))
            bands.append("".join(b))
        inner_bottom = (placed[-1][5] + max(p[7] for p in placed if p[5] == placed[-1][5])) if placed else top + 46
        note = (f"그 외 비어 있는 서브넷 {empty}개" if used else (f"서브넷 {empty}개 (서버·LB·NAT 없음)" if empty else "서브넷 없음")) if (empty or not used) else ""
        if note:
            bands.append(text(left, inner_bottom + 22, note, 11.5, MUTED))
            inner_bottom += 28
        bottom = inner_bottom + 14
        n_srv = sum(1 for sn, items, *_ in placed for k, _o in items if k == "srv")
        body.append(rect(PAD, top, W - 2 * PAD, bottom - top, "#f6f8fb", "#aab4c0", 12, 1.4) +
                    f'<text x="{PAD + 16}" y="{top + 28}" font-size="17" font-weight="800" fill="{INK}">{t(vpc["name"], 40)}</text>' +
                    text(PAD + 16 + tw(vpc["name"] or "", 17) + 12, top + 28, " · ".join(x for x in ("VPC", vpc["cidr"], f"서버 {n_srv}대") if x), 13, MUTED) + "".join(bands))
        y = bottom + 24

    # summary strip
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
    lx, items = PAD + 6, [(OK, "circle", "실행 중"), ("#9aa3af", "circle", "중지"), (OK, "pill", "백업 최근 7일 이내"), (WARN, "pill", "백업 7일 초과"), (BAD, "pill", "백업 없음"), (WARN, "box", "로드밸런서"), (OK, "box", "NAT Gateway")]
    legend = ""
    for color, shape, label in items:
        if shape == "circle":
            legend += f'<circle cx="{lx + 5}" cy="{y}" r="5" fill="{color}"/>'; lx += 16
        elif shape == "pill":
            legend += f'<rect x="{lx}" y="{y - 7}" width="22" height="14" rx="7" fill="{color}" fill-opacity="0.14" stroke="{color}" stroke-opacity="0.55"/>'; lx += 28
        else:
            legend += f'<rect x="{lx}" y="{y - 7}" width="16" height="14" rx="3" fill="#fff" stroke="{color}" stroke-width="1.6"/>'; lx += 22
        legend += text(lx, y + 4, label, 11, MUTED); lx += int(tw(label, 11)) + 22
    legend += text(W - PAD, y + 4, "백업 = 스냅샷 + 서버 이미지 기준", 11, MUTED, anchor="end")
    H = y + 28

    # header + internet
    head = (f'<rect width="{W}" height="{H}" fill="#ffffff"/>' +
            f'<text x="{PAD}" y="42" font-size="26" font-weight="800" fill="{INK}">{t(name, 40)} 클라우드 아키텍처</text>' +
            text(PAD, 64, f"NAVER Cloud Platform · 공공 · {inv['collected_at'][:16].replace('T', ' ')} 수집", 12, MUTED))
    ix = W / 2
    head += rect(ix - 80, 84, 160, 40, "#eef3f9", "#3b82c4", 20, 1.4) + text(ix, 109, "Internet", 14, "#2c5f93", "700", "middle")
    pubs = len(inv["publicips"]); lbs = sum(1 for lb in inv["lbs"] if lb["network"] == "PUBLIC")
    head += text(ix + 100, 108, f"공인 IP {pubs}개 · Public LB {lbs}개", 11, "#2c5f93")
    gx = 14
    head += f'<path d="M{ix - 80} 104 H{gx} V{vpc_tops[-1] + 26}" stroke="#3b82c4" stroke-width="1.6" fill="none"/>'
    for top in vpc_tops:
        head += f'<path d="M{gx} {top + 26} H{PAD}" stroke="#3b82c4" stroke-width="1.6" fill="none" marker-end="url(#arr)"/>'
    defs = '<defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#3b82c4"/></marker></defs>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">'
            + defs + head + "".join(body) + "".join(strip) + legend + "</svg>")
