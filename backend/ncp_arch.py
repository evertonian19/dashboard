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
NW, NH, PUB_H, ICON = 150, 128, 14, 48         # min server cell width / height (+PUB_H public IP line, +TAG_H target line), icon size
GAPX, GAPY, GPAD, HEAD = 16, 16, 16, 40
LB_H, GUT = 48, 56
EXT_H = 104
TG_H, CHIP_H, TAG_H, LBCARD_H = 40, 24, 14, 176   # target-group box height, listener chip height, tag line, LB card height
MAX_NODES = 24
FONT = "Helvetica, Arial, Pretendard, 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"
INK, MUTED, SOFT, BLUE = "#212121", "#6b7780", "#4a5560", "#1a73e8"
ICON_C, EDGE_C, BOX_C, BOX_BG = "#455a64", "#78909c", "#9aa5ad", "#fafbfc"   # one icon colour, one line grey, group border / fill
T_TITLE, T_NAME, T_SUB = 14, 12, 11                                           # three text sizes (+ page title 24, VPC 16)
STATE = {"ok": "#1e8e3e", "warn": "#e37400", "bad": "#d93025"}

# key: (title, description, fill, accent)
TIERS = {"dmz": ("DMZ", "인터넷 직접 노출", BOX_BG, BOX_C),
         "web": ("WEB · Gateway", "요청을 가장 먼저 받는 앞단", BOX_BG, BOX_C),
         "app": ("APP · WAS", "업무 로직 처리", BOX_BG, BOX_C),
         "db": ("DB", "데이터 저장", BOX_BG, BOX_C),
         "mgt": ("관리 · 운영", "접속·모니터링·배치", BOX_BG, BOX_C),
         "etc": ("기타", "", BOX_BG, BOX_C)}
WORDS = [("dmz", {"dmz"}), ("db", {"db", "rds", "mysql", "mariadb", "pg", "oracle", "mssql", "mongo", "redis", "cache"}),
         ("mgt", {"mgt", "mgmt", "bastion", "ops", "apm", "monitor", "mon", "admin"}),
         ("web", {"web", "front", "proxy", "filter", "nginx", "waf"}), ("app", {"ap", "app", "was", "api", "biz", "tomcat"})]
VPN_TYPES = ("SSLVPN", "IPSECVPN", "VPNGW", "VPN")
EXT_ACCENT = BOX_C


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


def lb_columns(lb):
    """One column per target group a listener points at: [{name, g (group dict or None), lis [listeners]}]."""
    gmap = {g["name"]: g for g in lb.get("groups", [])}
    cols, seen = [], {}

    def col(key):
        if key not in seen:
            seen[key] = {"name": key, "g": gmap.get(key) if key else None, "lis": []}
            cols.append(seen[key])
        return seen[key]
    for li in lb.get("listeners", []):
        names = li.get("tgs") or []
        col(names[0] if names else None)["lis"].append(li)
        for extra in names[1:]:
            col(extra)
    for g in lb.get("groups", []):
        col(g["name"])
    return cols


def flow_lines(lbs, servers):
    """Plain-language access paths: who -> LB [listeners] -> target group -> servers."""
    out = []
    for lb in lbs:
        src = "인터넷" if lb["network"] == "PUBLIC" else "앞 계층"
        for c in lb_columns(lb):
            lis = " / ".join(f"{li['proto']} {li['port']}" for li in c["lis"]) or "리스너 정보 없음"
            g = c["g"]
            if not g:
                out.append(f"{src} → {lb['name']} [{lis}] → 대상 그룹 없음")
                continue
            names = [servers[sn]["name"] for sn in g["targets"] if sn in servers]
            tgt = (", ".join(names[:3]) + (f" 외 {len(names) - 3}대" if len(names) > 3 else "")) if names else "대상 서버 없음"
            out.append(f"{src} → {lb['name']} [{lis}] → {g['name']} → {tgt}")
    return [f"{i}) {t_}" for i, t_ in enumerate(out, 1)]


