"""NCP (cloud menu): per-customer accounts, keys and connection test."""
import re
import uuid

from backend.db import db, now_iso, one_line, record
from backend.ncp import (KEY_RE, enable_encryption, encryption_status, load_accounts, load_public, lock, ncp_get, public_view,
                         save_accounts, test_account, unlock)


class NcpMixin:
    """NCP (cloud menu): per-customer accounts, keys and connection test."""

    def list_ncp_accounts(self):
        self.send_json({"accounts": [public_view(a) for a in load_public()], "crypto": encryption_status()})

    def ncp_crypto_status(self):
        self.send_json(encryption_status())

    def ncp_unlock(self):
        data = self.read_json()
        if data is None:
            return
        try:
            unlock(str(data.get("password", "")))
        except ValueError as exc:
            return self.fail(400, str(exc))
        with db() as conn:
            record(conn, "해제", "ncp", "키 잠금")
        self.send_json(encryption_status())

    def ncp_lock(self):
        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1024))
        lock()
        self.send_json(encryption_status())

    def ncp_encrypt(self):
        data = self.read_json()
        if data is None:
            return
        password = str(data.get("password", ""))
        if password != str(data.get("confirm", "")):
            return self.fail(400, "두 비밀번호가 서로 달라요")
        try:
            enable_encryption(password)
        except ValueError as exc:
            return self.fail(400, str(exc))
        except RuntimeError as exc:
            return self.fail(500, str(exc))
        with db() as conn:
            record(conn, "암호화", "ncp", "키 파일")
        self.send_json(encryption_status())

    def _ncp_fields(self, need_keys):
        data = self.read_json()
        if data is None:
            return None
        name = one_line(data.get("name"), 40)
        access = str(data.get("access_key", "")).strip()
        secret = str(data.get("secret_key", "")).strip()
        if not name:
            return self.fail(400, "고객사 이름을 입력해 주세요")
        if need_keys or access or secret:
            if not KEY_RE.fullmatch(access) or not KEY_RE.fullmatch(secret):
                return self.fail(400, "Access Key와 Secret Key를 확인해 주세요")
        return name, access, secret

    def add_ncp_account(self):
        fields = self._ncp_fields(True)
        if not fields:
            return
        name, access, secret = fields
        accounts = load_accounts()
        if any(a["name"].lower() == name.lower() for a in accounts):
            return self.fail(409, "이미 등록된 고객사예요")
        account = {"id": uuid.uuid4().hex[:12], "name": name, "access_key": access, "secret_key": secret}
        try:
            account["servers"] = test_account(account)   # only save keys that actually work
        except RuntimeError as exc:
            return self.fail(400, str(exc))
        account["checked_at"] = now_iso()
        save_accounts(accounts + [account])
        with db() as conn:
            record(conn, "등록", "ncp", name)
        self.send_json({"account": public_view(account)}, 201)

    def update_ncp_account(self, account_id):
        fields = self._ncp_fields(False)
        if not fields:
            return
        name, access, secret = fields
        accounts = load_accounts()
        acct = next((a for a in accounts if a["id"] == account_id), None)
        if not acct:
            return self.fail(404, "없는 계정이에요")
        if any(a["id"] != account_id and a["name"].lower() == name.lower() for a in accounts):
            return self.fail(409, "이미 등록된 고객사예요")
        new = {**acct, "name": name}
        if access:
            new.update(access_key=access, secret_key=secret)
            try:
                new["servers"] = test_account(new)
            except RuntimeError as exc:
                return self.fail(400, str(exc))
            new["checked_at"] = now_iso()
        save_accounts([new if a["id"] == account_id else a for a in accounts])
        self.send_json({"account": public_view(new)})

    def delete_ncp_account(self, account_id):
        accounts = load_accounts()
        gone = [a for a in accounts if a["id"] == account_id]
        if not gone:
            return self.fail(404, "이미 삭제됐거나 없는 계정이에요")
        save_accounts([a for a in accounts if a["id"] != account_id])
        with db() as conn:
            conn.execute("DELETE FROM ncp_inventory WHERE account_id = ?", (account_id,))
            record(conn, "삭제", "ncp", gone[0]["name"])
        self.send_json({"ok": True})

    def test_ncp_account(self, account_id):
        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1024))
        accounts = load_accounts()
        acct = next((a for a in accounts if a["id"] == account_id), None)
        if not acct:
            return self.fail(404, "없는 계정이에요")
        try:
            acct["servers"] = test_account(acct)
        except RuntimeError as exc:
            return self.fail(502, str(exc))
        acct["checked_at"] = now_iso()
        save_accounts(accounts)
        self.send_json({"account": public_view(acct)})
