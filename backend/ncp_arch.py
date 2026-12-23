"""One-page architecture drawing from a collected NCP inventory. Pure functions, no network.

layout(inv, name) works out the picture once (groups, icon nodes, arrows, in absolute coordinates);
draw() paints it as an SVG that looks like a draw.io page (grid canvas, icon + caption nodes, thin dashed
groups, bent arrows) and to_drawio() writes the same thing as a real .drawio file that opens and edits in draw.io.

Top to bottom = the request path:  Internet -> load balancers -> WEB -> APP -> DB.  A load balancer sits above the
first tier it feeds, joined by an arrow labelled with the port (API fact: target groups). Grey dashed arrows between
tiers are flow inferred from subnet names. DMZ / management servers and NAT / VPN follow below.
Every name is XML-escaped.
"""
import re
from datetime import datetime
from math import ceil
from xml.sax.saxutils import escape

W, PAD = 1200, 24
BX, BW = PAD + 20, W - 2 * PAD - 40          # tier band: left edge, width
CX = BX + BW / 2
NW, NH, PUB_H, ICON = 150, 120, 14, 48         # server cell width / height (+PUB_H with a public IP), icon size
GAPX, GAPY, GPAD, HEAD = 10, 12, 14, 40
LB_H, GUT = 48, 54
MAX_NODES = 24
FONT = "Helvetica, Arial, Pretendard, 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
INK, MUTED, SOFT, BLUE, LBC = "#222222", "#666666", "#555555", "#1a73e8", "#8c4fff"
STATE = {"ok": "#1e8e3e", "warn": "#e37400", "bad": "#d93025"}

# key: (title, description, fill, accent)
TIERS = {"dmz": ("DMZ", "인터넷 직접 노출", "#fff6f0", "#d2691e"),
         "web": ("WEB · Gateway", "요청을 가장 먼저 받는 앞단", "#f1f7fd", "#2f6fbf"),
         "app": ("APP · WAS", "업무 로직 처리", "#f2faf4", "#2e8b57"),
         "db": ("DB", "데이터 저장", "#f7f3fc", "#7b4cc0"),
         "mgt": ("관리 · 운영", "접속·모니터링·배치", "#f5f6f8", "#5f6b7a"),
         "etc": ("기타", "", "#f5f6f8", "#5f6b7a")}
WORDS = [("dmz", {"dmz"}), ("db", {"db", "rds", "mysql", "mariadb", "pg", "oracle", "mssql", "mongo", "redis", "cache"}),
         ("mgt", {"mgt", "mgmt", "bastion", "ops", "apm", "monitor", "mon", "admin"}),
         ("web", {"web", "front", "proxy", "filter", "nginx", "waf"}), ("app", {"ap", "app", "was", "api", "biz", "tomcat"})]
VPN_TYPES = ("SSLVPN", "IPSECVPN", "VPNGW", "VPN")
EXT_ACCENT = "#9a7b1c"


def tw(s, size):
    return sum(size if ord(c) > 0x2E80 else size * 0.58 for c in str(s))


def fit(s, size, maxw):
    s = str(s if s is not None else "")
    if tw(s, size) <= maxw:
        return s
    while s and tw(s + "…", size) > maxw:
        s = s[:-1]
    return s + "…"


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


def ports_txt(ports):
    ps = sorted(ports)
    return ":" + (",".join(str(p) for p in ps) if len(ps) <= 2 else f"{ps[0]} 외 {len(ps) - 1}")


