"""TOTP (RFC 6238) with the standard library: 6 digits, 30 second steps, SHA-1 (what authenticator apps expect)."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP = 30
_last_used = {}   # username -> last accepted counter, so a code works only once


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def uri(secret, username, issuer):
    label = quote(f"{issuer}:{username}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period={STEP}"


def code_at(secret, counter):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 15
    return "%06d" % ((struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000)


def verify(username, secret, code, now=None):
    """True for the current code or one step either side (clock drift), once per code."""
    code = "".join(str(code).split())
    if len(code) != 6 or not code.isdigit():
        return False
    counter = int((time.time() if now is None else now) // STEP)
    for c in (counter - 1, counter, counter + 1):
        if hmac.compare_digest(code_at(secret, c), code):
            if c <= _last_used.get(username, -1):
                return False
            _last_used[username] = c
            return True
    return False
