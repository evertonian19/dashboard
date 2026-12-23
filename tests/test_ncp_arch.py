"""Architecture drawing: valid SVG + valid .drawio for the demo and for odd inventories."""
import copy
import os
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from backend.ncp_arch import draw, to_drawio  # noqa: E402
from demo_inventory import build  # noqa: E402


def check(inv, label):
    svg, dio = draw(inv, "t<b>"), to_drawio(inv, "t<b>")
    ET.fromstring(svg)
    root = ET.fromstring(dio)
    ids = {c.get("id") for c in root.iter("mxCell")}
    assert len(ids) == len(list(root.iter("mxCell"))), label + ": duplicate ids"
    for c in root.iter("mxCell"):
        if c.get("edge"):
            assert c.get("source") in ids and c.get("target") in ids, label + ": dangling edge"
        if c.get("parent"):
            assert c.get("parent") in ids, label + ": bad parent"
    nodes = [c for c in root.iter("mxCell") if c.get("vertex") and "resIcon=mxgraph.aws4.ec2" in (c.get("style") or "") + "" or "resIcon=mxgraph.aws4.rds" in (c.get("style") or "")]
    assert len(nodes) == min(len(inv["servers"]), 10**6) or len(inv["servers"]) > 24, label + f": {len(nodes)} server cells"
    assert "<script>" not in svg and "<script>" not in dio


def main():
    base = build()
    check(base, "demo")
    v = copy.deepcopy(base); v["lbs"], v["tgroups"] = [], []; check(v, "no lbs")
    v = copy.deepcopy(base); v["servers"], v["storages"] = [], []; check(v, "no servers")
    v = copy.deepcopy(base); v["vpcs"] = []; check(v, "no vpcs")
    v = copy.deepcopy(base)
    for i in range(30):
        s = copy.deepcopy(v["servers"][2]); s["no"], s["name"] = f"x{i}", f"was-x{i}"; v["servers"].append(s)
    check(v, "30 extra")
    v = copy.deepcopy(base)
    for lb in v["lbs"]:
        lb["groups"] = []
    check(v, "lbs no targets")
    v = copy.deepcopy(base); v["lbs"] = [lb for lb in v["lbs"] if lb["network"] != "PUBLIC"]; check(v, "private lbs only")
    v = copy.deepcopy(base); v["servers"][0]["name"] = "<script>alert(1)</script>&\""; check(v, "xss name")
    v = copy.deepcopy(base); v["rtables"] = [{"vpc": "v1", "routes": [{"type": "VPN", "target": "vpn-1", "dest": "192.168.0.0/16"}]}]; check(v, "vpn")
    print("arch ok")


if __name__ == "__main__":
    main()
