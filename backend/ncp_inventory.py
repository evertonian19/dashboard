"""Collect one customer's NCP (public sector) configuration, read-only, and normalise it.

Every section is fetched on its own: if one API fails (permission, not subscribed ...)
the others still come back and the error is kept next to the section.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from backend.db import now_iso
from backend.ncp import ncp_get
from backend.ncp_arch import tier_of

PAGE = 100
GB = 1024 ** 3
STALE_DAYS = 7          # 이 기간 안에 만든 스냅샷·서버 이미지가 없으면 점검 경고


def list_all(account, path):
    """All rows of a list API. Some APIs ignore paging, so stop when a page repeats."""
    items, first = [], None
    for page in range(1, 21):
        data = ncp_get(account, path, {"pageNo": page, "pageSize": PAGE})
        body = next(iter(data.values()), {}) if isinstance(data, dict) else {}
        if str(body.get("returnCode", "0")) not in ("0", ""):
            raise RuntimeError(str(body.get("returnMessage") or "조회에 실패했어요")[:120])
        rows = next((v for v in body.values() if isinstance(v, list)), [])
        if not rows or rows[0] == first:
            break
        items += rows
        first = rows[0]
        if len(rows) < PAGE:
            break
    return items


def _c(v):
    """{"code": "RUN", "codeName": ...} -> "RUN"."""
    return (v.get("code") if isinstance(v, dict) else v) or ""


def _gb(n):
    try:
        return round(int(n) / GB, 1)
    except (TypeError, ValueError):
        return None


def _day(s):
    return (s or "")[:10]


def n_vpc(r):
    return {"no": r["vpcNo"], "name": r.get("vpcName"), "cidr": r.get("ipv4CidrBlock"), "status": _c(r.get("vpcStatus"))}


def n_subnet(r):
    return {"no": r["subnetNo"], "vpc": r.get("vpcNo"), "name": r.get("subnetName"), "cidr": r.get("subnet"),
            "zone": r.get("zoneCode"), "type": _c(r.get("subnetType")), "usage": _c(r.get("usageType")), "nacl": r.get("networkAclNo")}


def n_server(r):
    return {"no": r["serverInstanceNo"], "name": r.get("serverName"), "status": _c(r.get("serverInstanceStatus")),
            "zone": r.get("zoneCode"), "cpu": r.get("cpuCount"), "mem_gb": _gb(r.get("memorySize")),
            "spec": r.get("serverSpecCode"), "image": r.get("serverImageProductCode"), "os": (r.get("platformType") or {}).get("codeName"),
            "vpc": r.get("vpcNo"), "subnet": r.get("subnetNo"), "nic_nos": r.get("networkInterfaceNoList") or [],
            "created": _day(r.get("createDate")), "disk": _c(r.get("baseBlockStorageDiskDetailType")), "key": r.get("loginKeyName"),
            "uptime": (r.get("uptime") or "")[:16].replace("T", " "), "protect": bool(r.get("isProtectServerTermination")),
            "hv": _c(r.get("hypervisorType")), "kind": _c(r.get("serverInstanceType")), "product": r.get("serverProductCode"),
            "status_name": r.get("serverInstanceStatusName") or ""}


def n_storage(r):
    return {"no": r["blockStorageInstanceNo"], "name": r.get("blockStorageName"), "server": r.get("serverInstanceNo") or None,
            "size_gb": _gb(r.get("blockStorageSize")), "type": _c(r.get("blockStorageType")),
            "disk": _c(r.get("blockStorageDiskDetailType")), "status": _c(r.get("blockStorageInstanceStatus")),
            "device": r.get("deviceName"), "encrypted": bool(r.get("isEncryptedVolume")), "created": _day(r.get("createDate"))}


def n_snapshot(r):
    return {"no": r["blockStorageSnapshotInstanceNo"], "name": r.get("blockStorageSnapshotName"),
            "storage": r.get("originalBlockStorageInstanceNo"), "size_gb": _gb(r.get("blockStorageSnapshotVolumeSize")),
            "status": _c(r.get("blockStorageSnapshotInstanceStatus")), "type": _c(r.get("snapshotType")),
            "created": r.get("createDate") or "", "desc": r.get("blockStorageSnapshotDescription") or ""}


def n_image(r):
    return {"no": r["memberServerImageInstanceNo"], "name": r.get("memberServerImageName"),
            "server": r.get("originalServerInstanceNo"), "status": _c(r.get("memberServerImageInstanceStatus")),
            "size_gb": _gb(r.get("memberServerImageBlockStorageTotalSize")), "created": r.get("createDate") or ""}


def n_publicip(r):
    return {"no": r["publicIpInstanceNo"], "ip": r.get("publicIp"), "target": r.get("serverInstanceNo") or None,
            "target_name": r.get("serverName") or None, "private_ip": r.get("privateIp") or None, "desc": r.get("publicIpDescription") or ""}


def n_lb(r):
    return {"no": r["loadBalancerInstanceNo"], "name": r.get("loadBalancerName"), "type": _c(r.get("loadBalancerType")),
            "network": _c(r.get("loadBalancerNetworkType")), "ips": r.get("loadBalancerIpList") or [], "domain": r.get("loadBalancerDomain"),
            "vpc": r.get("vpcNo"), "subnets": r.get("subnetNoList") or [], "status": r.get("loadBalancerInstanceStatusName"),
            "desc": r.get("loadBalancerDescription") or ""}


def n_tg(r):
    return {"no": r["targetGroupNo"], "name": r.get("targetGroupName"), "lb": r.get("loadBalancerInstanceNo") or "",
            "protocol": _c(r.get("targetGroupProtocolType")), "port": r.get("targetGroupPort"), "targets": []}


def n_nacl(r):
    return {"no": r["networkAclNo"], "name": r.get("networkAclName"), "vpc": r.get("vpcNo"), "default": bool(r.get("isDefault")), "rules": []}


def n_rtable(r):
    return {"no": r["routeTableNo"], "name": r.get("routeTableName"), "vpc": r.get("vpcNo"), "type": _c(r.get("supportedSubnetType")),
            "default": bool(r.get("isDefault")), "routes": []}


def n_nat(r):
    return {"no": r["natGatewayInstanceNo"], "name": r.get("natGatewayName"), "vpc": r.get("vpcNo"), "subnet": r.get("subnetNo"),
            "ip": r.get("publicIp"), "private_ip": r.get("privateIp"), "status": r.get("natGatewayInstanceStatusName")}


def n_nas(r):
    return {"no": r.get("nasVolumeInstanceNo"), "name": r.get("volumeName"), "size_gb": _gb(r.get("volumeSize")),
            "used_gb": _gb(r.get("volumeUseSize")), "status": _c(r.get("nasVolumeInstanceStatus")), "protocol": _c(r.get("volumeAllotmentProtocolType"))}


def n_nic(r):
    return {"no": r["networkInterfaceNo"], "subnet": r.get("subnetNo"), "ip": r.get("ip"), "instance": r.get("instanceNo") or None,
            "default": bool(r.get("isDefault")), "acgs": r.get("accessControlGroupNoList") or []}


def n_acg(r):
    return {"no": r["accessControlGroupNo"], "name": r.get("accessControlGroupName"), "vpc": r.get("vpcNo"), "default": bool(r.get("isDefault"))}


def n_asg(r):
    return {"no": r.get("autoScalingGroupNo"), "name": r.get("autoScalingGroupName"), "min": r.get("minSize"), "max": r.get("maxSize"),
            "desired": r.get("desiredCapacity")}


def _db(engine, name_key, status_key="cloudDbInstanceStatus"):
    def f(r):
        return {"engine": engine, "name": r.get(name_key) or r.get("cloudDbServiceName"), "status": _c(r.get(status_key)) or r.get("cloudDbInstanceStatusName"),
                "no": str(r.get("cloudDbInstanceNo") or r.get("cloudMysqlInstanceNo") or r.get("cloudPostgresqlInstanceNo") or "")}
    return f


SECTIONS = {
    "vpcs": ("/vpc/v2/getVpcList", n_vpc),
    "subnets": ("/vpc/v2/getSubnetList", n_subnet),
    "servers": ("/vserver/v2/getServerInstanceList", n_server),
    "storages": ("/vserver/v2/getBlockStorageInstanceList", n_storage),
    "snapshots": ("/vserver/v2/getBlockStorageSnapshotInstanceList", n_snapshot),
    "images": ("/vserver/v2/getMemberServerImageInstanceList", n_image),
    "publicips": ("/vserver/v2/getPublicIpInstanceList", n_publicip),
    "lbs": ("/vloadbalancer/v2/getLoadBalancerInstanceList", n_lb),
    "tgroups": ("/vloadbalancer/v2/getTargetGroupList", n_tg),
    "nacls": ("/vpc/v2/getNetworkAclList", n_nacl),
    "rtables": ("/vpc/v2/getRouteTableList", n_rtable),
    "nats": ("/vpc/v2/getNatGatewayInstanceList", n_nat),
    "nas": ("/vnas/v2/getNasVolumeInstanceList", n_nas),
    "nics": ("/vserver/v2/getNetworkInterfaceList", n_nic),
    "acgs": ("/vserver/v2/getAccessControlGroupList", n_acg),
    "asgs": ("/vautoscaling/v2/getAutoScalingGroupList", n_asg),
    "db_mysql": ("/vmysql/v2/getCloudMysqlInstanceList", _db("MySQL", "cloudMysqlServiceName")),
    "db_postgresql": ("/vpostgresql/v2/getCloudPostgresqlInstanceList", _db("PostgreSQL", "cloudPostgresqlServiceName")),
    "db_mssql": ("/vmssql/v2/getCloudMssqlInstanceList", _db("MSSQL", "cloudMssqlServiceName")),
    "db_mongodb": ("/vmongodb/v2/getCloudMongoDbInstanceList", _db("MongoDB", "cloudMongoDbServiceName")),
    "db_cache": ("/vcache/v2/getCloudCacheInstanceList", _db("Cache", "cloudCacheServiceName")),
}


def _fetch(account, key):
    path, norm = SECTIONS[key]
    try:
        return key, [norm(r) for r in list_all(account, path)], None
    except RuntimeError as exc:
        return key, [], str(exc)
    except (KeyError, TypeError, AttributeError):
        return key, [], "응답 형식이 달라 읽지 못했어요"


def _body(account, path, params):
    """One detail call; None when it fails (the section just stays empty)."""
    try:
        data = ncp_get(account, path, params)
        body = next(iter(data.values()), {})
        return body if str(body.get("returnCode", "0")) in ("0", "") else None
    except (RuntimeError, KeyError, TypeError, AttributeError):
        return None


def _rows(body, key):
    return (body or {}).get(key, []) if body else None


def n_rule(r, acl=False):
    out = {"dir": "in" if _c(r.get("accessControlGroupRuleType") or r.get("networkAclRuleType")) == "INBND" else "out",
           "proto": _c(r.get("protocolType")), "ports": r.get("portRange") or "", "cidr": r.get("ipBlock") or "",
           "src_acg": r.get("accessControlGroupSequence") or "", "desc": r.get("accessControlGroupRuleDescription") or r.get("networkAclRuleDescription") or ""}
    if acl:
        out.update(prio=r.get("priority"), action=_c(r.get("ruleAction")))
    return out


def details(account, inv):
    """Per-object detail calls (rules, routes, listeners, targets), 6 at a time. Failures only lower completeness."""
    jobs = []
    for g in inv["tgroups"]:
        jobs.append(("tg", g, "/vloadbalancer/v2/getTargetList", {"targetGroupNo": g["no"]}))
    for a in inv["acgs"]:
        jobs.append(("acg", a, "/vserver/v2/getAccessControlGroupRuleList", {"accessControlGroupNo": a["no"]}))
    for n in inv["nacls"]:
        jobs.append(("nacl", n, "/vpc/v2/getNetworkAclRuleList", {"networkAclNo": n["no"]}))
    for rt in inv["rtables"]:
        jobs.append(("rt", rt, "/vpc/v2/getRouteList", {"routeTableNo": rt["no"], "vpcNo": rt["vpc"]}))
    for lb in inv["lbs"]:
        jobs.append(("lis", lb, "/vloadbalancer/v2/getLoadBalancerListenerList", {"loadBalancerInstanceNo": lb["no"]}))
    with ThreadPoolExecutor(max_workers=6) as pool:
        bodies = list(pool.map(lambda j: _body(account, j[2], j[3]), jobs))
    failed = {}
    listeners = []
    for (kind, obj, _p, _q), body in zip(jobs, bodies):
        key = {"tg": "targetList", "acg": "accessControlGroupRuleList", "nacl": "networkAclRuleList", "rt": "routeList", "lis": "loadBalancerListenerList"}[kind]
        rows = _rows(body, key)
        if rows is None:
            failed[kind] = failed.get(kind, 0) + 1
            rows = []
        if kind == "tg":
            obj["targets"] = [str(t.get("targetNo")) for t in rows if t.get("targetNo")]
        elif kind == "acg":
            obj["rules"] = [n_rule(r) for r in rows]
        elif kind == "nacl":
            obj["rules"] = sorted((n_rule(r, True) for r in rows), key=lambda x: (x["dir"] != "in", x["prio"] or 0))
        elif kind == "rt":
            obj["routes"] = [{"dest": r.get("destinationCidrBlock"), "type": _c(r.get("targetType")), "target": r.get("targetName") or "", "default": bool(r.get("isDefault"))} for r in rows]
        else:
            obj["listeners"] = []
            for r in rows:
                obj["listeners"].append({"no": r.get("loadBalancerListenerNo"), "port": r.get("port"), "proto": _c(r.get("protocolType")),
                                         "cert": bool(r.get("sslCertificateNo")), "tls": _c(r.get("tlsMinVersionType")), "rules": r.get("loadBalancerRuleNoList") or [], "tgs": []})
                listeners.append((obj["listeners"][-1], r.get("loadBalancerListenerNo")))
    # listener -> rule -> target group (the real "front port -> backend group" mapping)
    with ThreadPoolExecutor(max_workers=6) as pool:
        rule_bodies = list(pool.map(lambda x: _body(account, "/vloadbalancer/v2/getLoadBalancerRuleList", {"loadBalancerListenerNo": x[1]}), listeners))
    names = {g["no"]: g for g in inv["tgroups"]}
    for (lis, _no), body in zip(listeners, rule_bodies):
        for rule in _rows(body, "loadBalancerRuleList") or []:
            for act in rule.get("loadBalancerRuleActionList", []):
                for w in (act.get("targetGroupAction") or {}).get("targetGroupWeightList", []):
                    g = names.get(w.get("targetGroupNo"))
                    if g and g["name"] not in lis["tgs"]:
                        lis["tgs"].append(g["name"])
    for kind, label in (("tg", "tgroups"), ("acg", "acg_rules"), ("nacl", "nacl_rules"), ("rt", "routes"), ("lis", "lb_listeners")):
        if failed.get(kind):
            inv["errors"][label] = f"{failed[kind]}건을 읽지 못했어요"


def collect(account):
    """Fetch every section (6 at a time) and return the normalised inventory."""
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda k: _fetch(account, k), SECTIONS))
    inv = {k: rows for k, rows, _ in results}
    inv["errors"] = {k: err for k, _, err in results if err}
    inv["dbs"] = [d for k in ("db_mysql", "db_postgresql", "db_mssql", "db_mongodb", "db_cache") for d in inv.pop(k)]
    details(account, inv)
    link(inv)
    inv["collected_at"] = now_iso()
    inv["checks"] = checks(inv)
    return inv


def link(inv):
    """Attach each server's IPs, ACGs and storages so the screens and the diagram need no joins."""
    for lb in inv["lbs"]:
        lb["groups"] = [g for g in inv["tgroups"] if g["lb"] == lb["no"]]
    pub = {p["target"]: p["ip"] for p in inv["publicips"] if p["target"]}
    nics = {n["no"]: n for n in inv["nics"]}
    acg = {a["no"]: a["name"] for a in inv["acgs"]}
    by_server = {}
    sub_by = {x["no"]: x for x in inv["subnets"]}
    for s in inv["servers"]:
        s["tier"] = tier_of(s, sub_by.get(s["subnet"]))
        mine = [nics[n] for n in s["nic_nos"] if n in nics]
        main = next((n for n in mine if n["default"]), mine[0] if mine else None)
        s["private_ip"] = main["ip"] if main else None
        s["public_ip"] = pub.get(s["no"])
        s["acg"] = sorted({acg.get(a, a) for n in mine for a in n["acgs"]})
        s["storages"] = [st["no"] for st in inv["storages"] if st["server"] == s["no"]]
        by_server[s["no"]] = s
    snaps = {}
    for sn in inv["snapshots"]:
        snaps.setdefault(sn["storage"], []).append(sn)
    imgs = {}
    for im in inv["images"]:
        imgs.setdefault(im["server"], []).append(im)
    for s in inv["servers"]:
        mine = [sn for st in s["storages"] for sn in snaps.get(st, [])]
        s["snapshots"] = len(mine)
        s["images"] = len(imgs.get(s["no"], []))
        newest = max([x["created"] for x in mine + imgs.get(s["no"], [])], default="")
        s["last_backup"] = newest[:10] or None
    for st in inv["storages"]:
        st["snapshots"] = len(snaps.get(st["no"], []))
        st["server_name"] = (by_server.get(st["server"]) or {}).get("name")


