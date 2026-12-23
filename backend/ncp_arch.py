"""One-page architecture drawing from a collected NCP inventory. Pure functions, no network.

layout(inv, name) works out the picture once (groups, icon nodes, arrows, in absolute coordinates);
draw() paints it as an SVG that looks like a draw.io page and to_drawio() writes the same thing as a real .drawio file.

Few words, many arrows. Top to bottom = the request path:  Internet -> load balancers -> WEB -> APP -> DB.
  blue arrows   internet / load balancer traffic; the arrow into a load balancer carries its listeners ("HTTPS 443"),
                the arrows out of it carry the target group ("tg-web :8080"), one colour per target group (API facts)
  dark arrows   a security-group (ACG) rule that clearly says "tier A may reach tier B on port P"
  dashed grey   flow only guessed from subnet names
ACG rules are used only when both ends resolve to exactly one tier (source ACG or an exact subnet / single host);
broad or shared rules are left out. Rules open to 0.0.0.0/0 show as an amber note in the tier's title.
Every name is XML-escaped.
"""
import re
from datetime import datetime
from ipaddress import ip_address, ip_network
from math import ceil
from xml.sax.saxutils import escape

W, PAD = 1200, 24
BX, BW = PAD + 20, W - 2 * PAD - 40          # tier band: left edge, width
CX = BX + BW / 2
NW, NH0, LINE_H, ICON = 150, 92, 14, 48        # min server cell width, base cell height (+LINE_H per optional line), icon size
GAPX, GAPY, GPAD, HEAD = 10, 12, 14, 40
LB_H, GUT = 48, 64
TGC = ["#1a73e8", "#e37400", "#8c4fff", "#0f9d8a", "#d6336c", "#6a7a1b"]   # one colour per target group
MAX_NODES = 24
FONT = "Helvetica, Arial, Pretendard, 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
INK, MUTED, SOFT, BLUE, LBC, ACGC, AMBER = "#222222", "#666666", "#555555", "#1a73e8", "#8c4fff", "#37474f", "#c26a00"
STATE = {"ok": "#1e8e3e", "warn": "#e37400", "bad": "#d93025"}

# key: (title, fill, accent)
TIERS = {"dmz": ("DMZ", "#fff6f0", "#d2691e"), "web": ("WEB · Gateway", "#f1f7fd", "#2f6fbf"),
         "app": ("APP · WAS", "#f2faf4", "#2e8b57"), "db": ("DB", "#f7f3fc", "#7b4cc0"),
         "mgt": ("관리 · 운영", "#f5f6f8", "#5f6b7a"), "etc": ("기타", "#f5f6f8", "#5f6b7a")}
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


def pp(pairs, limit=4):
    """[('HTTPS', 443), ('HTTP', 80)] -> 'HTTPS 443 · HTTP 80'; TCP 80, TCP 443 -> 'TCP 80,443'; long lists are cut."""
    by = {}
    for proto, port in pairs:
        by.setdefault(str(proto), [])
        if str(port) not in by[proto]:
            by[proto].append(str(port))
    n = sum(len(v) for v in by.values())
    if n > limit:
        proto, v = next(iter(by.items()))
        return f"{proto} {v[0]} 외 {n - 1}"
    return " · ".join(f"{proto} {','.join(sorted(v, key=lambda x: (len(x), x)))}" for proto, v in by.items())


