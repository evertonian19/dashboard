"""Authenticator-app setup for the signed-in account: status, begin (password), confirm (code), turn off."""
import time
from datetime import datetime

from backend import totp
from backend.auth import (check_login, login_locked, new_recovery_codes, record_login_failure, recovery_left,
                          set_totp, totp_secret, use_recovery_code)
from backend.config import TOTP_ISSUER

PENDING_TTL = 600
_pending = {}   # username -> (secret, expires); never written to disk


class TwoFactorMixin:
    def _tf_user(self):
        user = getattr(self, "_user", None)
        if not user:
            self.fail(403, "이 계정은 여기서 설정할 수 없어요")
        return user

    def _tf_guard(self):
        """True when the caller may try (not locked out)."""
        if login_locked(self.client_ip(), datetime.now().timestamp()):
            self.fail(429, "시도가 너무 많아요. 5분 뒤에 다시 해 주세요")
            return False
        return True

    def _tf_wrong(self, message):
        record_login_failure(self.client_ip(), datetime.now().timestamp())
        return self.fail(401, message)

    def totp_status(self):
        user = self._tf_user()
        if user:
            self.send_json({"enabled": bool(totp_secret(user)), "recovery_left": recovery_left(user)})

    def totp_setup(self):
        data = self.read_json()
        user = self._tf_user() if data is not None else None
        if not user or not self._tf_guard():
            return
        if not check_login(user, str(data.get("password", ""))):
            return self._tf_wrong("비밀번호가 맞지 않아요")
        secret = totp.new_secret()
        _pending[user] = (secret, time.time() + PENDING_TTL)
        self.send_json({"secret": secret, "uri": totp.uri(secret, user, TOTP_ISSUER)})

    def totp_enable(self):
        data = self.read_json()
        user = self._tf_user() if data is not None else None
        if not user or not self._tf_guard():
            return
        secret, expires = _pending.get(user, (None, 0))
        if not secret or expires < time.time():
            _pending.pop(user, None)
            return self.fail(400, "등록 시간이 지났어요. 처음부터 다시 해 주세요")
        if not totp.verify(user, secret, str(data.get("code", ""))):
            return self._tf_wrong("코드가 맞지 않아요. 앱의 최신 6자리를 입력해 주세요")
        _pending.pop(user, None)
        set_totp(user, secret, keep_sessions=True)
        self.send_json({"ok": True, "recovery": new_recovery_codes(user)})

    def totp_disable(self):
        data = self.read_json()
        user = self._tf_user() if data is not None else None
        if not user or not self._tf_guard():
            return
        secret = totp_secret(user)
        if not secret:
            return self.send_json({"ok": True})
        code = str(data.get("code", "")).strip()
        digits = "".join(code.split())
        good = (check_login(user, str(data.get("password", ""))) and
                (totp.verify(user, secret, digits) if len(digits) == 6 and digits.isdigit() else bool(code) and use_recovery_code(user, code)))
        if not good:
            return self._tf_wrong("비밀번호나 코드가 맞지 않아요")
        set_totp(user, None, keep_sessions=True)
        self.send_json({"ok": True})
