"""Login: an owner account plus optional extra accounts, salted PBKDF2 hashes, random session cookies."""
import hashlib
import hmac
import json
import os
import posixpath
import secrets
import threading

from backend.bootstrap import init
from backend.config import DATA
from backend.db import db


# ---------------------------------------------------------------------------
# Login
#
# One account, stored as a salted PBKDF2 hash in AUTH_FILE (owner-only).
# A successful login issues a random session cookie valid for SESSION_TTL;
# only its SHA-256 is kept in the database. Without a session every page
# redirects to /login.html and every API call answers 401.
AUTH_FILE = os.path.join(DATA, "auth.json")
SESSION_TTL = 6 * 3600
PUBLIC_PATHS = {"/login.html", "/js/login.js", "/js/clickfx.js", "/assets/lion/icon.png", "/assets/lion/lion-white.svg",
                "/assets/everton/crest.svg", "/assets/everton/stadium.jpg", "/assets/everton/icon.png"}   # plus every stylesheet under /css/ (see is_public)
LOGIN_MAX_FAILURES, LOGIN_LOCK_SECONDS = 5, 300
RECOVERY_COUNT = 8
RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"   # no look-alikes (i l o 0 1)
_login_failures = {}   # caller address -> times of recent failed logins; each address is locked on its own
_login_lock = threading.Lock()


def login_locked(ip, now):
    """True while this address has failed LOGIN_MAX_FAILURES times within LOGIN_LOCK_SECONDS.
    Per address, so a stranger guessing passwords cannot lock the owner out."""
    with _login_lock:
        recent = [t for t in _login_failures.get(ip, []) if now - t < LOGIN_LOCK_SECONDS]
        if recent:
            _login_failures[ip] = recent
        else:
            _login_failures.pop(ip, None)
        return len(recent) >= LOGIN_MAX_FAILURES


def record_login_failure(ip, now):
    with _login_lock:
        _login_failures.setdefault(ip, []).append(now)
        if len(_login_failures) > 5000:   # keep memory bounded under a flood from many addresses
            for key in [k for k, v in _login_failures.items() if now - v[-1] >= LOGIN_LOCK_SECONDS]:
                del _login_failures[key]


def clear_login_failures(ip):
    with _login_lock:
        _login_failures.pop(ip, None)


def is_public(path):
    """Files the login screen needs before anyone is signed in: the page, its script and the
    stylesheets. A path with dot segments is never public, so "/css/../js/main.js" cannot
    slip a private file past the session check."""
    if posixpath.normpath(path) != path:
        return False
    return path in PUBLIC_PATHS or (path.startswith("/css/") and path.endswith(".css"))


def _hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 300_000).hex()


def _read_auth():
    try:
        with open(AUTH_FILE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _write_auth(data, keep_sessions=False):
    os.makedirs(DATA, exist_ok=True)
    tmp = AUTH_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh)
    os.replace(tmp, AUTH_FILE)
    if not keep_sessions:
        init()
        with db() as conn:
            conn.execute("DELETE FROM sessions")   # changing logins signs everyone out


def _entry(username, password):
    salt = secrets.token_bytes(16)
    return {"username": username, "salt": salt.hex(), "hash": _hash_password(password, salt)}


def set_login(username, password):
    """Replace the owner login (extra accounts are kept, and so is the owner's TOTP if the name is unchanged)."""
    data = _read_auth()
    new = {**_entry(username, password), "extra": data.get("extra", [])}
    if data.get("totp") and data.get("username") == username:
        new["totp"] = data["totp"]
        if data.get("recovery"):
            new["recovery"] = data["recovery"]
    _write_auth(new)


def add_user(username, password):
    """Add (or update the password of) an extra account that signs in like the owner."""
    data = _read_auth()
    if not data.get("username"):
        raise RuntimeError("먼저 기본 로그인을 설정해 주세요")
    if username == data["username"]:
        raise RuntimeError("기본 계정과 이름이 같아요")
    data["extra"] = [u for u in data.get("extra", []) if u["username"] != username] + [_entry(username, password)]
    _write_auth(data)


def _account(data, username):
    return next((e for e in [data, *data.get("extra", [])] if e.get("username") == username), None)


def account_exists(username):
    """Whether this name is a real account (used only to label a failed login in the log)."""
    return _account(_read_auth(), username) is not None


def totp_secret(username):
    """The account's TOTP secret, or None when it signs in with the password alone."""
    entry = _account(_read_auth(), username)
    return entry.get("totp") if entry else None


def recovery_left(username):
    entry = _account(_read_auth(), username)
    return len((entry or {}).get("recovery", []))


def set_totp(username, secret, keep_sessions=False):
    """Require a TOTP code for this account (secret None turns it off). Signs everyone out unless keep_sessions."""
    data = _read_auth()
    entry = _account(data, username)
    if not entry:
        raise RuntimeError("없는 계정이에요")
    if secret:
        entry["totp"] = secret
    else:
        entry.pop("totp", None)
        entry.pop("recovery", None)
    _write_auth(data, keep_sessions=keep_sessions)


_recovery_lock = threading.Lock()


def _recovery_hash(code):
    return hashlib.sha256("".join(ch for ch in code.lower() if ch.isalnum()).encode()).hexdigest()


def new_recovery_codes(username):
    """Replace this account's one-time recovery codes (for a lost authenticator). Returns the plain codes once;
    only their hashes are stored."""
    with _recovery_lock:
        data = _read_auth()
        entry = _account(data, username)
        if not entry:
            raise RuntimeError("없는 계정이에요")
        codes = ["".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(10)) for _ in range(RECOVERY_COUNT)]
        entry["recovery"] = [_recovery_hash(c) for c in codes]
        _write_auth(data, keep_sessions=True)
    return ["%s-%s" % (c[:5], c[5:]) for c in codes]


def use_recovery_code(username, code):
    """True once for each unused recovery code; the code is then gone."""
    with _recovery_lock:
        data = _read_auth()
        entry = _account(data, username)
        digest = _recovery_hash(code)
        hashes = (entry or {}).get("recovery", [])
        match = next((h for h in hashes if hmac.compare_digest(h, digest)), None)
        if not match:
            return False
        entry["recovery"] = [h for h in hashes if h != match]
        _write_auth(data, keep_sessions=True)
        return True


def _matches(entry, username, password):
    try:
        ok_pass = hmac.compare_digest(_hash_password(password, bytes.fromhex(entry["salt"])), entry["hash"])
        return hmac.compare_digest(username.encode(), entry["username"].encode()) and ok_pass
    except (KeyError, ValueError):
        return False


def check_login(username, password):
    data = _read_auth()
    return any(_matches(e, username, password) for e in [data, *data.get("extra", [])])


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()
