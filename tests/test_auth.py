"""Lockout per address and one-time recovery codes (standard library only): python3 tests/test_auth.py"""
import os
import sys
import tempfile

os.environ["DASHBOARD_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend import auth

# --- lockout is per address: a stranger's failures never lock the owner out
for i in range(auth.LOGIN_MAX_FAILURES):
    assert not auth.login_locked("6.6.6.6", 1000 + i)
    auth.record_login_failure("6.6.6.6", 1000 + i)
assert auth.login_locked("6.6.6.6", 1010)
assert not auth.login_locked("7.7.7.7", 1010), "another address must stay unlocked"
assert not auth.login_locked("6.6.6.6", 1000 + auth.LOGIN_LOCK_SECONDS + 10), "lock expires"
auth.record_login_failure("8.8.8.8", 2000)
auth.clear_login_failures("8.8.8.8")
assert not auth.login_locked("8.8.8.8", 2001)

# --- recovery codes
auth.set_login("u", "pw")
auth.set_totp("u", "JBSWY3DPEHPK3PXP")
codes = auth.new_recovery_codes("u")
assert len(codes) == auth.RECOVERY_COUNT and all(len(c) == 11 and c[5] == "-" for c in codes)
assert not auth.use_recovery_code("u", "aaaaa-bbbbb")
assert auth.use_recovery_code("u", codes[0].upper()), "case and dash do not matter"
assert not auth.use_recovery_code("u", codes[0]), "a code works only once"
assert auth.use_recovery_code("u", codes[1].replace("-", ""))
auth.set_login("u", "new-pw")   # same name keeps TOTP and the remaining codes
assert auth.totp_secret("u") and auth.use_recovery_code("u", codes[2])
new = auth.new_recovery_codes("u")
assert not auth.use_recovery_code("u", codes[3]), "regenerating voids the old codes"
assert auth.use_recovery_code("u", new[0])
auth.set_totp("u", None)
assert not auth.use_recovery_code("u", new[1]), "turning TOTP off drops the codes"
try:
    auth.new_recovery_codes("nobody")
    raise SystemExit("expected an error")
except RuntimeError:
    pass
assert auth.is_public("/assets/everton/crest.svg") and not auth.is_public("/assets/everton/../../js/main.js") and not auth.is_public("/assets/everton/other.png")
assert not auth.is_public("/assets/squad/palmer.svg")
assert auth.is_public("/js/clickfx.js") and not auth.is_public("/js/main.js")
print("auth ok")
