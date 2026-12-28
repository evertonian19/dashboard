"""NAVER Cloud Platform (public sector) API client. Standard library only.

Each customer has its own NCP account, so keys are stored per customer in NCP_FILE
(owner-only, git-ignored with data/, encrypted once a master password is set). Secret keys are never sent back to the browser,
never logged, and never put in an error message. Read-only calls only.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from backend.config import DATA

NCP_FILE = os.path.join(DATA, "ncp-accounts.json")
NCP_HOST = os.environ.get("NCP_API_HOST", "https://ncloud.apigw.gov-ntruss.com")   # 공공 플랫폼
KEY_RE = re.compile(r"[A-Za-z0-9_\-]{10,200}")   # 예: ncp_iam_… (IAM 인증키는 밑줄이 들어갑니다)


class NcpLocked(Exception):
    """The key file is encrypted and the master password has not been entered yet."""


# ---------------------------------------------------------------------------
# Key file encryption
#
# With the master password set, NCP_FILE is {"v": 2, ...}: names and masked keys stay readable (so the
# list works while locked) and each account's Access/Secret key is sealed with AES-256-GCM. The AES key
# is scrypt(master password) and lives only in this process's memory, never on disk.
# The older plain list format keeps working until encryption is switched on.
IDLE_LOCK = 60 * 60            # the key is forgotten after an hour without use
MIN_PASSWORD = 10
SCRYPT = {"name": "scrypt", "n": 2 ** 15, "r": 8, "p": 1}
_key_lock = threading.Lock()
_state = {"key": None, "used": 0.0, "fails": []}


def _b64(raw):
    return base64.b64encode(raw).decode()


def _unb64(text):
    return base64.b64decode(text.encode())


def _aesgcm(key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM   # imported here: only this machine needs it
    return AESGCM(key)


def _derive(password, kdf):
    return hashlib.scrypt(password.encode(), salt=_unb64(kdf["salt"]), n=kdf["n"], r=kdf["r"], p=kdf["p"],
                          maxmem=256 * 1024 * 1024, dklen=32)


def _seal(key, aad, obj):
    nonce = os.urandom(12)
    return {"n": _b64(nonce), "c": _b64(_aesgcm(key).encrypt(nonce, json.dumps(obj).encode(), aad))}


def _open(key, aad, box):
    try:
        return json.loads(_aesgcm(key).decrypt(_unb64(box["n"]), _unb64(box["c"]), aad))
    except Exception:
        raise RuntimeError("키 파일을 읽을 수 없어요 (손상됐거나 비밀번호가 달라요)") from None


def _mask(access_key):
    return access_key[:4] + "●●●●●●" + access_key[-2:]


def _read_raw():
    try:
        with open(NCP_FILE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _is_encrypted(raw):
    return isinstance(raw, dict) and raw.get("v") == 2


def _write_json(data):
    tmp = NCP_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, NCP_FILE)


def _build(accounts, key, kdf):
    entries = []
    for a in accounts:
        entry = {k: v for k, v in a.items() if k not in ("access_key", "secret_key")}
        entry["masked"] = _mask(a["access_key"])
        entry["enc"] = _seal(key, a["id"].encode(), {"access_key": a["access_key"], "secret_key": a["secret_key"]})
        entries.append(entry)
    return {"v": 2, "kdf": kdf, "check": _seal(key, b"check", {"ok": 1}), "accounts": entries}


def _current_key():
    with _key_lock:
        if _state["key"] and time.time() - _state["used"] > IDLE_LOCK:
            _state["key"] = None
        if not _state["key"]:
            raise NcpLocked("키가 잠겨 있어요. 클라우드 메뉴에서 마스터 비밀번호로 잠금을 풀어 주세요")
        _state["used"] = time.time()
        return _state["key"]


def encryption_status():
    raw = _read_raw()
    with _key_lock:
        unlocked = bool(_state["key"]) and time.time() - _state["used"] <= IDLE_LOCK
    enc = _is_encrypted(raw)
    return {"encrypted": enc, "locked": enc and not unlocked, "min_password": MIN_PASSWORD}


def lock():
    with _key_lock:
        _state["key"] = None


def unlock(password):
    raw = _read_raw()
    if not _is_encrypted(raw):
        raise ValueError("아직 암호화를 켜지 않았어요")
    now = time.time()
    with _key_lock:
        _state["fails"] = [t for t in _state["fails"] if now - t < 60]
        if len(_state["fails"]) >= 5:
            raise ValueError("시도가 너무 많아요. 1분 뒤에 다시 시도해 주세요")
    key = _derive(password, raw["kdf"])
    try:
        _open(key, b"check", raw["check"])
    except RuntimeError:
        with _key_lock:
            _state["fails"].append(now)
        raise ValueError("마스터 비밀번호가 맞지 않아요") from None
    with _key_lock:
        _state.update(key=key, used=now, fails=[])


def enable_encryption(password):
    """Turn a plain key file into an encrypted one. The new file is checked by decrypting it again before it
    replaces the old one, and the old file's bytes are overwritten with zeros first."""
    raw = _read_raw()
    if _is_encrypted(raw):
        raise ValueError("이미 암호화되어 있어요")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"마스터 비밀번호는 {MIN_PASSWORD}자 이상으로 정해 주세요")
    accounts = raw if isinstance(raw, list) else []
    kdf = {**SCRYPT, "salt": _b64(os.urandom(16))}
    key = _derive(password, kdf)
    data = _build(accounts, key, kdf)
    _open(key, b"check", data["check"])   # round-trip every account before touching the old file
    for entry, original in zip(data["accounts"], accounts):
        back = _open(key, entry["id"].encode(), entry["enc"])
        if back["access_key"] != original["access_key"] or back["secret_key"] != original["secret_key"]:
            raise RuntimeError("암호화 검증에 실패했어요. 원본은 그대로 두었어요")
    if os.path.exists(NCP_FILE):
        size = os.path.getsize(NCP_FILE)
        with open(NCP_FILE, "r+b") as fh:
            fh.write(b"\0" * size)
            fh.flush()
            os.fsync(fh.fileno())
    _write_json(data)
    with _key_lock:
        _state.update(key=key, used=time.time(), fails=[])