def grid(w=BW):
    """(columns, cell width) for a band of width w."""
    inner = w - 2 * GPAD
    cols = max(1, int((inner + GAPX) // (NW + GAPX)))
    return cols, (inner - (cols - 1) * GAPX) / cols


def layout(inv, name):
    subnets = {s["no"]: s for s in inv["subnets"]}
    servers = {s["no"]: s for s in inv["servers"]}
    disk = {}
    for st in inv["storages"]:
        if st["server"]:
            disk[st["server"]] = disk.get(st["server"], 0) + (st["size_gb"] or 0)
    groups, nodes, edges, notes = [], [], [], []
    ids = {"g": 0, "n": 0}

    def gid():
        ids["g"] += 1
        return f"g{ids['g']}"

    def nid():
        ids["n"] += 1
        return f"n{ids['n']}"

    def edge(src, dst, kind, x1, y1, x2, y2, label=None, mid=None):
        edges.append({"src": src, "dst": dst, "kind": kind, "label": label, "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                      "mid": (y1 + y2) / 2 if mid is None else mid})

    def server_node(parent, x, y, w, s, has_pub, acc, stopped_icon):
        label, state = age(s["last_backup"] if (s["snapshots"] or s["images"]) else None)
        run = s["status"] in ("RUN", "")
        spec = f"{int(s['cpu'] or 0)}vCPU · {int(s['mem_gb'] or 0)}GB · {int(disk.get(s['no'], 0))}GB"
        lines = [spec, s["private_ip"] or "-"]
        nodes.append({"id": nid(), "parent": parent, "kind": stopped_icon, "x": x, "y": y, "w": w, "h": NH + (PUB_H if has_pub else 0),
                      "label": s["name"] + ("" if run else " (중지)"), "lines": lines, "badge": label, "state": state,
                      "stopped": not run, "public_ip": s["public_ip"], "acc": acc})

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
        reach = {}
        for lb in lbs:
            m = {}
            for g in lb.get("groups", []):
                for sn in g["targets"]:
                    s = servers.get(sn)
                    if s:
                        m.setdefault(tier_of(s, subnets.get(s["subnet"])), set()).add(g["port"])
            reach[lb["no"]] = m
        above = {}
        for lb in lbs:
            hit = [k for k in chain if k in reach[lb["no"]]]
            above.setdefault(hit[0] if hit else None, []).append(lb)

        vg = {"id": gid(), "parent": None, "kind": "vpc", "x": PAD, "y": y, "w": W - 2 * PAD, "h": 0,
              "label": vpc["name"] or "VPC", "sub": " · ".join(x for x in ("VPC", vpc["cidr"], f"서버 {len(mine)}대", f"로드밸런서 {len(lbs)}개") if x),
              "acc": "#2e7d32", "fill": "#ffffff"}
        groups.append(vg)
        top = y
        cur = top + 60
        seq = []
        if any(lb["network"] == "PUBLIC" for lb in lbs):
            seq.append(("internet", None))
        if above.get(None):
            seq.append(("lbs", above[None]))
        for k in chain:
            if above.get(k):
                seq.append(("lbs", above[k]))
            seq.append(("tier", k))

        prev = None
        for kind, arg in seq:
            if kind == "internet":
                i = nid()
                nodes.append({"id": i, "parent": vg["id"], "kind": "internet", "x": CX - 45, "y": cur, "w": 90, "h": 56, "label": "인터넷", "lines": [], "acc": BLUE})
                prev = {"kind": "internet", "ref": ("n", i), "bottom": cur + 56}
                cur += 56 + GUT
            elif kind == "lbs":
                n = len(arg)
                lw = min(300, (BW - (n - 1) * 20) / n)
                x0 = CX - (n * lw + (n - 1) * 20) / 2
                centers, refs = {}, {}
                for i, lb in enumerate(arg):
                    lx = x0 + i * (lw + 20)
                    lp = sorted({li["port"] for li in lb.get("listeners", [])})
                    ports = " · ".join(str(p) for p in lp[:5]) + (f" 외 {len(lp) - 5}" if len(lp) > 5 else "")
                    nid_ = nid()
                    nodes.append({"id": nid_, "parent": vg["id"], "kind": "lb", "x": lx, "y": cur, "w": lw, "h": LB_H, "label": lb["name"],
                                  "lines": [("공인" if lb["network"] == "PUBLIC" else "사설") + f" · {lb['type'].replace('_', ' ').title()}", f"포트 {ports}" if ports else ", ".join(lb["ips"])],
                                  "acc": LBC})
                    centers[lb["no"]], refs[lb["no"]] = lx + ICON / 2, ("n", nid_)
                if prev and prev["kind"] == "internet":
                    for lb in arg:
                        if lb["network"] == "PUBLIC":
                            edge(prev["ref"], refs[lb["no"]], "internet", CX, prev["bottom"], centers[lb["no"]], cur - 2, mid=prev["bottom"] + GUT / 2)
                elif prev and prev["kind"] == "tier":
                    for lb in arg:
                        edge(prev["ref"], refs[lb["no"]], "flow", centers[lb["no"]], prev["bottom"], centers[lb["no"]], cur - 2)
                prev = {"kind": "lbs", "bottom": cur + LB_H, "centers": centers, "refs": refs, "lbs": arg}
                cur += LB_H + GUT
            else:
                k = arg
                items = tiers[k][:MAX_NODES]
                title, desc, bg, acc = TIERS[k]
                has_pub = any(s["public_ip"] for s in items)
                cols, cw = grid()
                nh = NH + (PUB_H if has_pub else 0)
                more = len(tiers[k]) > MAX_NODES
                h = HEAD + ceil(len(items) / cols) * (nh + GAPY) - GAPY + GPAD + (22 if more else 0)
                g = {"id": gid(), "parent": vg["id"], "kind": "tier", "x": BX, "y": cur, "w": BW, "h": h,
                     "label": f"{title}  ({len(tiers[k])}대)", "sub": desc, "acc": acc, "fill": bg}
                groups.append(g)
                if prev and prev["kind"] == "internet":
                    edge(prev["ref"], ("g", g["id"]), "internet", CX, prev["bottom"], CX, cur - 2)
                elif prev and prev["kind"] == "tier":
                    edge(prev["ref"], ("g", g["id"]), "flow", CX, prev["bottom"], CX, cur - 2)
                elif prev and prev["kind"] == "lbs":
                    drawn = 0
                    for lb in prev["lbs"]:
                        ports = reach[lb["no"]].get(k)
                        if ports:
                            c = prev["centers"][lb["no"]]
                            edge(prev["refs"][lb["no"]], ("g", g["id"]), "lb", c, prev["bottom"], c, cur - 2, label=ports_txt(ports))
                            drawn += 1
                    if not drawn:
                        for lb in prev["lbs"]:
                            c = prev["centers"][lb["no"]]
                            edge(prev["refs"][lb["no"]], ("g", g["id"]), "flow", c, prev["bottom"], c, cur - 2)
                for i, s in enumerate(items):
                    server_node(g["id"], BX + GPAD + (i % cols) * (cw + GAPX), cur + HEAD + (i // cols) * (nh + GAPY), cw, s, has_pub, acc, "db" if k == "db" else "server")
                if more:
                    notes.append({"x": BX + GPAD, "y": cur + h - 8, "text": f"+ {len(tiers[k]) - MAX_NODES}대 더 있어요 (서버 탭에서 확인)", "size": 12, "color": MUTED})
                prev = {"kind": "tier", "ref": ("g", g["id"]), "bottom": cur + h}
                cur += h + GUT
        if not seq:
            notes.append({"x": BX + 6, "y": cur + 16, "text": "이 VPC에는 요청 경로(WEB·APP·DB)에 속한 서버가 없어요", "size": 13, "color": MUTED})
            cur += 40
        else:
            cur += 6 - GUT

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
            notes.append({"x": BX + 2, "y": cur + 12, "text": "요청 경로 밖", "size": 13, "color": MUTED, "rule": True, "bold": True})
            cur += 30
        for k, all_items in strips:
            items = all_items[:MAX_NODES]
            title, desc, bg, acc = TIERS[k]
            has_pub = any(s["public_ip"] for s in items)
            cols, cw = grid()
            nh = NH + (PUB_H if has_pub else 0)
            more = len(all_items) > MAX_NODES
            h = HEAD + ceil(len(items) / cols) * (nh + GAPY) - GAPY + GPAD + (22 if more else 0)
            g = {"id": gid(), "parent": vg["id"], "kind": "tier", "x": BX, "y": cur, "w": BW, "h": h, "label": f"{title}  ({len(all_items)}대)", "sub": desc, "acc": acc, "fill": bg}
            groups.append(g)
            for i, s in enumerate(items):
                server_node(g["id"], BX + GPAD + (i % cols) * (cw + GAPX), cur + HEAD + (i // cols) * (nh + GAPY), cw, s, has_pub, acc, "server")
            if more:
                notes.append({"x": BX + GPAD, "y": cur + h - 8, "text": f"+ {len(all_items) - MAX_NODES}대 더 있어요 (서버 탭에서 확인)", "size": 12, "color": MUTED})
            cur += h + 16
        if ext:
            cols, cw = grid()
            h = HEAD + ceil(len(ext) / cols) * (NH - 20 + GAPY) - GAPY + GPAD
            g = {"id": gid(), "parent": vg["id"], "kind": "tier", "x": BX, "y": cur, "w": BW, "h": h, "label": "외부 연결", "sub": "NAT · VPN", "acc": EXT_ACCENT, "fill": "#fbf8ec"}
            groups.append(g)
            for i, (n, d) in enumerate(ext):
                nodes.append({"id": nid(), "parent": g["id"], "kind": "nat", "x": BX + GPAD + (i % cols) * (cw + GAPX), "y": cur + HEAD + (i // cols) * (NH - 20 + GAPY),
                              "w": cw, "h": NH - 20, "label": n, "lines": [d], "acc": EXT_ACCENT})
            cur += h + 16
        vg["h"] = cur + 4 - top
        y = vg["y"] + vg["h"] + 28

    tot = sum(s["size_gb"] or 0 for s in inv["storages"])
    footer = (f"서버 {len(inv['servers'])}대 · 블록 스토리지 {len(inv['storages'])}개 {tot / 1024:.1f}TB · 스냅샷 {len(inv['snapshots'])}개 · "
              f"서버 이미지 {len(inv['images'])}개 · 로드밸런서 {len(inv['lbs'])}개 · 공인 IP {len(inv['publicips'])}개")
    return {"title": f"{name} 클라우드 아키텍처",
            "subtitle": f"NAVER Cloud Platform · 공공 · {inv['collected_at'][:16].replace('T', ' ')} 수집 · 위에서 아래로 요청이 흐릅니다 (인터넷 → 로드밸런서 → WEB → APP → DB)",
            "groups": groups, "nodes": nodes, "edges": edges, "notes": notes, "footer": footer, "footer_y": y + 4, "H": y + 84}


# ---------------------------------------------------------------- SVG (draw.io look)
GLYPHS = {   # white glyphs, 48x48, drawn on a coloured rounded square
    "server": '<rect x="11" y="10" width="26" height="11" rx="2" fill="none" stroke="#fff" stroke-width="2.4"/><rect x="11" y="26" width="26" height="11" rx="2" fill="none" stroke="#fff" stroke-width="2.4"/>'
              '<circle cx="16" cy="15.5" r="1.7" fill="#fff"/><circle cx="16" cy="31.5" r="1.7" fill="#fff"/>',
    "db": '<path d="M12 14v20c0 3 5 5 12 5s12-2 12-5V14" fill="none" stroke="#fff" stroke-width="2.4"/><ellipse cx="24" cy="14" rx="12" ry="5" fill="none" stroke="#fff" stroke-width="2.4"/>'
          '<path d="M12 24c0 3 5 5 12 5s12-2 12-5" fill="none" stroke="#fff" stroke-width="2.4"/>',
    "lb": '<path d="M10 24h10M20 24l10-9h8M20 24l10 9h8" fill="none" stroke="#fff" stroke-width="2.6"/><path d="M34 11l5 4-5 4zM34 29l5 4-5 4z" fill="#fff"/>',
    "nat": '<path d="M10 18h24M28 12l6 6-6 6M38 31H14M20 25l-6 6 6 6" fill="none" stroke="#fff" stroke-width="2.6"/>',
}


def _icon(kind, x, y, color, opacity=1):
    return (f'<g opacity="{opacity}"><rect x="{x}" y="{y}" width="{ICON}" height="{ICON}" rx="5" fill="{color}"/>'
            f'<g transform="translate({x} {y})">{GLYPHS[kind]}</g></g>')


def _txt(x, y, s, size=12, color=INK, weight="400", anchor="middle", maxw=None):
    s = fit(s, size, maxw) if maxw else s
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'


def draw(inv, name):
    sc = layout(inv, name)
    H = sc["H"]
    out = []
    # groups: parents first (VPC, then tiers)
    for g in sc["groups"]:
        if g["kind"] == "vpc":
            out.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" fill="#fff" fill-opacity=".7" stroke="{g["acc"]}" stroke-width="1.6"/>'
                       f'<rect x="{g["x"]}" y="{g["y"]}" width="34" height="34" fill="{g["acc"]}"/>'
                       f'<path d="M10 24a6 6 0 0 1 1-11 8 8 0 0 1 15 2 5 5 0 0 1 0 9z" transform="translate({g["x"] + 3} {g["y"] + 3}) scale(.95)" fill="none" stroke="#fff" stroke-width="2"/>'
                       + _txt(g["x"] + 46, g["y"] + 22, g["label"], 17, INK, "700", "start") + _txt(g["x"] + 54 + tw(g["label"], 17), g["y"] + 22, g["sub"], 12, MUTED, "400", "start"))
        else:
            out.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" fill="{g["fill"]}" fill-opacity=".75" stroke="{g["acc"]}" stroke-width="1.2" stroke-dasharray="6 4"/>'
                       + _txt(g["x"] + 12, g["y"] + 23, g["label"], 14, g["acc"], "700", "start")
                       + (_txt(g["x"] + g["w"] - 12, g["y"] + 23, g["sub"], 11.5, MUTED, "400", "end") if g.get("sub") else ""))
    for n in sc["notes"]:
        if n.get("rule"):
            out.append(f'<path d="M{n["x"] + tw(n["text"], n["size"]) + 10} {n["y"] - 4} H{BX + BW}" stroke="#c7c7c7" stroke-width="1"/>')
        out.append(_txt(n["x"], n["y"], n["text"], n["size"], n["color"], "700" if n.get("bold") else "400", "start"))
    # arrows under the nodes
    arrows = []
    for e in sc["edges"]:
        col = {"lb": "#333333", "flow": "#8a8a8a", "internet": BLUE}[e["kind"]]
        mk = {"lb": "ak", "flow": "ag", "internet": "ab"}[e["kind"]]
        dash = ' stroke-dasharray="6 4"' if e["kind"] == "flow" else ""
        d = f'M{e["x1"]:.1f} {e["y1"]:.1f} V{e["y2"]:.1f}' if abs(e["x1"] - e["x2"]) < 1 else f'M{e["x1"]:.1f} {e["y1"]:.1f} V{e["mid"]:.1f} H{e["x2"]:.1f} V{e["y2"]:.1f}'
        arrows.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="1.6"{dash} marker-end="url(#{mk})"/>')
        if e["label"]:
            lw, ly = tw(e["label"], 11.5) + 10, (e["y1"] + e["y2"]) / 2
            arrows.append(f'<rect x="{e["x2"] + 6:.1f}" y="{ly - 9:.1f}" width="{lw:.1f}" height="18" fill="#fff" stroke="#c7c7c7" stroke-width=".8"/>'
                          + _txt(e["x2"] + 11, ly + 4, e["label"], 11.5, INK, "700", "start"))
    nodes = []
    for n in sc["nodes"]:
        x, y, w = n["x"], n["y"], n["w"]
        if n["kind"] == "internet":
            nodes.append(f'<path d="M{x + 22} {y + 46}a14 14 0 0 1-2-27 18 18 0 0 1 34-4 15 15 0 0 1 20 13 11 11 0 0 1-4 18z" transform="translate(-2 0)" fill="#e8f0fe" stroke="{BLUE}" stroke-width="1.6"/>'
                         + _txt(x + w / 2, y + 36, "인터넷", 13, BLUE, "700"))
        elif n["kind"] == "lb":
            nodes.append(_icon("lb", x, y, n["acc"]) + _txt(x + ICON + 10, y + 15, n["label"], 13, INK, "700", "start", w - ICON - 14)
                         + _txt(x + ICON + 10, y + 30, n["lines"][0], 11, MUTED, "400", "start", w - ICON - 14)
                         + _txt(x + ICON + 10, y + 45, n["lines"][1], 11, n["acc"], "700", "start", w - ICON - 14))
        elif n["kind"] == "nat":
            ix = x + (w - ICON) / 2
            nodes.append(_icon("nat", ix, y + 4, n["acc"]) + _txt(x + w / 2, y + 74, n["label"], 12.5, INK, "700", "middle", w - 8)
                         + "".join(_txt(x + w / 2, y + 90 + i * 14, s, 11, MUTED, "400", "middle", w - 8) for i, s in enumerate(n["lines"])))
        else:
            ix, iy = x + (w - ICON) / 2, y + 4
            op = .4 if n["stopped"] else 1
            cap = (_txt(x + w / 2, y + 70, n["label"], 12.5, INK if not n["stopped"] else MUTED, "700", "middle", w - 6)
                   + _txt(x + w / 2, y + 84, n["lines"][0], 10.5, MUTED, "400", "middle", w - 6)
                   + _txt(x + w / 2, y + 98, n["lines"][1], 10.5, MUTED, "400", "middle", w - 6))
            nodes.append(_icon(n["kind"], ix, iy, n["acc"], op)
                         + f'<circle cx="{ix + ICON - 2:.1f}" cy="{iy + 2}" r="6.5" fill="{STATE[n["state"]]}" stroke="#fff" stroke-width="1.6"/>' + cap)
            # badge line sits under the spec lines; public IP under the badge
            by = y + 113
            nodes.append(_txt(x + w / 2, by, n["badge"], 11, STATE[n["state"]], "700", "middle", w - 6))
            if n.get("public_ip"):
                nodes.append(_txt(x + w / 2, by + PUB_H, f"공인 IP {n['public_ip']}", 10.5, BLUE, "700", "middle", w - 6))

    # legend (draw.io style box) + footer
    fy = sc["footer_y"]
    legend = [f'<rect x="{PAD}" y="{fy + 10}" width="{W - 2 * PAD}" height="42" fill="#fff" stroke="#c7c7c7" stroke-width="1"/>']
    lx = PAD + 14
    for state, lab in (("ok", "백업 7일 이내"), ("warn", "90일 이내"), ("bad", "90일 초과·없음")):
        legend.append(f'<circle cx="{lx + 6}" cy="{fy + 31}" r="6" fill="{STATE[state]}"/>' + _txt(lx + 18, fy + 35, lab, 12, SOFT, "400", "start"))
        lx += 30 + tw(lab, 12)
    lx += 16
    for col, dash, lab in (("#333333", "", "로드밸런서 → 서버 계층 (API 확인)"), ("#8a8a8a", ' stroke-dasharray="6 4"', "계층 간 흐름 (이름으로 추정)"), (BLUE, "", "인터넷")):
        legend.append(f'<path d="M{lx} {fy + 31} h30" stroke="{col}" stroke-width="1.6"{dash}/>' + _txt(lx + 38, fy + 35, lab, 12, SOFT, "400", "start"))
        lx += 52 + tw(lab, 12)
    foot = _txt(PAD, fy + 2, sc["footer"], 12.5, INK, "700", "start")
    H = fy + 70

    def mk(i, c):
        return f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
    defs = ('<defs><pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse"><path d="M20 0H0V20" fill="none" stroke="#e4e4e4" stroke-width=".7"/></pattern>'
            + mk("ak", "#333333") + mk("ag", "#8a8a8a") + mk("ab", BLUE) + "</defs>")
    head = (f'<rect width="{W}" height="{H}" fill="#ffffff"/><rect width="{W}" height="{H}" fill="url(#grid)"/>'
            + _txt(PAD, 40, sc["title"], 24, INK, "700", "start") + _txt(PAD, 64, sc["subtitle"], 12, MUTED, "400", "start"))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">'
            + defs + head + "".join(out) + "".join(arrows) + "".join(nodes) + foot + "".join(legend) + "</svg>")


# ---------------------------------------------------------------- .drawio (mxGraph XML)
RES = {"server": "mxgraph.aws4.ec2", "db": "mxgraph.aws4.rds", "lb": "mxgraph.aws4.elastic_load_balancing", "nat": "mxgraph.aws4.nat_gateway"}


def _q(s):
    return escape(str(s), {'"': "&quot;"})


def _html(s):
    """text for a draw.io html=1 label: escaped for HTML first, then for the XML attribute"""
    return _q(escape(str(s)))


def to_drawio(inv, name):
    sc = layout(inv, name)
    _seq = iter(range(1, 10**6))
    abs_of = {g["id"]: g for g in sc["groups"]}
    cells = []

    def rel(parent, x, y):
        p = abs_of.get(parent)
        return (x - p["x"], y - p["y"]) if p else (x, y)

    def cell(i, value, style, parent, x, y, w, h, vertex=True):
        rx, ry = rel(parent, x, y)
        cells.append(f'<mxCell id="{i}" value="{value}" style="{style}" vertex="1" parent="{parent or "1"}">'
                     f'<mxGeometry x="{rx:.0f}" y="{ry:.0f}" width="{w:.0f}" height="{h:.0f}" as="geometry"/></mxCell>')

    cell("title", _html(sc["title"]), "text;html=1;align=left;verticalAlign=middle;fontSize=22;fontStyle=1;", None, PAD, 14, 900, 34)
    cell("sub", _html(sc["subtitle"]), "text;html=1;align=left;verticalAlign=middle;fontSize=11;fontColor=#666666;", None, PAD, 50, 1100, 22)
    for g in sc["groups"]:
        if g["kind"] == "vpc":
            style = f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor={g['acc']};strokeWidth=2;verticalAlign=top;align=left;spacingLeft=44;spacingTop=6;fontSize=15;fontStyle=1;container=1;collapsible=0;recursiveResize=0;"
            val = _html(g["label"]) + "&#160;&#160;" + f'&lt;font style=&quot;font-size:11px;font-weight:normal;color:#666666&quot;&gt;{_html(g["sub"])}&lt;/font&gt;'
        else:
            style = f"rounded=0;whiteSpace=wrap;html=1;fillColor={g['fill']};strokeColor={g['acc']};dashed=1;dashPattern=6 4;verticalAlign=top;align=left;spacingLeft=10;spacingTop=2;fontSize=13;fontStyle=1;fontColor={g['acc']};container=1;collapsible=0;recursiveResize=0;"
            val = _html(g["label"]) + (f"&#160;&#160;" + f'&lt;font style=&quot;font-size:11px;font-weight:normal;color:#666666&quot;&gt;{_html(g["sub"])}&lt;/font&gt;' if g.get("sub") else "")
        cell(g["id"], val, style, g["parent"], g["x"], g["y"], g["w"], g["h"])
    for n in sc["nodes"]:
        x, y, w = n["x"], n["y"], n["w"]
        if n["kind"] == "internet":
            cell(n["id"], _html("인터넷"), f"ellipse;shape=cloud;whiteSpace=wrap;html=1;fillColor=#e8f0fe;strokeColor={BLUE};fontColor={BLUE};fontStyle=1;", n["parent"], x, y, 90, 56)
            continue
        base = f"sketch=0;outlineConnect=0;gradientColor=none;fillColor={n['acc']};strokeColor=#ffffff;dashed=0;aspect=fixed;html=1;fontSize=11;fontColor=#222222;shape=mxgraph.aws4.resourceIcon;resIcon={RES[n['kind']]};"
        if n["kind"] == "lb":
            val = "&lt;b&gt;" + _html(n["label"]) + "&lt;/b&gt;&lt;br&gt;" + "&lt;br&gt;".join(_html(s) for s in n["lines"])
            cell(n["id"], val, base + "verticalLabelPosition=middle;labelPosition=right;align=left;verticalAlign=middle;spacingLeft=6;", n["parent"], x, y, ICON, ICON)
        else:
            parts = ["&lt;b&gt;" + _html(n["label"]) + "&lt;/b&gt;"] + [f'&lt;font color=&quot;#666666&quot;&gt;{_html(s)}&lt;/font&gt;' for s in n["lines"]]
            if n["kind"] != "nat":
                parts.append(f'&lt;font color=&quot;{STATE[n["state"]]}&quot;&gt;&lt;b&gt;{_html(n["badge"])}&lt;/b&gt;&lt;/font&gt;')
                if n.get("public_ip"):
                    parts.append(f'&lt;font color=&quot;{BLUE}&quot;&gt;{_html("공인 IP " + n["public_ip"])}&lt;/font&gt;')
            cell(n["id"], "&lt;br&gt;".join(parts), base + "verticalLabelPosition=bottom;verticalAlign=top;align=center;" + ("opacity=40;" if n.get("stopped") else ""),
                 n["parent"], x + (w - ICON) / 2, y + 4, ICON, ICON)
    for note in sc["notes"]:
        cell(f"note{next(_seq)}", _html(note["text"]), f"text;html=1;align=left;verticalAlign=middle;fontSize={note['size']};fontColor={note['color']};{'fontStyle=1;' if note.get('bold') else ''}",
             None, note["x"], note["y"] - 14, 500, 20)
    cell("footer", _html(sc["footer"]), "text;html=1;align=left;verticalAlign=middle;fontSize=11;fontStyle=1;", None, PAD, sc["footer_y"] - 10, 1100, 22)
    for i, e in enumerate(sc["edges"], 1):
        col = {"lb": "#333333", "flow": "#8a8a8a", "internet": BLUE}[e["kind"]]
        src, dst = e["src"], e["dst"]
        ex = ey = ""
        if src[0] == "g":
            g = abs_of[src[1]]
            ex = f"exitX={(e['x1'] - g['x']) / g['w']:.3f};exitY=1;exitDx=0;exitDy=0;"
        else:
            ex = "exitX=0.5;exitY=1;exitDx=0;exitDy=0;"
        if dst[0] == "g":
            g = abs_of[dst[1]]
            ey = f"entryX={(e['x2'] - g['x']) / g['w']:.3f};entryY=0;entryDx=0;entryDy=0;"
        else:
            ey = "entryX=0.5;entryY=0;entryDx=0;entryDy=0;"
        style = (f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=block;endFill=1;strokeWidth=1.5;strokeColor={col};fontSize=11;fontStyle=1;labelBackgroundColor=#ffffff;"
                 + ("dashed=1;" if e["kind"] == "flow" else "") + ex + ey)
        cells.append(f'<mxCell id="e{i}" value="{_html(e["label"] or "")}" style="{style}" edge="1" parent="1" source="{src[1]}" target="{dst[1]}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<mxfile host="app.diagrams.net"><diagram name="{_q(name)} 아키텍처" id="arch"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="0" pageScale="1" pageWidth="{W}" pageHeight="{sc["H"]}" math="0" shadow="0">'
            '<root><mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")
