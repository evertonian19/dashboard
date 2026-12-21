"""TOTP checks against the RFC 6238 test vectors (standard library only): python3 tests/test_totp.py"""
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend import totp

SECRET = base64.b32encode(b"12345678901234567890").decode()   # the RFC's SHA-1 key
assert totp.code_at(SECRET, 59 // 30) == "287082"
assert totp.code_at(SECRET, 1111111109 // 30) == "081804"
assert totp.verify("u", SECRET, "287082", now=59)
assert not totp.verify("u", SECRET, "287082", now=59), "a code must work only once"
assert totp.verify("u", SECRET, "081804", now=1111111109 + 20)    # one step of drift is fine
assert not totp.verify("u", SECRET, "000000", now=2000000000)
assert not totp.verify("u", SECRET, "12345", now=59)
print("totp ok")
