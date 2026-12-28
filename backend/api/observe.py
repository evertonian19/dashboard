"""Observe menu: every page/API access and every login attempt, kept for RETENTION_DAYS.

The public edge (the VM) and the private backend each keep their own log in their own database, because
each answers different requests: the edge sees everything that comes from the internet and handles the
logins, the backend only sees direct calls (forwarded calls are logged once, at the edge).
No query strings, request bodies or cookies are stored.
"""
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

from backend.db import db

RETENTION_DAYS = 30
PRUNE_EVERY = 500
STATIC_PREFIXES = ("/css/", "/js/", "/assets/", "/fonts/")
STATIC_SUFFIXES = (".css", ".js", ".map", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".woff", ".woff2", ".ttf")
LOGIN_FAILS = ("bad_password", "bad_code", "unknown_user", "locked")
ERROR_STATUSES = (401, 403, 404, 429)
_counter = {"n": 0}
_counter_lock = threading.Lock()


def _stamp(moment=None):
    return (moment or datetime.now().astimezone()).isoformat(timespec="seconds")


def _is_static(path):
    return path.startswith(STATIC_PREFIXES) or path.endswith(STATIC_SUFFIXES)


def prune(conn):
    cutoff = _stamp(datetime.now().astimezone() - timedelta(days=RETENTION_DAYS))
    conn.execute("DELETE FROM access_log WHERE at < ?", (cutoff,))
    conn.execute("DELETE FROM logins WHERE at < ?", (cutoff,))


def _maybe_prune(conn):
    with _counter_lock:
        _counter["n"] += 1
        due = _counter["n"] % PRUNE_EVERY == 0
    if due:
        prune(conn)


class ObserveMixin:
    """Logging hooks (put before BaseHTTPRequestHandler in the bases) and the three read APIs."""

    # -- recording -----------------------------------------------------------------
    def parse_request(self):
        self._t0 = time.time()
        return super().parse_request()

    def log_request(self, code="-", size="-"):
        """Called once per response by send_response: one row per access."""
        try:
            self.record_access(int(code))
        except Exception:   # logging must never break a response
            pass

    def _country(self):
        value = (self.headers.get("CF-IPCountry") or "").strip().upper()
        return value if len(value) == 2 and value.isalpha() else "-"

    def record_access(self, status):
        path = urlparse(self.path).path
        if _is_static(path) or self.edge_trusted():   # forwarded calls were already logged by the edge
            return
        ms = int((time.time() - getattr(self, "_t0", time.time())) * 1000)
        with db() as conn:
            conn.execute("INSERT INTO access_log (at, ip, country, method, path, status, user, ua, ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (_stamp(), self.client_ip(), self._country(), self.command, path[:200], status,
                          getattr(self, "_user", None), (self.headers.get("User-Agent") or "")[:120], ms))
            _maybe_prune(conn)

    def record_login(self, username, ok, reason):
        with db() as conn:
            conn.execute("INSERT INTO logins (at, ip, username, ok, country, ua, reason) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (_stamp(), self.client_ip(), str(username)[:64], int(ok), self._country(),
                          (self.headers.get("User-Agent") or "")[:120], reason))
            _maybe_prune(conn)

    # -- reading -------------------------------------------------------------------
    def observe(self, what, query):
        q = parse_qs(query)
        one = lambda k, d="": (q.get(k) or [d])[0]   # noqa: E731
        hours = max(1, min(int(one("hours", "24") or 24), RETENTION_DAYS * 24))
        since = _stamp(datetime.now().astimezone() - timedelta(hours=hours))
        limit = max(1, min(int(one("limit", "100") or 100), 500))
        with db() as conn:
            if what == "summary":
                return self.send_json(summary(conn, since, hours))
            if what == "logins":
                return self.send_json({"logins": list_logins(conn, since, limit, one("result"), one("ip").strip())})
            return self.send_json({"access": list_access(conn, since, limit, one("ip").strip(), one("status").strip(), one("q").strip())})


LOGIN_REASON = "COALESCE(reason, CASE ok WHEN 1 THEN 'ok' ELSE 'bad_password' END)"


def list_logins(conn, since, limit, result, ip):
    where, args = ["at >= ?"], [since]
    if result == "ok":
        where.append(f"{LOGIN_REASON} = 'ok'")
    elif result == "fail":
        where.append(f"{LOGIN_REASON} IN ({','.join('?' * len(LOGIN_FAILS))})")
        args += LOGIN_FAILS
    if ip:
        where.append("ip = ?")
        args.append(ip)
    rows = conn.execute(f"SELECT at, ip, country, username, ok, {LOGIN_REASON} AS reason, ua FROM logins WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", (*args, limit))
    return [dict(r) for r in rows]