def acg_info(inv, vpc_no, mine, subnets, tier_of_srv):
    """({(src_tier, dst_tier): [(proto, ports)]}, {tier: [(proto, ports)]}) from the inbound ACG rules that are unambiguous."""
    by_no = {a["no"]: a for a in inv["acgs"]}
    users = {}
    for s in mine:
        for an in s.get("acg") or []:
            users.setdefault(an, []).append(s)
    tiers_of = lambda servs: {tier_of_srv[s["no"]] for s in servs}   # noqa: E731
    sub_nets = []
    for sn in inv["subnets"]:
        if vpc_no is None or sn["vpc"] == vpc_no:
            try:
                sub_nets.append((ip_network(sn["cidr"], strict=False), sn["no"]))
            except (ValueError, TypeError):
                pass
    flows, expose = {}, {}
    for a in inv["acgs"]:
        if vpc_no is not None and a.get("vpc") != vpc_no:
            continue
        dts = tiers_of(users.get(a["name"], []))
        for r in a.get("rules", []):
            if r.get("dir") != "in" or r.get("proto") not in ("TCP", "UDP") or not dts:
                continue
            item = (r["proto"], r.get("ports") or "전체")
            if r.get("cidr") == "0.0.0.0/0" and not r.get("src_acg"):
                for t in dts:
                    expose.setdefault(t, []).append(item)
                continue
            if len(dts) != 1:
                continue                                    # shared by several tiers: ambiguous, leave it
            src = set()
            if r.get("src_acg"):
                sa = by_no.get(str(r["src_acg"]))
                src = tiers_of(users.get(sa["name"], [])) if sa else set()
            elif r.get("cidr"):
                try:
                    net = ip_network(r["cidr"], strict=False)
                except ValueError:
                    continue
                exact = [no for n_, no in sub_nets if n_ == net]
                if exact:
                    src = tiers_of([s for s in mine if s["subnet"] == exact[0]])
                elif net.prefixlen == net.max_prefixlen:
                    src = tiers_of([s for s in mine if s.get("private_ip") and ip_address(s["private_ip"]) in net])
            if len(src) == 1:
                st, dt = next(iter(src)), next(iter(dts))
                if st != dt:
                    flows.setdefault((st, dt), []).append(item)
    return flows, expose