SENSITIVE = {22: "SSH", 3389: "RDP", 3306: "MySQL", 1433: "MSSQL", 5432: "PostgreSQL", 1521: "Oracle", 6379: "Redis", 27017: "MongoDB", 23: "Telnet", 21: "FTP", 445: "SMB"}


def port_span(text):
    """'22' -> (22,22), '1-8442' -> (1,8442), '' -> (0,65535)."""
    try:
        lo, _, hi = (text or "").partition("-")
        return (int(lo), int(hi or lo))
    except ValueError:
        return (0, 65535)


def exposure(inv):
    """ACG inbound rules open to the whole internet (0.0.0.0/0) - the first thing an MSP reviews."""
    users = {}
    for s in inv["servers"]:
        for a in s["acg"]:
            users.setdefault(a, []).append(s["name"])
    out = []
    for a in inv["acgs"]:
        a["exposed"] = []
        for r in a.get("rules", []):
            if r["dir"] != "in" or r["cidr"] != "0.0.0.0/0" or r["src_acg"] or r["proto"] not in ("TCP", "UDP"):
                continue   # ICMP(ping) 등 포트가 없는 규칙은 제외
            lo, hi = port_span(r["ports"])
            hits = [f"{p}({n})" for p, n in SENSITIVE.items() if lo <= p <= hi]
            wide = hi - lo >= 1000
            if hits or wide:
                a["exposed"].append({"proto": r["proto"], "ports": r["ports"] or "전체", "hits": hits, "wide": wide, "desc": r["desc"]})
        if a["exposed"] and users.get(a["name"]):
            def one(e):
                full = port_span(e["ports"]) == (1, 65535) or e["ports"] == "전체"
                what = "전체 포트" if full else (", ".join(e["hits"][:3]) if e["hits"] else "넓은 범위")
                return f"{e['proto']} {e['ports']} ({what})"
            ports = "; ".join(one(e) for e in a["exposed"][:3])
            sens = any(e["hits"] for e in a["exposed"])
            out.append({"level": "error" if sens else "warn",
                        "text": f"ACG {a['name']} (서버 {len(users[a['name']])}대: {', '.join(users[a['name']][:3])}{' …' if len(users[a['name']]) > 3 else ''})가 인터넷 전체(0.0.0.0/0)에 열려 있어요 — {ports}"})
    idle = [a["name"] for a in inv["acgs"] if not users.get(a["name"]) and not a.get("default")]
    if idle and len(idle) < len(inv["acgs"]):
        out.append({"level": "info", "text": f"어떤 서버에도 붙지 않은 ACG {len(idle)}개: {', '.join(idle[:4])}{' …' if len(idle) > 4 else ''}"})
    unprot = [s["name"] for s in inv["servers"] if not s["protect"]]
    if unprot:
        out.append({"level": "info", "text": f"서버 삭제 방지가 꺼진 서버 {len(unprot)}대 (실수로 삭제될 수 있어요)"})
    return out


