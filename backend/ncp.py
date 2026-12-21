"""NAVER Cloud Platform (public sector) API client. Standard library only.

Each customer has its own NCP account, so keys are stored per customer in NCP_FILE
(owner-only, git-ignored with data/). Secret keys are never sent back to the browser,
never logged, and never put in an error message. Read-only calls only.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from backend.config import DATA

NCP_FILE = os.path.join(DATA, "ncp-accounts.json")
NCP_HOST = os.environ.get("NCP_API_HOST", "https://ncloud.apigw.gov-ntruss.com")   # 공공 플랫폼
KEY_RE = re.compile(r"[A-Za-z0-9_\-]{10,200}")   # 예: ncp_iam_… (IAM 인증키는 밑줄이 들어갑니다)


def load_accounts():
    try:
        with open(NCP_FILE) as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_accounts(accounts):
    tmp = NCP_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(accounts, fh, ensure_ascii=False)
    os.replace(tmp, NCP_FILE)


def public_view(account):
    """What the browser may see: never the secret key, only a masked access key."""
    key = account["access_key"]
    return {"id": account["id"], "name": account["name"], "access_key": key[:4] + "●●●●●●" + key[-2:],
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
    """Cheapest read call: how many servers the account has."""
    data = ncp_get(account, "/vserver/v2/getServerInstanceList", {"pageNo": 1, "pageSize": 1})
    body = data.get("getServerInstanceListResponse") or {}
    if "totalRows" not in body:
        raise RuntimeError("예상하지 못한 응답이에요 (플랫폼·권한 확인)")
    return int(body["totalRows"])
