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
PUBLIC_PATHS = {"/login.html", "/js/login.js", "/assets/lion/icon.png", "/assets/lion/lion-white.svg"}   # plus every stylesheet under /css/ (see is_public)
LOGIN_MAX_FAILURES, LOGIN_LOCK_SECONDS = 5, 300
_login_failures = []
_login_lock = threading.Lock()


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


def _write_auth(data):
    os.makedirs(DATA, exist_ok=True)
    tmp = AUTH_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh)
    os.replace(tmp, AUTH_FILE)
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


def totp_secret(username):
    """The account's TOTP secret, or None when it signs in with the password alone."""
    entry = _account(_read_auth(), username)
    return entry.get("totp") if entry else None


def set_totp(username, secret):
    """Require a TOTP code for this account (secret None turns it off). Signs everyone out."""
    data = _read_auth()
    entry = _account(data, username)
    if not entry:
        raise RuntimeError("없는 계정이에요")
    if secret:
        entry["totp"] = secret
    else:
        entry.pop("totp", None)
    _write_auth(data)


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
