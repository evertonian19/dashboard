"""Observe menu: access/login logging, 30 day pruning, summary numbers and the alert rules.
    python3 tests/test_observe.py"""
import os
import sys
import tempfile
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["DASHBOARD_DATA"] = tempfile.mkdtemp()

from backend.bootstrap import init   # noqa: E402
from backend.db import db   # noqa: E402
from backend.api import observe as ob   # noqa: E402

init()
NOW = datetime.now().astimezone()
stamp = lambda **kw: ob._stamp(NOW - timedelta(**kw))   # noqa: E731


def login(at, ip, user, ok, reason, country="KR"):
    with db() as c:
        c.execute("INSERT INTO logins (at, ip, username, ok, country, ua, reason) VALUES (?,?,?,?,?,?,?)", (at, ip, user, ok, country, "ua", reason))


def access(at, ip, status, path="/api/todos", country="KR"):
    with db() as c:
        c.execute("INSERT INTO access_log (at, ip, country, method, path, status, user, ua, ms) VALUES (?,?,?,?,?,?,?,?,?)", (at, ip, country, "GET", path, status, "me", "ua", 3))


# baseline: first successful login from a Korean address, then normal traffic
login(stamp(days=10), "1.1.1.1", "me", 1, "ok")
for i in range(5):
    access(stamp(hours=2, minutes=i), "1.1.1.1", 200)
# old row inside the 30 days is kept, a 31 day old one is pruned
login(stamp(days=20), "1.1.1.1", "me", 1, "ok")
login(stamp(days=31), "9.9.9.9", "old", 0, "bad_password")
access(stamp(days=31), "9.9.9.9", 200)
with db() as c:
    ob.prune(c)
    assert c.execute("SELECT COUNT(*) FROM logins WHERE ip='9.9.9.9'").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM access_log WHERE ip='9.9.9.9'").fetchone()[0] == 0

# attack pattern: 6 bad passwords in one hour, an unknown name, a lock, an 404 burst, a new country login
for i in range(6):
    login(stamp(minutes=30 - i), "6.6.6.6", "me", 0, "bad_password", "RU")
login(stamp(minutes=20), "6.6.6.6", "admin", 0, "unknown_user", "RU")
login(stamp(minutes=19), "6.6.6.6", "me", 0, "locked", "RU")
login(stamp(minutes=18), "6.6.6.6", "me", 0, "need_code", "RU")      # not a failure, just the first step
login(stamp(minutes=5), "7.7.7.7", "me", 1, "ok", "US")
for i in range(25):
    access(stamp(minutes=15, seconds=i), "6.6.6.6", 404, "/wp-admin", "RU")
# a legacy row without a reason is read from its ok flag
with db() as c:
    c.execute("INSERT INTO logins (at, ip, username, ok) VALUES (?, '8.8.8.8', 'me', 0)", (stamp(hours=1),))

with db() as c:
    s = ob.summary(c, stamp(hours=24), 24)
    assert s["login_ok"] == 1 and s["login_fail"] == 9, s                    # 6 + unknown + locked + legacy failure
    assert s["requests"] == 30 and s["errors"] == 25 and s["unique_ips"] == 4, s
    titles = [(a["level"], a["title"]) for a in s["alerts"]]
    assert ("danger", "로그인 실패가 몰렸어요") in titles, titles
    assert ("danger", "처음 보는 국가에서 로그인 성공") in titles, titles
    assert ("warn", "없는 계정으로 로그인 시도") in titles and ("warn", "잠금이 걸렸어요") in titles, titles
    assert ("warn", "거부·없음 응답이 몰렸어요") in titles, titles
    assert [a["level"] for a in s["alerts"]] == sorted((a["level"] for a in s["alerts"]), key=["danger", "warn", "info"].index)
    assert s["top_ips"][0]["ip"] == "6.6.6.6" and s["top_ips"][0]["err"] == 25
    fails = ob.list_logins(c, stamp(hours=24), 50, "fail", "")
    assert len(fails) == 9 and all(r["reason"] in ob.LOGIN_FAILS for r in fails)
    assert [r["reason"] for r in ob.list_logins(c, stamp(hours=24), 50, "ok", "")] == ["ok"]
    assert len(ob.list_access(c, stamp(hours=24), 10, "", "4xx", "wp-admin")) == 10
    assert ob.list_access(c, stamp(hours=24), 10, "", "200", "100%") == []   # LIKE wildcards are escaped
    assert s["bucket"] == "hour" and ob.summary(c, stamp(days=7), 168)["bucket"] == "day"   # long windows are shown per day

# static files are not logged
assert ob._is_static("/css/base.css") and ob._is_static("/js/main.js") and not ob._is_static("/api/todos") and not ob._is_static("/")
print("observe ok")