def band_of(items):
    return {"pub": False, "tag": False, "nh": NH}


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
    groups, nodes, edges, notes, memos = [], [], [], [], []
    ids = {"g": 0, "n": 0}

    def gid():
        ids["g"] += 1
        return f"g{ids['g']}"

    def nid():
        ids["n"] += 1
        return f"n{ids['n']}"

    def edge(src, dst, kind, x1, y1, x2, y2, label=None, mid=None, color=None):
        edges.append({"src": src, "dst": dst, "kind": kind, "label": label, "color": color, "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                      "mid": (y1 + y2) / 2 if mid is None else mid})

    def server_node(parent, x, y, w, s, band, acc, icon, tagged):
        label, state = age(s["last_backup"] if (s["snapshots"] or s["images"]) else None)
        run = s["status"] in ("RUN", "")
        spec = f"{int(s['cpu'] or 0)}vCPU · {int(s['mem_gb'] or 0)}GB · {int(disk.get(s['no'], 0))}GB"
        node = {"id": nid(), "parent": parent, "kind": icon, "x": x, "y": y, "w": w, "h": band["nh"],
                "label": s["name"] + ("" if run else " (중지)"), "lines": [spec, s["private_ip"] or "-"], "badge": label, "state": state,
                "stopped": not run, "public_ip": s["public_ip"], "acc": acc, "pubslot": band["pub"], "tag": tagged.get(s["no"])}
        nodes.append(node)
        return node

    any_pub = any(s["public_ip"] for s in inv["servers"])
    any_tag = any(g_["targets"] for lb_ in inv["lbs"] for g_ in lb_.get("groups", []))

    def band_for(items, tagged):
        """Every server cell in the picture has the same height: the optional lines are reserved once, for all."""
        return {"pub": any_pub, "tag": any_tag, "nh": NH + (PUB_H if any_pub else 0) + (TAG_H if any_tag else 0)}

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
        tgcol, tagged, ci = {}, {}, 0
        for lb in lbs:
            for g_ in lb.get("groups", []):
                tgcol[(lb["no"], g_["name"])] = BLUE
                ci += 1
                for sn in g_["targets"]:
                    tagged.setdefault(sn, (g_["name"], tgcol[(lb["no"], g_["name"])]))
        above = {}
        for lb in lbs:
            hit = [k for k in chain if k in reach[lb["no"]]]
            above.setdefault(hit[0] if hit else None, []).append(lb)

        vg = {"id": gid(), "parent": None, "kind": "vpc", "x": PAD, "y": y, "w": W - 2 * PAD, "h": 0,
              "label": vpc["name"] or "VPC", "sub": " · ".join(x for x in ("VPC", vpc["cidr"], f"서버 {len(mine)}대", f"로드밸런서 {len(lbs)}개") if x),
              "acc": EDGE_C, "fill": "#ffffff"}
        groups.append(vg)
        top = y
        cur = top + 64
        seq = []
        if any(lb["network"] == "PUBLIC" for lb in lbs):
            seq.append(("internet", None))
        if above.get(None):
            seq.append(("lbs", above[None]))
        for k in chain:
            if above.get(k):
                seq.append(("lbs", above[k]))
            seq.append(("tier", k))

        flow = flow_lines(lbs, servers)
        if flow:
            lines_ = flow[:4] + ([f"… 외 {len(flow) - 4}건 (LB 카드 참고)"] if len(flow) > 4 else [])
            first_internet = bool(seq) and seq[0][0] == "internet"
            mw = (CX - 45 - BX - 12) if first_internet else BW
            mh = 16 * (len(lines_) + 1) + 16
            memos.append({"x": BX, "y": top + 56, "w": mw, "h": mh, "lines": lines_, "parent": vg["id"]})
            if not first_internet:
                cur = top + 56 + mh + 24

        prev = None
        for kind, arg in seq:
            if kind == "internet":
                i = nid()
                nodes.append({"id": i, "parent": vg["id"], "kind": "internet", "x": CX - 45, "y": cur, "w": 90, "h": 56, "label": "인터넷", "lines": [], "acc": BLUE})
                prev = {"kind": "internet", "ref": ("n", i), "bottom": cur + 56}
                cur += 56 + GUT
            elif kind == "lbs":
                n = len(arg)
                _, cw0 = grid()
                avail = (BW - (n - 1) * 24) / n
                maxcols = max(1, int((avail - 16) // (cw0 + 16)))
                plans = [(lb, lb_columns(lb)) for lb in arg]
                plans = [(lb, cols_[:maxcols], len(cols_) - maxcols) for lb, cols_ in plans]
                widths = [max(256, max(len(sh), 1) * (cw0 + 16) + 16) for _, sh, _ in plans]
                x0 = CX - (sum(widths) + (n - 1) * 24) / 2
                card_h = LBCARD_H if any(sh for _, sh, _ in plans) else 72
                cards, tgs_of, lx = {}, {}, x0
                for (lb, shown, hidden), lw in zip(plans, widths):
                    cg = {"id": gid(), "parent": vg["id"], "kind": "lbcard", "x": lx, "y": cur, "w": lw, "h": card_h, "label": "", "acc": BOX_C, "fill": "#ffffff"}
                    groups.append(cg)
                    nodes.append({"id": nid(), "parent": cg["id"], "kind": "lb", "x": lx + 16, "y": cur + 8, "w": lw - 32, "h": ICON, "label": lb["name"],
                                  "lines": [("공인" if lb["network"] == "PUBLIC" else "사설") + f" · {lb['type'].replace('_', ' ').title()}", ", ".join(lb["ips"]) or lb.get("domain") or ""], "acc": ICON_C})
                    tl = []
                    for j, c in enumerate(shown):
                        cx0, g_ = lx + 16 + j * (cw0 + 16), c["g"]
                        col = BLUE if c["name"] else "#c5221f"
                        tid, ty = nid(), cur + 120
                        l2 = (f"{g_['protocol']}:{g_['port']} · {len(g_['targets'])}대" if g_ else ("대상 그룹 정보 없음" if c["name"] else "리스너에 연결된 그룹 없음"))
                        nodes.append({"id": tid, "parent": cg["id"], "kind": "tg", "x": cx0, "y": ty, "w": cw0, "h": TG_H, "label": c["name"] or "대상 그룹 없음",
                                      "lines": [l2], "acc": col, "missing": not c["name"]})
                        chips = c["lis"][:2]
                        for q, li in enumerate(chips):
                            lab = f"{li['proto']} {li['port']}"
                            cwid = (cw0 - 8) / 2 if len(chips) == 2 else min(cw0 - 16, tw(lab, T_SUB) + 24)
                            chx = cx0 + q * (cwid + 8) if len(chips) == 2 else cx0 + (cw0 - cwid) / 2
                            chid, chy = nid(), cur + 72
                            nodes.append({"id": chid, "parent": cg["id"], "kind": "listener", "x": chx, "y": chy, "w": cwid, "h": CHIP_H, "label": lab, "lines": [],
                                          "acc": col, "solid": bool(li["proto"] == "HTTPS" and li.get("cert"))})
                            edge(("n", chid), ("n", tid), "lis", chx + cwid / 2, chy + CHIP_H, cx0 + cw0 / 2, ty, color=col, mid=chy + CHIP_H + 12)
                        tl.append({"id": tid, "cx": cx0 + cw0 / 2, "bottom": ty + TG_H, "g": g_, "name": c["name"], "col": col})
                    if hidden > 0:
                        notes.append({"x": lx + 16, "y": cur + card_h - 4, "text": f"+ 대상 그룹 {hidden}개 더 있어요 (로드밸런서 탭)", "size": T_SUB, "color": MUTED})
                    cards[lb["no"]], tgs_of[lb["no"]] = {"ref": ("g", cg["id"]), "cx": lx + lw / 2}, tl
                    lx += lw + 24
                if prev and prev["kind"] == "internet":
                    for lb in arg:
                        if lb["network"] == "PUBLIC":
                            edge(prev["ref"], cards[lb["no"]]["ref"], "internet", CX, prev["bottom"], cards[lb["no"]]["cx"], cur - 2, mid=prev["bottom"] + GUT / 2)
                elif prev and prev["kind"] == "tier":
                    for lb in arg:
                        c_ = cards[lb["no"]]["cx"]
                        edge(prev["ref"], cards[lb["no"]]["ref"], "flow", c_, prev["bottom"], c_, cur - 2)
                prev = {"kind": "lbs", "bottom": cur + card_h, "cards": cards, "tgs": tgs_of, "lbs": arg}
                cur += card_h + GUT
            else:
                k = arg
                items = tiers[k][:MAX_NODES]
                title, desc, bg, acc = TIERS[k]
                cols, cw = grid()
                band = band_for(items, tagged)
                nh = band["nh"]
                more = len(tiers[k]) > MAX_NODES
                h = HEAD + ceil(len(items) / cols) * (nh + GAPY) - GAPY + GPAD + (22 if more else 0)
                g = {"id": gid(), "parent": vg["id"], "kind": "tier", "x": BX, "y": cur, "w": BW, "h": h,
                     "label": f"{title}  ({len(tiers[k])}대)", "sub": desc, "acc": acc, "fill": bg}
                groups.append(g)
                placed = {}
                for i, s in enumerate(items):
                    placed[s["no"]] = server_node(g["id"], BX + GPAD + (i % cols) * (cw + GAPX), cur + HEAD + (i // cols) * (nh + GAPY), cw, s, band, acc, "db" if k == "db" else "server", tagged)
                if prev and prev["kind"] == "internet":
                    edge(prev["ref"], ("g", g["id"]), "internet", CX, prev["bottom"], CX, cur - 2)
                elif prev and prev["kind"] == "tier":
                    edge(prev["ref"], ("g", g["id"]), "flow", CX, prev["bottom"], CX, cur - 2)
                elif prev and prev["kind"] == "lbs":
                    drawn = 0
                    for lb in prev["lbs"]:
                        covered = False
                        for ti, tg in enumerate(prev["tgs"].get(lb["no"], [])):
                            tgt = [placed[sn] for sn in (tg["g"]["targets"] if tg["g"] else []) if sn in placed]
                            if not tgt:
                                continue
                            covered = True
                            drawn += 1
                            y1, y2 = tg["bottom"], cur - 2
                            if len(tgt) > 8:
                                edge(("n", tg["id"]), ("g", g["id"]), "tg", tg["cx"], y1, tg["cx"], y2, label=f"{tg['name']} → {len(tgt)}대", color=tg["col"])
                            else:
                                seen_x = set()
                                for nd in tgt:
                                    x2 = nd["x"] + nd["w"] / 2
                                    if x2 not in seen_x:
                                        seen_x.add(x2)
                                        edge(("n", tg["id"]), ("g", g["id"]), "tg", tg["cx"], y1, x2, y2, color=tg["col"], mid=(y1 + y2) / 2 + (ti % 3 - 1) * 8)
                        ports = reach[lb["no"]].get(k)
                        if ports and not covered:
                            c_ = prev["cards"][lb["no"]]
                            edge(c_["ref"], ("g", g["id"]), "lb", c_["cx"], prev["bottom"], c_["cx"], cur - 2, label=ports_txt(ports))
                            drawn += 1
                    if not drawn:
                        for lb in prev["lbs"]:
                            c_ = prev["cards"][lb["no"]]
                            edge(c_["ref"], ("g", g["id"]), "flow", c_["cx"], prev["bottom"], c_["cx"], cur - 2)
                if more:
                    notes.append({"x": BX + GPAD, "y": cur + h - 8, "text": f"+ {len(tiers[k]) - MAX_NODES}대 더 있어요 (서버 탭에서 확인)", "size": 12, "color": MUTED})
                prev = {"kind": "tier", "ref": ("g", g["id"]), "bottom": cur + h}
                cur += h + GUT
        if not seq:
            notes.append({"x": BX + 6, "y": cur + 16, "text": "이 VPC에는 요청 경로(WEB·APP·DB)에 속한 서버가 없어요", "size": 13, "color": MUTED})
            cur += 40
        else:
            cur += 8 - GUT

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
            cur += 24
            notes.append({"x": BX, "y": cur + 12, "text": "요청 경로 밖", "size": T_NAME, "color": MUTED, "rule": True, "bold": True})
            cur += 32
        for k, all_items in strips:
            items = all_items[:MAX_NODES]
            title, desc, bg, acc = TIERS[k]
            cols, cw = grid()
            band = band_for(items, tagged)
            nh = band["nh"]
            more = len(all_items) > MAX_NODES
            h = HEAD + ceil(len(items) / cols) * (nh + GAPY) - GAPY + GPAD + (22 if more else 0)
            g = {"id": gid(), "parent": vg["id"], "kind": "tier", "x": BX, "y": cur, "w": BW, "h": h, "label": f"{title}  ({len(all_items)}대)", "sub": desc, "acc": acc, "fill": bg}
            groups.append(g)
            for i, s in enumerate(items):
                server_node(g["id"], BX + GPAD + (i % cols) * (cw + GAPX), cur + HEAD + (i // cols) * (nh + GAPY), cw, s, band, acc, "server", tagged)
            if more:
                notes.append({"x": BX + GPAD, "y": cur + h - 8, "text": f"+ {len(all_items) - MAX_NODES}대 더 있어요 (서버 탭에서 확인)", "size": 12, "color": MUTED})
            cur += h + 24
        if ext:
            cols, cw = grid()
            h = HEAD + ceil(len(ext) / cols) * (EXT_H + GAPY) - GAPY + GPAD
            g = {"id": gid(), "parent": vg["id"], "kind": "tier", "x": BX, "y": cur, "w": BW, "h": h, "label": "외부 연결", "sub": "NAT · VPN", "acc": EXT_ACCENT, "fill": BOX_BG}
            groups.append(g)
            for i, (n, d) in enumerate(ext):
                nodes.append({"id": nid(), "parent": g["id"], "kind": "nat", "x": BX + GPAD + (i % cols) * (cw + GAPX), "y": cur + HEAD + (i // cols) * (EXT_H + GAPY),
                              "w": cw, "h": EXT_H, "label": n, "lines": [d], "acc": EXT_ACCENT})
            cur += h + 24
        vg["h"] = cur + 8 - top
        y = vg["y"] + vg["h"] + 32

    tot = sum(s["size_gb"] or 0 for s in inv["storages"])
    footer = (f"서버 {len(inv['servers'])}대 · 블록 스토리지 {len(inv['storages'])}개 {tot / 1024:.1f}TB · 스냅샷 {len(inv['snapshots'])}개 · "
              f"서버 이미지 {len(inv['images'])}개 · 로드밸런서 {len(inv['lbs'])}개 · 공인 IP {len(inv['publicips'])}개")
    return {"title": f"{name} 클라우드 아키텍처",
            "subtitle": f"NAVER Cloud Platform · 공공 · {inv['collected_at'][:16].replace('T', ' ')} 수집 · 위에서 아래로 요청이 흐릅니다 (인터넷 → 로드밸런서 → WEB → APP → DB)",
            "groups": groups, "nodes": nodes, "edges": edges, "notes": notes, "memos": memos, "footer": footer, "footer_y": y + 4, "H": y + 84}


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
    return (f'<g opacity="{opacity}"><rect x="{x}" y="{y}" width="{ICON}" height="{ICON}" rx="4" fill="{color}"/>'
            f'<g transform="translate({x} {y})">{GLYPHS[kind]}</g></g>')


def _txt(x, y, s, size=12, color=INK, weight="400", anchor="middle", maxw=None):
    s = fit(s, size, maxw) if maxw else s
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'


def draw(inv, name):
    sc = layout(inv, name)
    out = []
    for g in sc["groups"]:            # parents come first
        if g["kind"] == "vpc":
            out.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" fill="#fff" stroke="{g["acc"]}" stroke-width="1.5"/>'
                       f'<rect x="{g["x"]}" y="{g["y"]}" width="32" height="32" fill="{ICON_C}"/>'
                       f'<path d="M9 22a5.5 5.5 0 0 1 1-10.5 7.5 7.5 0 0 1 14 2 4.5 4.5 0 0 1 0 8.5z" transform="translate({g["x"]} {g["y"] + 1})" fill="none" stroke="#fff" stroke-width="1.8"/>'
                       + _txt(g["x"] + 44, g["y"] + 21, g["label"], 16, INK, "700", "start")
                       + _txt(g["x"] + 52 + tw(g["label"], 16), g["y"] + 21, g["sub"], T_SUB, MUTED, "400", "start"))
        elif g["kind"] == "lbcard":
            out.append(f'<rect x="{g["x"]:.1f}" y="{g["y"]}" width="{g["w"]:.1f}" height="{g["h"]}" fill="#fff" stroke="{BOX_C}" stroke-width="1"/>')
        else:
            out.append(f'<rect x="{g["x"]}" y="{g["y"]}" width="{g["w"]}" height="{g["h"]}" fill="{g["fill"]}" stroke="{g["acc"]}" stroke-width="1" stroke-dasharray="6 4"/>'
                       + _txt(g["x"] + 16, g["y"] + 24, g["label"], T_TITLE, INK, "700", "start")
                       + (_txt(g["x"] + g["w"] - 16, g["y"] + 24, g["sub"], T_SUB, MUTED, "400", "end") if g.get("sub") else ""))
    for m in sc["memos"]:
        x, y, w, h_ = m["x"], m["y"], m["w"], m["h"]
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h_}" fill="#f5f6f7" stroke="#c5ccd1" stroke-width="1"/>'
                   + _txt(x + 16, y + 24, "접속 흐름 (API 확인)", T_SUB, MUTED, "700", "start")
                   + "".join(_txt(x + 16, y + 44 + i * 16, ln, T_SUB, INK, "400", "start", w - 32) for i, ln in enumerate(m["lines"])))
    for n in sc["notes"]:
        if n.get("rule"):
            out.append(f'<path d="M{n["x"] + tw(n["text"], n["size"]) + 12} {n["y"] - 4} H{BX + BW}" stroke="#d5dadd" stroke-width="1"/>')
        out.append(_txt(n["x"], n["y"], n["text"], n["size"], n["color"], "700" if n.get("bold") else "400", "start"))
    arrows, used = [], {EDGE_C, BLUE}
    for e in sc["edges"]:
        col = e.get("color") or {"lb": BLUE, "flow": EDGE_C, "internet": BLUE}[e["kind"]]
        used.add(col)
        dash = ' stroke-dasharray="6 4"' if e["kind"] == "flow" else ""
        d = f'M{e["x1"]:.1f} {e["y1"]:.1f} V{e["y2"]:.1f}' if abs(e["x1"] - e["x2"]) < 1 else f'M{e["x1"]:.1f} {e["y1"]:.1f} V{e["mid"]:.1f} H{e["x2"]:.1f} V{e["y2"]:.1f}'
        arrows.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="1.5"{dash} marker-end="url(#m{col[1:]})"/>')
        if e["label"]:
            lw, ly = tw(e["label"], T_SUB) + 12, (e["y1"] + e["y2"]) / 2
            arrows.append(f'<rect x="{e["x2"] + 8:.1f}" y="{ly - 9:.1f}" width="{lw:.1f}" height="18" fill="#fff" stroke="#c5ccd1" stroke-width="1"/>'
                          + _txt(e["x2"] + 14, ly + 4, e["label"], T_SUB, INK, "600", "start"))
    nodes = []
    for n in sc["nodes"]:
        x, y, w = n["x"], n["y"], n["w"]
        if n["kind"] == "internet":
            nodes.append(f'<path d="M{x + 20} {y + 46}a14 14 0 0 1-2-27 18 18 0 0 1 34-4 15 15 0 0 1 20 13 11 11 0 0 1-4 18z" fill="#fff" stroke="{BLUE}" stroke-width="1.5"/>'
                         + _txt(x + w / 2 - 2, y + 36, "인터넷", T_NAME, BLUE, "700"))
        elif n["kind"] == "lb":
            tx, tmax = x + ICON + 16, w - ICON - 16
            nodes.append(_icon("lb", x, y, ICON_C) + _txt(tx, y + 18, n["label"], T_NAME, INK, "700", "start", tmax)
                         + _txt(tx, y + 34, n["lines"][0], T_SUB, MUTED, "400", "start", tmax)
                         + _txt(tx, y + 48, n["lines"][1], T_SUB, MUTED, "400", "start", tmax))
        elif n["kind"] == "listener":
            solid = n.get("solid")
            nodes.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{n["h"]}" rx="{n["h"] / 2:.0f}" fill="{n["acc"] if solid else "#fff"}" stroke="{n["acc"]}" stroke-width="1.5"/>'
                         + _txt(x + w / 2, y + 16, n["label"], T_SUB, "#fff" if solid else INK, "600", "middle", w - 8))
        elif n["kind"] == "tg":
            miss = n.get("missing")
            nodes.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{n["h"]}" fill="#fff" stroke="{n["acc"]}" stroke-width="1.5"{" stroke-dasharray=" + chr(34) + "4 3" + chr(34) if miss else ""}/>'
                         + _txt(x + w / 2, y + 17, n["label"], T_NAME, n["acc"] if miss else INK, "700", "middle", w - 16)
                         + _txt(x + w / 2, y + 32, n["lines"][0], T_SUB, MUTED, "400", "middle", w - 16))
        elif n["kind"] == "nat":
            ix = x + (w - ICON) / 2
            nodes.append(_icon("nat", ix, y + 8, ICON_C) + _txt(x + w / 2, y + 76, n["label"], T_NAME, INK, "700", "middle", w - 16)
                         + "".join(_txt(x + w / 2, y + 92 + i * 14, s, T_SUB, MUTED, "400", "middle", w - 16) for i, s in enumerate(n["lines"])))
        else:
            ix, iy = x + (w - ICON) / 2, y + 8
            op = .4 if n["stopped"] else 1
            mx = w - 16
            nodes.append(_icon(n["kind"], ix, iy, ICON_C, op)
                         + f'<circle cx="{ix + ICON:.1f}" cy="{iy}" r="6" fill="{STATE[n["state"]]}" stroke="#fff" stroke-width="2"/>'
                         + _txt(x + w / 2, y + 76, n["label"], T_NAME, INK if not n["stopped"] else MUTED, "700", "middle", mx)
                         + _txt(x + w / 2, y + 90, n["lines"][0], T_SUB, MUTED, "400", "middle", mx)
                         + _txt(x + w / 2, y + 104, n["lines"][1], T_SUB, MUTED, "400", "middle", mx)
                         + _txt(x + w / 2, y + 118, n["badge"], T_SUB, STATE[n["state"]], "700", "middle", mx))
            row = 118 + PUB_H
            if n.get("pubslot"):
                if n.get("public_ip"):
                    nodes.append(_txt(x + w / 2, y + row, f"공인 IP {n['public_ip']}", T_SUB, BLUE, "600", "middle", mx))
                row += PUB_H
            if n.get("tag"):
                nodes.append(_txt(x + w / 2, y + (row if n.get("pubslot") else 118 + PUB_H), f"타깃 · {n['tag'][0]}", T_SUB, BLUE, "600", "middle", mx))

    fy = sc["footer_y"]
    legend = [f'<rect x="{PAD}" y="{fy + 8}" width="{W - 2 * PAD}" height="40" fill="#fff" stroke="#c5ccd1" stroke-width="1"/>']
    lx, ly = PAD + 16, fy + 32
    for state, lab in (("ok", "백업 7일 이내"), ("warn", "90일 이내"), ("bad", "90일 초과·없음")):
        legend.append(f'<circle cx="{lx + 6}" cy="{ly - 4}" r="6" fill="{STATE[state]}"/>' + _txt(lx + 20, ly, lab, T_SUB, SOFT, "400", "start"))
        lx += 36 + tw(lab, T_SUB)
    lx += 16
    for col, dash, lab in ((BLUE, "", "접속 흐름 (API 확인)"), (EDGE_C, ' stroke-dasharray="6 4"', "계층 간 흐름 (이름으로 추정)")):
        legend.append(f'<path d="M{lx} {ly - 4} h32" stroke="{col}" stroke-width="1.5"{dash}/>' + _txt(lx + 40, ly, lab, T_SUB, SOFT, "400", "start"))
        lx += 64 + tw(lab, T_SUB)
    foot = _txt(PAD, fy - 8, sc["footer"], T_SUB, INK, "600", "start")
    H = fy + 72

    def mk(i, c):
        return f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
    defs = ('<defs><pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse"><path d="M20 0H0V20" fill="none" stroke="#eceff1" stroke-width=".7"/></pattern>'
            + "".join(mk("m" + c[1:], c) for c in sorted(used)) + "</defs>")
    head = (f'<rect width="{W}" height="{H}" fill="#ffffff"/><rect width="{W}" height="{H}" fill="url(#grid)"/>'
            + _txt(PAD, 40, sc["title"], 24, INK, "700", "start") + _txt(PAD, 64, sc["subtitle"], T_NAME, MUTED, "400", "start"))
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
            style = f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor={g['acc']};strokeWidth=1.5;verticalAlign=top;align=left;spacingLeft=44;spacingTop=6;fontSize=16;fontStyle=1;container=1;collapsible=0;recursiveResize=0;"
            val = _html(g["label"]) + "&#160;&#160;" + f'&lt;font style=&quot;font-size:11px;font-weight:normal;color:#6b7780&quot;&gt;{_html(g["sub"])}&lt;/font&gt;'
        elif g["kind"] == "lbcard":
            cell(g["id"], "", f"rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor={g['acc']};strokeWidth=1;container=1;collapsible=0;recursiveResize=0;", g["parent"], g["x"], g["y"], g["w"], g["h"])
            continue
        else:
            style = f"rounded=0;whiteSpace=wrap;html=1;fillColor={g['fill']};strokeColor={g['acc']};dashed=1;dashPattern=6 4;verticalAlign=top;align=left;spacingLeft=16;spacingTop=4;fontSize=14;fontStyle=1;fontColor=#212121;container=1;collapsible=0;recursiveResize=0;"
            val = _html(g["label"]) + (f"&#160;&#160;" + f'&lt;font style=&quot;font-size:11px;font-weight:normal;color:#6b7780&quot;&gt;{_html(g["sub"])}&lt;/font&gt;' if g.get("sub") else "")
        cell(g["id"], val, style, g["parent"], g["x"], g["y"], g["w"], g["h"])
    for m in sc["memos"]:
        cell(f"memo{next(_seq)}", "&lt;b&gt;접속 흐름 (API 확인)&lt;/b&gt;&lt;br&gt;" + "&lt;br&gt;".join(_html(ln) for ln in m["lines"]),
             "shape=note;whiteSpace=wrap;html=1;backgroundOutline=1;darkOpacity=0.05;size=0;fillColor=#f5f6f7;strokeColor=#c5ccd1;align=left;verticalAlign=top;spacingLeft=8;fontSize=11;",
             m["parent"], m["x"], m["y"], m["w"], m["h"])
    for n in sc["nodes"]:
        x, y, w = n["x"], n["y"], n["w"]
        if n["kind"] == "listener":
            cell(n["id"], _html(n["label"]), f"rounded=1;arcSize=50;whiteSpace=wrap;html=1;fontSize=10;fontStyle=1;strokeColor={n['acc']};strokeWidth=1.5;"
                 + (f"fillColor={n['acc']};fontColor=#ffffff;" if n.get("solid") else "fillColor=#ffffff;fontColor=#222222;"), n["parent"], x, y, w, n["h"])
            continue
        if n["kind"] == "tg":
            cell(n["id"], "&lt;b&gt;" + _html(n["label"]) + "&lt;/b&gt;&lt;br&gt;" + _html(n["lines"][0]),
                 f"rounded=0;whiteSpace=wrap;html=1;fontSize=10;strokeColor={n['acc']};strokeWidth=2;fillColor=#ffffff;fontColor=#222222;" + ("dashed=1;" if n.get("missing") else ""),
                 n["parent"], x, y, w, n["h"])
            continue
        if n["kind"] == "internet":
            cell(n["id"], _html("인터넷"), f"ellipse;shape=cloud;whiteSpace=wrap;html=1;fillColor=#e8f0fe;strokeColor={BLUE};fontColor={BLUE};fontStyle=1;", n["parent"], x, y, 90, 56)
            continue
        base = f"sketch=0;outlineConnect=0;gradientColor=none;fillColor={ICON_C};strokeColor=#ffffff;dashed=0;aspect=fixed;html=1;fontSize=11;fontColor=#222222;shape=mxgraph.aws4.resourceIcon;resIcon={RES[n['kind']]};"
        if n["kind"] == "lb":
            val = "&lt;b&gt;" + _html(n["label"]) + "&lt;/b&gt;&lt;br&gt;" + "&lt;br&gt;".join(_html(s) for s in n["lines"])
            cell(n["id"], val, base + "verticalLabelPosition=middle;labelPosition=right;align=left;verticalAlign=middle;spacingLeft=6;", n["parent"], x, y, ICON, ICON)
        else:
            parts = ["&lt;b&gt;" + _html(n["label"]) + "&lt;/b&gt;"] + [f'&lt;font color=&quot;#6b7780&quot;&gt;{_html(s)}&lt;/font&gt;' for s in n["lines"]]
            if n["kind"] != "nat":
                parts.append(f'&lt;font color=&quot;{STATE[n["state"]]}&quot;&gt;&lt;b&gt;{_html(n["badge"])}&lt;/b&gt;&lt;/font&gt;')
                if n.get("public_ip"):
                    parts.append(f'&lt;font color=&quot;{BLUE}&quot;&gt;{_html("공인 IP " + n["public_ip"])}&lt;/font&gt;')
                if n.get("tag"):
                    parts.append(f'&lt;font color=&quot;{BLUE}&quot;&gt;&lt;b&gt;{_html("타깃 · " + n["tag"][0])}&lt;/b&gt;&lt;/font&gt;')
            cell(n["id"], "&lt;br&gt;".join(parts), base + "verticalLabelPosition=bottom;verticalAlign=top;align=center;" + ("opacity=40;" if n.get("stopped") else ""),
                 n["parent"], x + (w - ICON) / 2, y + 4, ICON, ICON)
    for note in sc["notes"]:
        cell(f"note{next(_seq)}", _html(note["text"]), f"text;html=1;align=left;verticalAlign=middle;fontSize={note['size']};fontColor={note['color']};{'fontStyle=1;' if note.get('bold') else ''}",
             None, note["x"], note["y"] - 14, 500, 20)
    cell("footer", _html(sc["footer"]), "text;html=1;align=left;verticalAlign=middle;fontSize=11;fontStyle=1;", None, PAD, sc["footer_y"] - 10, 1100, 22)
    for i, e in enumerate(sc["edges"], 1):
        col = e.get("color") or {"lb": BLUE, "flow": EDGE_C, "internet": BLUE}[e["kind"]]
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
        style = (f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=block;endFill=1;strokeWidth=1.5;strokeColor={col};fontSize=11;fontStyle=0;labelBackgroundColor=#ffffff;"
                 + ("dashed=1;" if e["kind"] == "flow" else "") + ex + ey)
        cells.append(f'<mxCell id="e{i}" value="{_html(e["label"] or "")}" style="{style}" edge="1" parent="1" source="{src[1]}" target="{dst[1]}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<mxfile host="app.diagrams.net"><diagram name="{_q(name)} 아키텍처" id="arch"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="0" pageScale="1" pageWidth="{W}" pageHeight="{sc["H"]}" math="0" shadow="0">'
            '<root><mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")