def load_accounts():
    """Every account with its keys. Raises NcpLocked while the file is encrypted and still locked."""
    raw = _read_raw()
    if _is_encrypted(raw):
        key = _current_key()
        out = []
        for entry in raw.get("accounts", []):
            plain = {k: v for k, v in entry.items() if k not in ("enc", "masked")}
            out.append({**plain, **_open(key, entry["id"].encode(), entry["enc"])})
        return out
    return raw if isinstance(raw, list) else []


def load_public():
    """Accounts without keys (names, ids, masked key, last check): works while locked."""
    raw = _read_raw()
    if _is_encrypted(raw):
        return [{k: v for k, v in e.items() if k != "enc"} for e in raw.get("accounts", [])]
    return raw if isinstance(raw, list) else []


def save_accounts(accounts):
    raw = _read_raw()
    if _is_encrypted(raw):
        _write_json(_build(accounts, _current_key(), raw["kdf"]))
    else:
        _write_json(accounts)


def public_view(account):
    """What the browser may see: never the secret key, only a masked access key."""
    return {"id": account["id"], "name": account["name"], "access_key": account.get("masked") or _mask(account["access_key"]),
            "checked_at": account.get("checked_at"), "servers": account.get("servers")}


def sign(method, uri, timestamp, access_key, secret_key):
    """x-ncp-apigw-signature-v2: base64(HMAC-SHA256(secret, "METHOD URI\\nTIMESTAMP\\nACCESSKEY"))."""
    message = f"{method} {uri}\n{timestamp}\n{access_key}"
    digest = hmac.new(secret_key.encode(), message.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def ncp_get(account, path, params=None, timeout=20):
    """GET a read-only list API and return the parsed JSON. Raises RuntimeError with a safe message."""
    query = urllib.parse.urlencode({**(params or {}), "responseFormatType": "json"})
    uri = f"{path}?{query}"
    stamp = str(int(time.time() * 1000))
    req = urllib.request.Request(NCP_HOST + uri, headers={
        "x-ncp-apigw-timestamp": stamp,
        "x-ncp-iam-access-key": account["access_key"],
        "x-ncp-apigw-signature-v2": sign("GET", uri, stamp, account["access_key"], account["secret_key"]),
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(_http_reason(exc)) from None
    except urllib.error.URLError:
        raise RuntimeError("NCP 서버에 연결할 수 없어요") from None
    except ValueError:
        raise RuntimeError("NCP 응답을 읽을 수 없어요") from None


def _http_reason(exc):
    try:
        body = json.loads(exc.read())
        err = body.get("error") or body.get("responseError") or {}
        text = str(err.get("message") or err.get("returnMessage") or "")[:120]
    except Exception:
        text = ""
    hint = {401: "인증에 실패했어요 (키 확인)", 403: "이 키로는 조회 권한이 없어요", 429: "요청이 너무 많아요"}.get(exc.code, f"요청에 실패했어요 ({exc.code})")
    return f"{hint}{' · ' + text if text else ''}"


def test_account(account):
    """Cheapest read call that also counts the account's servers (totalRows is only this page's rows)."""
    from backend.ncp_inventory import list_all
    try:
        return len(list_all(account, "/vserver/v2/getServerInstanceList"))
    except (KeyError, TypeError):
        raise RuntimeError("예상하지 못한 응답이에요 (플랫폼·권한 확인)") from None
