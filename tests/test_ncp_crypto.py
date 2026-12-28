"""NCP key file encryption: round trip, wrong password, tampering, migration and the locked state.
    python3 tests/test_ncp_crypto.py"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["DASHBOARD_DATA"] = tempfile.mkdtemp()

from backend import ncp   # noqa: E402

ncp.SCRYPT = {**ncp.SCRYPT, "n": 2 ** 10}   # fast for tests only
ACCOUNTS = [{"id": "aaaaaaaaaaaa", "name": "고객A", "access_key": "ncp_iam_AAAAAAAAAAAA", "secret_key": "ncp_iam_SECRETSECRETA", "servers": 3},
            {"id": "bbbbbbbbbbbb", "name": "고객B", "access_key": "ncp_iam_BBBBBBBBBBBB", "secret_key": "ncp_iam_SECRETSECRETB"}]


def raw_text():
    with open(ncp.NCP_FILE) as fh:
        return fh.read()


def expect(exc, fn, *args):
    try:
        fn(*args)
    except exc:
        return
    raise AssertionError(f"{fn.__name__} should raise {exc.__name__}")


# plain legacy file keeps working
ncp.save_accounts(ACCOUNTS)
assert ncp.load_accounts() == ACCOUNTS
assert ncp.encryption_status()["encrypted"] is False

# short master password is refused, file untouched
expect(ValueError, ncp.enable_encryption, "short")
assert "SECRETSECRETA" in raw_text()

# switch on: no key material left on disk, names and masked keys stay visible
ncp.enable_encryption("correct horse battery")
text = raw_text()
assert "SECRETSECRETA" not in text and "SECRETSECRETB" not in text and "ncp_iam_AAAAAAAAAAAA" not in text
assert oct(os.stat(ncp.NCP_FILE).st_mode & 0o777) == "0o600"
assert ncp.load_accounts() == ACCOUNTS                      # unlocked right after enabling
views = [ncp.public_view(a) for a in ncp.load_public()]
assert [v["name"] for v in views] == ["고객A", "고객B"] and all("●●●" in v["access_key"] for v in views)
assert all("secret_key" not in a and "enc" not in a for a in ncp.load_public())

# lock: names still listed, keys need the password
ncp.lock()
assert ncp.encryption_status() == {"encrypted": True, "locked": True, "min_password": ncp.MIN_PASSWORD}
expect(ncp.NcpLocked, ncp.load_accounts)
expect(ncp.NcpLocked, ncp.save_accounts, ACCOUNTS)
assert len(ncp.load_public()) == 2
expect(ValueError, ncp.unlock, "wrong password!!")
ncp.unlock("correct horse battery")
assert ncp.load_accounts() == ACCOUNTS

# saving while unlocked re-encrypts (new nonce) and still round-trips
before = json.loads(raw_text())["accounts"][0]["enc"]["n"]
ncp.save_accounts(ACCOUNTS + [{"id": "cccccccccccc", "name": "고객C", "access_key": "ncp_iam_CCCCCCCCCCCC", "secret_key": "ncp_iam_SECRETSECRETC"}])
assert json.loads(raw_text())["accounts"][0]["enc"]["n"] != before
assert [a["name"] for a in ncp.load_accounts()] == ["고객A", "고객B", "고객C"]
assert "SECRETSECRETC" not in raw_text()

# tampering is detected, and one account's ciphertext cannot be moved to another id
data = json.loads(raw_text())
data["accounts"][0]["enc"], data["accounts"][1]["enc"] = data["accounts"][1]["enc"], data["accounts"][0]["enc"]
with open(ncp.NCP_FILE, "w") as fh:
    json.dump(data, fh)
expect(RuntimeError, ncp.load_accounts)

# five wrong passwords in a row make the sixth attempt wait
ncp.lock()
for _ in range(5):
    expect(ValueError, ncp.unlock, "nope nope nope")
try:
    ncp.unlock("correct horse battery")
    raise AssertionError("should be throttled")
except ValueError as exc:
    assert "너무 많아요" in str(exc)

print("ncp crypto ok")