def grid(w=BW):
    """(columns, cell width) for a band of width w."""
    inner = w - 2 * GPAD
    cols = max(1, int((inner + GAPX) // (NW + GAPX)))
    return cols, (inner - (cols - 1) * GAPX) / cols


def layout(inv, name):
    subnets = {s["no"]: s for s in inv["subnets"]}
    servers = {s["no"]: s for s in inv["servers"]}
    groups, nodes, edges, notes = [], [], [], []
    ids = {"g": 0, "n": 0}

    def gid():
        ids["g"] += 1
        return f"g{ids['g']}"

    def nid():
        ids["n"] += 1
        return f"n{ids['n']}"

    def edge(src, dst, kind, x1, y1, x2, y2, label=None, mid=None, color=None, lab=None):
        edges.append({"src": src, "dst": dst, "kind": kind, "label": label, "color": color, "lab": lab, "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                      "mid": (y1 + y2) / 2 if mid is None else mid})

    # optional lines are reserved once for the whole picture so every server cell has the same height
    states = {s["no"]: age(s["last_backup"] if (s["snapshots"] or s["images"]) else None) for s in inv["servers"]}
    any_pub = any(s["public_ip"] for s in inv["servers"])
    any_warn = any(st[1] != "ok" for st in states.values())
    NH = NH0 + (LINE_H if any_pub else 0) + (LINE_H if any_warn else 0)

    def server_node(parent, x, y, w, s, acc, icon, tagged):
        label, state = states[s["no"]]
        run = s["status"] in ("RUN", "")
        node = {"id": nid(), "parent": parent, "kind": icon, "x": x, "y": y, "w": w, "h": NH, "label": s["name"] + ("" if run else " (중지)"),
                "lines": [s["private_ip"] or "-"], "badge": label if state != "ok" else None, "state": state, "stopped": not run,
                "public_ip": s["public_ip"], "acc": acc, "pubslot": any_pub, "warnslot": any_warn, "tag": tagged.get(s["no"])}
        nodes.append(node)
        return node

    y = 96
    vpcs = inv["vpcs"] or [{"no": None, "name": "VPC 정보 없음", "cidr": ""}]
    for vpc in vpcs:
        mine = [s for s in inv["servers"] if s["vpc"] == vpc["no"] or vpc["no"] is None]
        lbs = [lb for lb in inv["lbs"] if lb["vpc"] == vpc["no"]]
        nats = [n for n in inv["nats"] if n["vpc"] == vpc["no"]]
        tiers, tier_of_srv = {}, {}
        for s in mine:
            k = tier_of(s, subnets.get(s["subnet"]))
            tier_of_srv[s["no"]] = k
            tiers.setdefault(k, []).append(s)
        for k in tiers:
            tiers[k].sort(key=lambda s: s["name"])
        chain = [k for k in ("web", "app", "db") if tiers.get(k)]
        side = [k for k in ("dmz", "mgt", "etc") if tiers.get(k)]
        flows, expose = acg_info(inv, vpc["no"], mine, subnets, tier_of_srv)
        reach = {}
        for lb in lbs:
            m = {}
            for g_ in lb.get("groups", []):
                for sn in g_["targets"]:
                    if sn in servers:
                        m.setdefault(tier_of_srv.get(sn) or tier_of(servers[sn], subnets.get(servers[sn]["subnet"])), set()).add(g_["port"])
            reach[lb["no"]] = m
        tgcol, tagged, ci = {}, {}, 0
        for lb in lbs:
            for g_ in lb.get("groups", []):
                tgcol[(lb["no"], g_["name"])] = TGC[ci % len(TGC)]
                ci += 1
                for sn in g_["targets"]:
                    tagged.setdefault(sn, (g_["name"], tgcol[(lb["no"], g_["name"])]))
        above = {}
        for lb in lbs:
            hit = [k for k in chain if k in reach[lb["no"]]]
            above.setdefault(hit[0] if hit else None, []).append(lb)

        vg = {"id": gid(), "parent": None, "kind": "vpc", "x": PAD, "y": y, "w": W - 2 * PAD, "h": 0, "label": vpc["name"] or "VPC",
              "sub": " · ".join(x for x in ("VPC", vpc["cidr"], f"서버 {len(mine)}대") if x), "acc": "#2e7d32", "fill": "#ffffff"}
        groups.append(vg)
        top = y
        cur = top + 64
        seq = []
        if any(lb["network"] == "PUBLIC" for lb in lbs) or any(expose.get(k) for k in chain[:1]):
            seq.append(("internet", None))
        if above.get(None):
            seq.append(("lbs", above[None]))
        for k in chain:
            if above.get(k):
                seq.append(("lbs", above[k]))
            seq.append(("tier", k))

        def lb_in_label(lb):
            return pp([(li["proto"], li["port"]) for li in lb.get("listeners", [])]) or None

        def tier_group(k, all_items, items):
            title, bg, acc = TIERS[k]
            cols, cw = grid()
            h = HEAD + ceil(len(items) / cols) * (NH + GAPY) - GAPY + GPAD + (22 if len(all_items) > MAX_NODES else 0)
            warn = ("인터넷 개방 " + pp(expose[k])) if expose.get(k) else ""
            g = {"id": gid(), "parent": vg["id"], "kind": "tier", "x": BX, "y": cur, "w": BW, "h": h,
                 "label": f"{title}  ({len(all_items)}대)", "sub": warn, "warn": bool(warn), "acc": acc, "fill": bg}
            groups.append(g)
            placed = {}
            for i, s in enumerate(items):
                placed[s["no"]] = server_node(g["id"], BX + GPAD + (i % cols) * (cw + GAPX), cur + HEAD + (i // cols) * (NH + GAPY), cw, s, acc,
                                              "db" if k == "db" else "server", tagged)
            if len(all_items) > MAX_NODES:
                notes.append({"x": BX + GPAD, "y": cur + h - 8, "text": f"+ {len(all_items) - MAX_NODES}대 더 있어요 (서버 탭에서 확인)", "size": 12, "color": MUTED})
            return g, h, placed

        prev = None
        for kind, arg in seq:
            if kind == "internet":
                i = nid()
                nodes.append({"id": i, "parent": vg["id"], "kind": "internet", "x": CX - 45, "y": cur, "w": 90, "h": 56, "label": "인터넷", "lines": [], "acc": BLUE})
                prev = {"kind": "internet", "ref": ("n", i), "bottom": cur + 56}
                cur += 56 + GUT
            elif kind == "lbs":
                n = len(arg)
                lw = min(280, (BW - (n - 1) * 24) / n)
                x0 = CX - (n * lw + (n - 1) * 24) / 2
                lnodes = {}
                for i, lb in enumerate(arg):
                    lx = x0 + i * (lw + 24)
                    nid_ = nid()
                    nodes.append({"id": nid_, "parent": vg["id"], "kind": "lb", "x": lx, "y": cur, "w": lw, "h": LB_H, "label": lb["name"],
                                  "lines": [("공인 LB" if lb["network"] == "PUBLIC" else "사설 LB")], "acc": LBC})
                    lnodes[lb["no"]] = {"ref": ("n", nid_), "cx": lx + ICON / 2}
                    c_ = lx + ICON / 2
                    if prev and prev["kind"] == "internet":
                        if lb["network"] == "PUBLIC":
                            edge(prev["ref"], ("n", nid_), "internet", CX, prev["bottom"], c_, cur - 2, label=lb_in_label(lb), mid=prev["bottom"] + GUT / 2)
                    elif prev and prev["kind"] == "tier":
                        nxt = next((k2 for k2 in chain if k2 in reach[lb["no"]]), None)
                        fl = flows.get((prev["key"], nxt))
                        if fl:
                            edge(prev["ref"], ("n", nid_), "acg", c_, prev["bottom"], c_, cur - 2, label=pp(fl))
                        else:
                            edge(prev["ref"], ("n", nid_), "flow", c_, prev["bottom"], c_, cur - 2, label=lb_in_label(lb))
                prev = {"kind": "lbs", "bottom": cur + LB_H, "nodes": lnodes, "lbs": arg}
                cur += LB_H + GUT
            else:
                k = arg
                items = tiers[k][:MAX_NODES]
                g, h, placed = tier_group(k, tiers[k], items)
                if prev and prev["kind"] == "internet":
                    edge(prev["ref"], ("g", g["id"]), "internet", CX, prev["bottom"], CX, cur - 2, label=pp(expose[k]) if expose.get(k) else None)
                elif prev and prev["kind"] == "tier":
                    fl = flows.get((prev["key"], k))
                    if fl:
                        edge(prev["ref"], ("g", g["id"]), "acg", CX, prev["bottom"], CX, cur - 2, label=pp(fl))
                    else:
                        edge(prev["ref"], ("g", g["id"]), "flow", CX, prev["bottom"], CX, cur - 2)
                elif prev and prev["kind"] == "lbs":
                    drawn = 0
                    for lb in prev["lbs"]:
                        nd = prev["nodes"][lb["no"]]
                        x1, y1, y2, covered = nd["cx"], prev["bottom"], cur - 2, False
                        for ti, g_ in enumerate(lb.get("groups", [])):
                            tgt = [placed[sn] for sn in g_["targets"] if sn in placed]
                            if not tgt:
                                continue
                            covered = True
                            drawn += 1
                            col = tgcol[(lb["no"], g_["name"])]
                            lab = g_["name"] + (f" :{g_['port']}" if g_.get("port") else "")
                            mid = (y1 + y2) / 2 + (ti % 3 - 1) * 10
                            if len(tgt) > 8:
                                edge(nd["ref"], ("g", g["id"]), "tg", x1, y1, x1, y2, label=f"{lab} → {len(tgt)}대", color=col)
                                continue
                            xs = sorted({nd_["x"] + nd_["w"] / 2 for nd_ in tgt})
                            anchor = ((min(xs + [x1]) + max(xs + [x1])) / 2, mid) if len(xs) > 1 or abs(xs[0] - x1) > 1 else None
                            for j, x2 in enumerate(xs):
                                edge(nd["ref"], ("g", g["id"]), "tg", x1, y1, x2, y2, label=lab if j == 0 else None, color=col, mid=mid, lab=anchor if j == 0 else None)
                        ports = reach[lb["no"]].get(k)
                        if ports and not covered:
                            edge(nd["ref"], ("g", g["id"]), "lb", x1, y1, x1, y2, label=ports_txt(ports))
                            drawn += 1
                    if not drawn:
                        for lb in prev["lbs"]:
                            nd = prev["nodes"][lb["no"]]
                            edge(nd["ref"], ("g", g["id"]), "flow", nd["cx"], prev["bottom"], nd["cx"], cur - 2)
                prev = {"kind": "tier", "key": k, "ref": ("g", g["id"]), "bottom": cur + h}
                cur += h + GUT
        if not seq:
            notes.append({"x": BX + 6, "y": cur + 16, "text": "이 VPC에는 요청 경로(WEB·APP·DB)에 속한 서버가 없어요", "size": 13, "color": MUTED})
            cur += 40
        else:
            cur += 6 - GUT

        strips = [(k, tiers[k]) for k in side]
        ext = [(n["name"], f"NAT · {n['ip'] or ''}") for n in nats]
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
            g, h, _ = tier_group(k, all_items, all_items[:MAX_NODES])
            cur += h + 16
        if ext:
            cols, cw = grid()
            eh = NH - 20
            h = HEAD + ceil(len(ext) / cols) * (eh + GAPY) - GAPY + GPAD
            g = {"id": gid(), "parent": vg["id"], "kind": "tier", "x": BX, "y": cur, "w": BW, "h": h, "label": "외부 연결", "sub": "", "acc": EXT_ACCENT, "fill": "#fbf8ec"}
            groups.append(g)
            for i, (n, d) in enumerate(ext):
                nodes.append({"id": nid(), "parent": g["id"], "kind": "nat", "x": BX + GPAD + (i % cols) * (cw + GAPX), "y": cur + HEAD + (i // cols) * (eh + GAPY),
                              "w": cw, "h": eh, "label": n, "lines": [d], "acc": EXT_ACCENT})
            cur += h + 16
        vg["h"] = cur + 4 - top
        y = vg["y"] + vg["h"] + 28

    footer = f"서버 {len(inv['servers'])}대 · 로드밸런서 {len(inv['lbs'])}개 · 공인 IP {len(inv['publicips'])}개"
    return {"title": f"{name} 클라우드 아키텍처", "subtitle": f"NAVER Cloud Platform · {inv['collected_at'][:16].replace('T', ' ')} 수집",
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
EDGE_COLOR = {"lb": BLUE, "internet": BLUE, "acg": ACGC, "flow": "#8a8a8a"}


def _icon(kind, x, y, color, opacity=1):
    return (f'<g opacity="{opacity}"><rect x="{x}" y="{y}" width="{ICON}" height="{ICON}" rx="5" fill="{color}"/>'
            f'<g transform="translate({x} {y})">{GLYPHS[kind]}</g></g>')


def _txt(x, y, s, size=12, color=INK, weight="400", anchor="middle", maxw=None):
    s = fit(s, size, maxw) if maxw else s
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'


def draw(inv, name):
    sc = layout(inv, name)
    out = []
    for g in sc["groups"]:            # parents come first
        if g["kind"] == "vpc":
            out.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" fill="#fff" fill-opacity=".7" stroke="{g["acc"]}" stroke-width="1.6"/>'
                       f'<rect x="{g["x"]}" y="{g["y"]}" width="34" height="34" fill="{g["acc"]}"/>'
                       f'<path d="M10 24a6 6 0 0 1 1-11 8 8 0 0 1 15 2 5 5 0 0 1 0 9z" transform="translate({g["x"] + 3} {g["y"] + 3}) scale(.95)" fill="none" stroke="#fff" stroke-width="2"/>'
                       + _txt(g["x"] + 46, g["y"] + 22, g["label"], 17, INK, "700", "start") + _txt(g["x"] + 54 + tw(g["label"], 17), g["y"] + 22, g["sub"], 12, MUTED, "400", "start"))
        else:
            out.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" fill="{g["fill"]}" fill-opacity=".75" stroke="{g["acc"]}" stroke-width="1.2" stroke-dasharray="6 4"/>'
                       + _txt(g["x"] + 12, g["y"] + 23, g["label"], 14, g["acc"], "700", "start")
                       + (_txt(g["x"] + g["w"] - 12, g["y"] + 23, g["sub"], 12, AMBER if g.get("warn") else MUTED, "700" if g.get("warn") else "400", "end") if g.get("sub") else ""))
    for n in sc["notes"]:
        if n.get("rule"):
            out.append(f'<path d="M{n["x"] + tw(n["text"], n["size"]) + 10} {n["y"] - 4} H{BX + BW}" stroke="#c7c7c7" stroke-width="1"/>')
        out.append(_txt(n["x"], n["y"], n["text"], n["size"], n["color"], "700" if n.get("bold") else "400", "start"))
    arrows, used = [], set(EDGE_COLOR.values())
    for e in sc["edges"]:
        col = e.get("color") or EDGE_COLOR[e["kind"]]
        used.add(col)
        dash = ' stroke-dasharray="6 4"' if e["kind"] == "flow" else ""
        d = f'M{e["x1"]:.1f} {e["y1"]:.1f} V{e["y2"]:.1f}' if abs(e["x1"] - e["x2"]) < 1 else f'M{e["x1"]:.1f} {e["y1"]:.1f} V{e["mid"]:.1f} H{e["x2"]:.1f} V{e["y2"]:.1f}'
        arrows.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="1.8"{dash} marker-end="url(#m{col[1:]})"/>')
        if e["label"]:
            lw = tw(e["label"], 11.5) + 12
            if e.get("lab"):
                lx, ly = e["lab"][0] - lw / 2, e["lab"][1]
            elif abs(e["x1"] - e["x2"]) < 1:
                lx, ly = e["x2"] + 8, (e["y1"] + e["y2"]) / 2
            else:
                lx, ly = (e["x1"] + e["x2"]) / 2 - lw / 2, e["mid"]
            arrows.append(f'<rect x="{lx:.1f}" y="{ly - 9:.1f}" width="{lw:.1f}" height="18" rx="9" fill="#fff" stroke="{col}" stroke-width="1"/>'
                          + _txt(lx + 6, ly + 4, e["label"], 11.5, col if e["kind"] != "flow" else INK, "700", "start"))
    nodes = []
    for n in sc["nodes"]:
        x, y, w = n["x"], n["y"], n["w"]
        if n["kind"] == "internet":
            nodes.append(f'<path d="M{x + 22} {y + 46}a14 14 0 0 1-2-27 18 18 0 0 1 34-4 15 15 0 0 1 20 13 11 11 0 0 1-4 18z" transform="translate(-2 0)" fill="#e8f0fe" stroke="{BLUE}" stroke-width="1.6"/>'
                         + _txt(x + w / 2, y + 36, "인터넷", 13, BLUE, "700"))
        elif n["kind"] == "lb":
            nodes.append(_icon("lb", x, y, n["acc"]) + _txt(x + ICON + 10, y + 22, n["label"], 13, INK, "700", "start", w - ICON - 14)
                         + _txt(x + ICON + 10, y + 39, n["lines"][0], 11, MUTED, "400", "start", w - ICON - 14))
        elif n["kind"] == "nat":
            ix = x + (w - ICON) / 2
            nodes.append(_icon("nat", ix, y + 4, n["acc"]) + _txt(x + w / 2, y + 70, n["label"], 12.5, INK, "700", "middle", w - 8)
                         + "".join(_txt(x + w / 2, y + 85 + i * 14, s, 11, MUTED, "400", "middle", w - 8) for i, s in enumerate(n["lines"])))
        else:
            ix, iy = x + (w - ICON) / 2, y + 4
            op = .4 if n["stopped"] else 1
            if n.get("tag"):
                nodes.append(f'<rect x="{ix - 3:.1f}" y="{iy - 3}" width="{ICON + 6}" height="{ICON + 6}" rx="7" fill="none" stroke="{n["tag"][1]}" stroke-width="2.6"/>')
            nodes.append(_icon(n["kind"], ix, iy, n["acc"], op)
                         + f'<circle cx="{ix + ICON - 2:.1f}" cy="{iy + 2}" r="6.5" fill="{STATE[n["state"]]}" stroke="#fff" stroke-width="1.6"/>'
                         + _txt(x + w / 2, y + 70, n["label"], 12.5, INK if not n["stopped"] else MUTED, "700", "middle", w - 6)
                         + _txt(x + w / 2, y + 84, n["lines"][0], 10.5, MUTED, "400", "middle", w - 6))
            row = y + 84
            if n.get("pubslot"):
                row += LINE_H
                if n.get("public_ip"):
                    nodes.append(_txt(x + w / 2, row, f"공인 {n['public_ip']}", 10.5, BLUE, "700", "middle", w - 6))
            if n.get("warnslot"):
                row += LINE_H
                if n.get("badge"):
                    nodes.append(_txt(x + w / 2, row, n["badge"], 10.5, STATE[n["state"]], "700", "middle", w - 6))

    fy = sc["footer_y"]
    legend = [f'<rect x="{PAD}" y="{fy + 10}" width="{W - 2 * PAD}" height="40" fill="#fff" stroke="#c7c7c7" stroke-width="1"/>']
    lx = PAD + 14
    for state, lab in (("ok", "백업 7일 이내"), ("warn", "90일 이내"), ("bad", "90일 초과·없음")):
        legend.append(f'<circle cx="{lx + 6}" cy="{fy + 30}" r="6" fill="{STATE[state]}"/>' + _txt(lx + 18, fy + 34, lab, 12, SOFT, "400", "start"))
        lx += 30 + tw(lab, 12)
    lx += 16
    for col, dash, lab in ((BLUE, "", "로드밸런서·인터넷 (리스너 / 타깃 그룹:포트)"), (ACGC, "", "ACG 허용 포트"), ("#8a8a8a", ' stroke-dasharray="6 4"', "추정 흐름")):
        legend.append(f'<path d="M{lx} {fy + 30} h28" stroke="{col}" stroke-width="1.8"{dash}/>' + _txt(lx + 36, fy + 34, lab, 12, SOFT, "400", "start"))
        lx += 52 + tw(lab, 12)
    foot = _txt(PAD, fy + 2, sc["footer"], 12.5, INK, "700", "start")
    H = fy + 66

    def mk(i, c):
        return f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
    defs = ('<defs><pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse"><path d="M20 0H0V20" fill="none" stroke="#e4e4e4" stroke-width=".7"/></pattern>'
            + "".join(mk("m" + c[1:], c) for c in sorted(used)) + "</defs>")
    head = (f'<rect width="{W}" height="{H}" fill="#ffffff"/><rect width="{W}" height="{H}" fill="url(#grid)"/>'
            + _txt(PAD, 40, sc["title"], 24, INK, "700", "start") + _txt(PAD, 64, sc["subtitle"], 12.5, MUTED, "400", "start"))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}">'
            + defs + head + "".join(out) + "".join(arrows) + "".join(nodes) + foot + "".join(legend) + "</svg>")


# ---------------------------------------------------------------- .drawio (mxGraph XML)
RES = {"server": "mxgraph.aws4.ec2", "db": "mxgraph.aws4.rds", "lb": "mxgraph.aws4.elastic_load_balancing", "nat": "mxgraph.aws4.nat_gateway"}


def _q(s):
    return escape(str(s), {'"': "&quot;"})


def _html(s):
    """text for a draw.io html=1 label: escaped for HTML first, then for the XML attribute"""
    return _q(escape(str(s)))


def _font(color, text, bold=False):
    inner = f"&lt;b&gt;{_html(text)}&lt;/b&gt;" if bold else _html(text)
    return f"&lt;font color=&quot;{color}&quot;&gt;{inner}&lt;/font&gt;"


def to_drawio(inv, name):
    sc = layout(inv, name)
    _seq = iter(range(1, 10**6))
    abs_of = {g["id"]: g for g in sc["groups"]}
    cells = []

    def rel(parent, x, y):
        p = abs_of.get(parent)
        return (x - p["x"], y - p["y"]) if p else (x, y)

    def cell(i, value, style, parent, x, y, w, h):
        rx, ry = rel(parent, x, y)
        cells.append(f'<mxCell id="{i}" value="{value}" style="{style}" vertex="1" parent="{parent or "1"}">'
                     f'<mxGeometry x="{rx:.0f}" y="{ry:.0f}" width="{w:.0f}" height="{h:.0f}" as="geometry"/></mxCell>')

    cell("title", _html(sc["title"]), "text;html=1;align=left;verticalAlign=middle;fontSize=22;fontStyle=1;", None, PAD, 14, 900, 34)
    cell("sub", _html(sc["subtitle"]), "text;html=1;align=left;verticalAlign=middle;fontSize=11;fontColor=#666666;", None, PAD, 50, 1100, 22)
    for g in sc["groups"]:
        if g["kind"] == "vpc":
            style = f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor={g['acc']};strokeWidth=2;verticalAlign=top;align=left;spacingLeft=44;spacingTop=6;fontSize=15;fontStyle=1;container=1;collapsible=0;recursiveResize=0;"
            val = _html(g["label"]) + "&#160;&#160;" + _font("#666666", g["sub"])
        else:
            style = f"rounded=0;whiteSpace=wrap;html=1;fillColor={g['fill']};strokeColor={g['acc']};dashed=1;dashPattern=6 4;verticalAlign=top;align=left;spacingLeft=10;spacingTop=2;fontSize=13;fontStyle=1;fontColor={g['acc']};container=1;collapsible=0;recursiveResize=0;"
            val = _html(g["label"]) + ("&#160;&#160;" + _font(AMBER if g.get("warn") else "#666666", g["sub"], bool(g.get("warn"))) if g.get("sub") else "")
        cell(g["id"], val, style, g["parent"], g["x"], g["y"], g["w"], g["h"])
    for n in sc["nodes"]:
        x, y, w = n["x"], n["y"], n["w"]
        if n["kind"] == "internet":
            cell(n["id"], _html("인터넷"), f"ellipse;shape=cloud;whiteSpace=wrap;html=1;fillColor=#e8f0fe;strokeColor={BLUE};fontColor={BLUE};fontStyle=1;", n["parent"], x, y, 90, 56)
            continue
        base = f"sketch=0;outlineConnect=0;gradientColor=none;fillColor={n['acc']};strokeColor=#ffffff;dashed=0;aspect=fixed;html=1;fontSize=11;fontColor=#222222;shape=mxgraph.aws4.resourceIcon;resIcon={RES[n['kind']]};"
        if n["kind"] == "lb":
            val = "&lt;b&gt;" + _html(n["label"]) + "&lt;/b&gt;&lt;br&gt;" + _font("#666666", n["lines"][0])
            cell(n["id"], val, base + "verticalLabelPosition=middle;labelPosition=right;align=left;verticalAlign=middle;spacingLeft=6;", n["parent"], x, y, ICON, ICON)
        else:
            parts = ["&lt;b&gt;" + _html(n["label"]) + "&lt;/b&gt;"] + [_font("#666666", s) for s in n["lines"]]
            if n["kind"] != "nat":
                if n.get("public_ip"):
                    parts.append(_font(BLUE, "공인 " + n["public_ip"], True))
                if n.get("badge"):
                    parts.append(_font(STATE[n["state"]], n["badge"], True))
            cell(n["id"], "&lt;br&gt;".join(parts), base + "verticalLabelPosition=bottom;verticalAlign=top;align=center;" + ("opacity=40;" if n.get("stopped") else ""),
                 n["parent"], x + (w - ICON) / 2, y + 4, ICON, ICON)
    for note in sc["notes"]:
        cell(f"note{next(_seq)}", _html(note["text"]), f"text;html=1;align=left;verticalAlign=middle;fontSize={note['size']};fontColor={note['color']};{'fontStyle=1;' if note.get('bold') else ''}",
             None, note["x"], note["y"] - 14, 500, 20)
    cell("footer", _html(sc["footer"]), "text;html=1;align=left;verticalAlign=middle;fontSize=11;fontStyle=1;", None, PAD, sc["footer_y"] - 10, 1100, 22)
    for i, e in enumerate(sc["edges"], 1):
        col = e.get("color") or EDGE_COLOR[e["kind"]]
        src, dst = e["src"], e["dst"]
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
        style = (f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=block;endFill=1;strokeWidth=1.8;strokeColor={col};fontSize=11;fontStyle=1;fontColor={col};labelBackgroundColor=#ffffff;"
                 + ("dashed=1;" if e["kind"] == "flow" else "") + ex + ey)
        cells.append(f'<mxCell id="e{i}" value="{_html(e["label"] or "")}" style="{style}" edge="1" parent="1" source="{src[1]}" target="{dst[1]}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<mxfile host="app.diagrams.net"><diagram name="{_q(name)} 아키텍처" id="arch"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="0" pageScale="1" pageWidth="{W}" pageHeight="{sc["H"]}" math="0" shadow="0">'
            '<root><mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")