def list_access(conn, since, limit, ip, status, text):
    where, args = ["at >= ?"], [since]
    if ip:
        where.append("ip = ?")
        args.append(ip)
    if status.endswith("xx") and status[:1].isdigit():
        where.append("status >= ? AND status < ?")
        args += [int(status[0]) * 100, int(status[0]) * 100 + 100]
    elif status.isdigit():
        where.append("status = ?")
        args.append(int(status))
    if text:
        where.append("path LIKE ? ESCAPE '\\'")
        args.append("%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    rows = conn.execute(f"SELECT at, ip, country, method, path, status, user, ms, ua FROM access_log WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", (*args, limit))
    return [dict(r) for r in rows]


def summary(conn, since, hours):
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]   # noqa: E731
    fails_marks = ",".join("?" * len(LOGIN_FAILS))
    day_buckets = hours > 48
    cut = 10 if day_buckets else 13   # YYYY-MM-DD or YYYY-MM-DDTHH
    series = {r["b"]: r["n"] for r in conn.execute(f"SELECT substr(at, 1, {cut}) AS b, COUNT(*) AS n FROM access_log WHERE at >= ? GROUP BY b", (since,))}
    errors = {r["b"]: r["n"] for r in conn.execute(f"SELECT substr(at, 1, {cut}) AS b, COUNT(*) AS n FROM access_log WHERE at >= ? AND status >= 400 GROUP BY b", (since,))}
    data = {
        "hours": hours,
        "requests": one("SELECT COUNT(*) FROM access_log WHERE at >= ?", since),
        "errors": one("SELECT COUNT(*) FROM access_log WHERE at >= ? AND status >= 400", since),
        "login_ok": one(f"SELECT COUNT(*) FROM logins WHERE at >= ? AND {LOGIN_REASON} = 'ok'", since),
        "login_fail": one(f"SELECT COUNT(*) FROM logins WHERE at >= ? AND {LOGIN_REASON} IN ({fails_marks})", since, *LOGIN_FAILS),
        "unique_ips": one("SELECT COUNT(DISTINCT ip) FROM (SELECT ip FROM access_log WHERE at >= ? UNION SELECT ip FROM logins WHERE at >= ?)", since, since),
        "series": [{"t": b, "n": n, "err": errors.get(b, 0)} for b, n in sorted(series.items())],
        "bucket": "day" if day_buckets else "hour",
        "top_ips": [dict(r) for r in conn.execute("SELECT ip, MAX(country) AS country, COUNT(*) AS n, SUM(status >= 400) AS err FROM access_log WHERE at >= ? GROUP BY ip ORDER BY n DESC LIMIT 8", (since,))],
        "countries": [dict(r) for r in conn.execute("SELECT COALESCE(country, '-') AS country, COUNT(*) AS n FROM access_log WHERE at >= ? GROUP BY country ORDER BY n DESC LIMIT 8", (since,))],
        "alerts": alerts(conn, since),
        "retention_days": RETENTION_DAYS,
    }
    return data


def alerts(conn, since):
    out = []
    marks = ",".join("?" * len(LOGIN_FAILS))
    # many failed logins from one address within an hour
    for r in conn.execute(f"SELECT ip, MAX(country) AS country, substr(at, 1, 13) AS h, COUNT(*) AS n, MAX(at) AS last FROM logins WHERE at >= ? AND {LOGIN_REASON} IN ({marks}) GROUP BY ip, h HAVING n >= 5 ORDER BY last DESC LIMIT 5", (since, *LOGIN_FAILS)):
        out.append({"level": "danger", "title": "로그인 실패가 몰렸어요", "detail": f"{r['ip']} ({r['country'] or '-'}) 에서 1시간 안에 {r['n']}회 실패", "at": r["last"]})
    # names that are not accounts
    names = conn.execute("SELECT username, ip, MAX(at) AS last, COUNT(*) AS n FROM logins WHERE at >= ? AND reason = 'unknown_user' GROUP BY username, ip ORDER BY last DESC LIMIT 5", (since,)).fetchall()
    for r in names:
        out.append({"level": "warn", "title": "없는 계정으로 로그인 시도", "detail": f"'{r['username']}' · {r['ip']} · {r['n']}회", "at": r["last"]})
    locked = conn.execute("SELECT ip, COUNT(*) AS n, MAX(at) AS last FROM logins WHERE at >= ? AND reason = 'locked' GROUP BY ip ORDER BY last DESC LIMIT 5", (since,)).fetchall()
    for r in locked:
        out.append({"level": "warn", "title": "잠금이 걸렸어요", "detail": f"{r['ip']} 에서 잠긴 동안 {r['n']}회 더 시도", "at": r["last"]})
    # a successful login from an address or country not seen before (the very first one is the baseline)
    seen = conn.execute(f"SELECT ip, country, MIN(at) AS first FROM logins WHERE {LOGIN_REASON} = 'ok' GROUP BY ip ORDER BY first").fetchall()
    countries, known_ips = set(), 0
    for r in seen:
        new_country = r["country"] not in (None, "-") and r["country"] not in countries
        if known_ips and r["first"] >= since:
            if new_country:
                out.append({"level": "danger", "title": "처음 보는 국가에서 로그인 성공", "detail": f"{r['ip']} ({r['country']})", "at": r["first"]})
            else:
                out.append({"level": "info", "title": "처음 보는 주소에서 로그인 성공", "detail": f"{r['ip']} ({r['country'] or '-'})", "at": r["first"]})
        if r["country"] not in (None, "-"):
            countries.add(r["country"])
        known_ips += 1
    # a burst of 401/403/404/429 from one address (10 minute buckets)
    emarks = ",".join("?" * len(ERROR_STATUSES))
    for r in conn.execute(f"SELECT ip, MAX(country) AS country, substr(at, 1, 15) AS b, COUNT(*) AS n, MAX(at) AS last FROM access_log WHERE at >= ? AND status IN ({emarks}) GROUP BY ip, b HAVING n >= 20 ORDER BY last DESC LIMIT 5", (since, *ERROR_STATUSES)):
        out.append({"level": "warn", "title": "거부·없음 응답이 몰렸어요", "detail": f"{r['ip']} ({r['country'] or '-'}) 에서 10분 안에 {r['n']}건", "at": r["last"]})
    order = {"danger": 0, "warn": 1, "info": 2}
    out.sort(key=lambda a: a["at"], reverse=True)          # newest first ...
    out.sort(key=lambda a: order[a["level"]])               # ... then most serious first (stable)
    return out[:20]