OPTIONAL = {"tgroups", "nacls", "rtables", "acg_rules", "nacl_rules", "routes", "lb_listeners", "nas", "asgs", "db_mysql", "db_postgresql", "db_mssql", "db_mongodb", "db_cache"}   # 안 쓰는 서비스면 실패해도 정상


def checks(inv):
    """Plain-language findings, most important first. Backup = snapshots + server images (no general Backup API in the public sector)."""
    out = []
    limit = (datetime.now() - timedelta(days=STALE_DAYS)).strftime("%Y-%m-%d")
    none = [s["name"] for s in inv["servers"] if not s["snapshots"] and not s["images"]]
    stale = sorted([(s["last_backup"], s["name"]) for s in inv["servers"] if s["last_backup"] and s["last_backup"] < limit])
    if none:
        out.append({"level": "warn", "text": f"스냅샷·서버 이미지가 하나도 없는 서버 {len(none)}대: {', '.join(none[:6])}{' …' if len(none) > 6 else ''}"})
    if stale:
        out.append({"level": "warn", "text": f"마지막 백업(스냅샷·서버 이미지)이 {STALE_DAYS}일보다 오래된 서버 {len(stale)}대 — 가장 오래된 것: {stale[0][1]} ({stale[0][0]})"})
    stopped = [s["name"] for s in inv["servers"] if s["status"] not in ("RUN", "")]
    if stopped:
        out.append({"level": "info", "text": f"실행 중이 아닌 서버 {len(stopped)}대: {', '.join(stopped[:6])}"})
    loose = [st["name"] for st in inv["storages"] if not st["server"]]
    if loose:
        out.append({"level": "warn", "text": f"서버에 연결되지 않은 스토리지 {len(loose)}개: {', '.join(loose[:4])}{' …' if len(loose) > 4 else ''}"})
    known = {st["no"] for st in inv["storages"]}
    orphans = [sn for sn in inv["snapshots"] if sn["storage"] not in known]
    if orphans:
        out.append({"level": "info", "text": f"원본 스토리지가 없는 스냅샷 {len(orphans)}개: {', '.join(o['name'] for o in orphans[:3])}{' …' if len(orphans) > 3 else ''}"})
    out += exposure(inv)
    for k, msg in inv["errors"].items():
        out.append({"level": "info" if k in OPTIONAL else "error", "text": f"{k} 조회 불가: {msg}"})
    order = {"error": 0, "warn": 1, "info": 2}
    return sorted(out, key=lambda c: order[c["level"]])
