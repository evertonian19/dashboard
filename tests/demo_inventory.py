"""Made-up NCP inventory ("샘플병원") for looking at the 고객사 screens and the architecture drawing without
touching a real customer.   python3 tests/demo_inventory.py DATA_DIR   writes a demo account + inventory there.

    DASHBOARD_DATA=/tmp/demo python3 tests/demo_inventory.py /tmp/demo && DASHBOARD_DATA=/tmp/demo PORT=8199 python3 server.py
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def day(ago):
    return (datetime.now() - timedelta(days=ago)).strftime("%Y-%m-%dT%H:%M:%S+0900")


def acg_of(name):
    """one security group per tier, plus one deliberately shared across tiers (rules on it are ambiguous)"""
    return ([["acg-web"]] if name.startswith("web") else [["acg-was"]] if name.startswith(("was", "dev-app")) else
            [["acg-db", "acg-shared"]] if name == "db-02" else [["acg-db"]] if name.startswith("db") else
            [["acg-bastion"]] if name == "bastion-01" else [["acg-dmz"]] if name.startswith("dmz") else [["acg-internal", "acg-shared"]])[0]


def build():
    sys.path.insert(0, ROOT)
    vpcs = [{"no": "v1", "name": "prod-vpc", "cidr": "10.10.0.0/16", "status": "RUN"},
            {"no": "v2", "name": "dev-vpc", "cidr": "10.20.0.0/16", "status": "RUN"}]
    sub = lambda no, vpc, name, cidr, typ: {"no": no, "vpc": vpc, "name": name, "cidr": cidr, "zone": "KR-1", "type": typ, "usage": "GEN", "nacl": "n1"}
    subnets = [sub("s1", "v1", "sbn-lb-pub", "10.10.0.0/24", "PUBLIC"), sub("s2", "v1", "sbn-web", "10.10.1.0/24", "PRIVATE"),
               sub("s3", "v1", "sbn-was", "10.10.2.0/24", "PRIVATE"), sub("s4", "v1", "sbn-db", "10.10.3.0/24", "PRIVATE"),
               sub("s5", "v1", "sbn-mgt", "10.10.9.0/24", "PUBLIC"), sub("s6", "v1", "sbn-dmz", "10.10.8.0/24", "PUBLIC"),
               sub("s7", "v2", "sbn-dev-app", "10.20.1.0/24", "PRIVATE")]
    spec = {"s2": ("c2-g3", 2, 4.0), "s3": ("c4-g3", 4, 8.0), "s4": ("m4-g3", 4, 32.0), "s5": ("c2-g3", 2, 4.0), "s6": ("c2-g3", 2, 4.0), "s7": ("c2-g3", 2, 4.0)}
    rows = [("web-01", "s2", 3, "RUN", None), ("web-02", "s2", 3, "RUN", None),
            ("was-01", "s3", 5, "RUN", None), ("was-02", "s3", 5, "RUN", None), ("was-03", "s3", 40, "RUN", None), ("was-old", "s3", 700, "NSTOP", None),
            ("db-01", "s4", 2, "RUN", None), ("db-02", "s4", None, "RUN", None),
            ("bastion-01", "s5", 120, "RUN", "175.45.10.21"), ("batch-01", "s5", 2, "RUN", None),
            ("dmz-proxy-01", "s6", 6, "RUN", "175.45.10.22"), ("dev-app-01", "s7", 400, "RUN", None)]
    servers, storages, snaps, images = [], [], [], []
    for i, (name, sn, bk, st, pub) in enumerate(rows, 1):
        no, sp = f"i{i}", spec[sn]
        sid = int(sn[1:])
        servers.append({"no": no, "name": name, "status": st, "zone": "KR-1", "cpu": sp[1], "mem_gb": sp[2], "spec": sp[0],
                        "image": "x.y.z.rocky.0810.64b" if sid % 2 else "x.y.z.ubntu.2204.64b", "os": "Linux", "vpc": "v2" if sn == "s7" else "v1", "subnet": sn,
                        "created": day(900 - i * 40), "uptime": day(30 + i), "key": "key-prod", "protect": i % 3 != 0, "tier": "",
                        "private_ip": f"10.10.{sid}.{10 + i}", "public_ip": pub, "acg": acg_of(name),
                        "storages": [f"d{i}"], "snapshots": 0 if bk is None else 3, "images": 0 if bk is None else 1,
                        "last_backup": None if bk is None else day(bk)})
        storages.append({"no": f"d{i}", "name": f"{name}-root", "server": no, "server_name": name, "size_gb": 800.0 if sn == "s4" else 100.0, "type": "SSD", "disk": "SSD",
                         "status": "ATTACHED", "device": "/dev/xvda", "encrypted": sn == "s4", "created": day(900 - i * 40), "snapshots": 0 if bk is None else 3})
        if bk is not None:
            snaps.append({"no": f"sn{i}", "name": f"{name}-daily", "storage": f"d{i}", "size_gb": 40.0, "status": "CREATED", "type": "AUTO", "created": day(bk), "desc": ""})
            images.append({"no": f"im{i}", "name": f"{name}-img", "server": no, "status": "CREATED", "size_gb": 60.0, "created": day(bk + 1)})
    lbs = [{"no": "l1", "name": "lb-public-web", "type": "APPLICATION", "network": "PUBLIC", "ips": ["49.50.1.10"], "domain": "demo.example.kr", "vpc": "v1", "subnets": ["s1"],
            "status": "RUN", "desc": "", "listeners": [{"no": "li1", "port": 443, "proto": "HTTPS", "tgs": ["tg-web"], "cert": "cert-1"}, {"no": "li2", "port": 80, "proto": "HTTP", "tgs": ["tg-web"], "cert": None}],
            "groups": [{"name": "tg-web", "protocol": "HTTP", "port": 8080, "targets": ["i1", "i2"]}]},
           {"no": "l2", "name": "lb-internal-was", "type": "NETWORK", "network": "PRIVATE", "ips": ["10.10.0.50"], "domain": "", "vpc": "v1", "subnets": ["s1"],
            "status": "RUN", "desc": "", "listeners": [{"no": "li3", "port": 8080, "proto": "TCP", "tgs": ["tg-was"], "cert": None}],
            "groups": [{"name": "tg-was", "protocol": "TCP", "port": 8080, "targets": ["i3", "i4", "i5"]}]}]
    from backend.ncp_arch import tier_of
    sub_by = {x["no"]: x for x in subnets}
    for sv in servers:
        sv["tier"] = tier_of(sv, sub_by.get(sv["subnet"]))
    tgroups = [dict(g, no=f"tg{n}", lb=lb["no"]) for n, lb in enumerate(lbs, 1) for g in lb["groups"]]
    rule = lambda ports, cidr, src=None, desc="": {"dir": "in", "proto": "TCP", "ports": ports, "cidr": cidr, "src_acg": src, "desc": desc}   # noqa: E731
    out_all = {"dir": "out", "proto": "TCP", "ports": "1-65535", "cidr": "0.0.0.0/0", "src_acg": None, "desc": ""}
    acgs = [{"no": "a1", "name": "acg-bastion", "vpc": "v1", "default": False, "exposed": [{"proto": "TCP", "ports": "22", "hits": ["bastion-01"]}], "rules": [rule("22", "0.0.0.0/0", desc="ssh"), out_all]},
            {"no": "a2", "name": "acg-internal", "vpc": "v1", "default": False, "exposed": [], "rules": [rule("8080", "10.10.0.0/16", desc="app")]},
            {"no": "a3", "name": "acg-web", "vpc": "v1", "default": False, "exposed": [], "rules": [rule("8080", "10.10.0.0/24", desc="from LB subnet")]},
            {"no": "a4", "name": "acg-was", "vpc": "v1", "default": False, "exposed": [], "rules": [rule("8080", "10.10.1.0/24", desc="from web subnet"), rule("22", "", "a1", "from bastion")]},
            {"no": "a5", "name": "acg-db", "vpc": "v1", "default": False, "exposed": [], "rules": [rule("3306", "", "a4", "from was")]},
            {"no": "a6", "name": "acg-dmz", "vpc": "v1", "default": False, "exposed": [{"proto": "TCP", "ports": "443", "hits": ["dmz-proxy-01"]}], "rules": [rule("443", "0.0.0.0/0", desc="https")]},
            {"no": "a7", "name": "acg-shared", "vpc": "v1", "default": False, "exposed": [], "rules": [rule("9100", "10.10.2.0/24", desc="monitoring (shared by two tiers)")]}]
    checks = [{"level": "error", "text": "db-02 에 스냅샷·서버 이미지가 하나도 없어요"},
              {"level": "error", "text": "was-old 는 중지 상태인데 마지막 백업이 1.9년 전이에요"},
              {"level": "warn", "text": "acg-bastion 이 SSH(22)를 인터넷 전체(0.0.0.0/0)에 열어 두었어요 (bastion-01)"},
              {"level": "warn", "text": "dev-app-01 의 마지막 백업이 400일 전이에요"},
              {"level": "info", "text": "공인 LB lb-public-web 의 HTTP(80) 리스너가 HTTPS로 넘기지 않아요"}]
    return {"vpcs": vpcs, "subnets": subnets, "servers": servers, "storages": storages, "snapshots": snaps, "images": images,
            "publicips": [{"no": "p1", "ip": "175.45.10.21", "target": "i9", "target_name": "bastion-01", "private_ip": "10.10.5.19", "desc": ""},
                          {"no": "p2", "ip": "175.45.10.22", "target": "i11", "target_name": "dmz-proxy-01", "private_ip": "10.10.6.21", "desc": ""}],
            "lbs": lbs, "tgroups": tgroups, "nacls": [{"no": "n1", "name": "nacl-default", "vpc": "v1", "default": True, "rules": []}],
            "rtables": [], "nats": [{"no": "nt1", "name": "nat-prod", "vpc": "v1", "subnet": "s1", "ip": "49.50.1.20", "private_ip": "10.10.0.20", "status": "RUN"}],
            "nas": [], "nics": [], "acgs": acgs, "asgs": [], "errors": {}, "dbs": [], "collected_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "checks": checks}


def write(data_dir):
    os.makedirs(data_dir, exist_ok=True)
    sys.path.insert(0, ROOT)
    os.environ["DASHBOARD_DATA"] = data_dir
    from backend import auth
    from backend.bootstrap import init
    init()
    auth.set_login("demo", "demo-pass-1234")
    inv = build()
    clean = build()   # a second customer with nothing to report
    clean["checks"] = []
    for sv in clean["servers"]:
        sv["last_backup"], sv["snapshots"], sv["images"] = day(1), 3, 1
    clean["servers"] = [sv for sv in clean["servers"] if sv["status"] == "RUN" and sv["vpc"] == "v1"][:6]
    accounts = [("a1b2c3d4e5f6", "샘플병원 (가상 데이터)", inv), ("b2c3d4e5f6a1", "예시대학교 (가상)", clean), ("c3d4e5f6a1b2", "테스트기업 (가상, 미수집)", None)]
    with open(os.path.join(data_dir, "ncp-accounts.json"), "w") as fh:
        json.dump([{"id": i, "name": n, "access_key": "ncp_iam_DEMODEMODEMO", "secret_key": "ncp_iam_DEMODEMODEMO", "servers": 1} for i, n, _ in accounts], fh)
    conn = sqlite3.connect(os.path.join(data_dir, "dashboard.sqlite"))
    conn.execute("DELETE FROM ncp_inventory")
    for i, _n, data in accounts:
        if data:
            conn.execute("INSERT INTO ncp_inventory (account_id, collected_at, data) VALUES (?, ?, ?)", (i, data["collected_at"], json.dumps(data, ensure_ascii=False)))
    conn.commit()
    conn.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    write(sys.argv[1])
    print("demo data written to", sys.argv[1], "(login demo / demo-pass-1234)")
