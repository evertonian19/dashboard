"""Two-machine setup. The edge (public site) keeps no private data: it serves the pages, handles login
(+ TOTP) and the public-data APIs itself, and forwards every other /api/ call to the backend over Tailscale.
The backend trusts a forwarded call only from EDGE_ALLOW and only with EDGE_TOKEN."""
import base64
import hashlib
import hmac
import http.client
import os
import re
from urllib.parse import urlparse

from backend.config import EDGE_ALLOW, EDGE_TOKEN, EDGE_UPSTREAM, MAX_UPLOAD, PUBLIC

# API calls the edge answers itself (public data, no secrets). Everything else under /api/ goes to the backend.
LOCAL_API = ("/api/session", "/api/login", "/api/logout", "/api/markets", "/api/rates", "/api/everton", "/api/observe/edge/", "/api/totp/", "/api/songs", "/api/songs/")
REQUEST_HEADERS = ("content-type", "x-requested-with", "range", "accept", "if-none-match")
SKIP_RESPONSE = {"connection", "keep-alive", "transfer-encoding", "set-cookie", "server", "date", "upgrade"}


def _security_headers():
    """Headers for the public site. The CSP allows only our own files plus the font CDN and the diagrams viewer;
    the one inline script in index.html is allowed by its hash, computed here so it never goes stale."""
    try:
        with open(os.path.join(PUBLIC, "index.html"), encoding="utf-8") as fh:
            inline = re.findall(r"<script>(.*?)</script>", fh.read(), re.S)
    except OSError:
        inline = []
    hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(code.encode()).digest()).decode() for code in inline)
    csp = ("default-src 'self'; script-src 'self' %s; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
           "font-src 'self' data: https://cdn.jsdelivr.net; img-src 'self' data: blob: https:; media-src 'self' blob:; "
           "object-src 'self'; frame-src 'self' https://viewer.diagrams.net; connect-src 'self'; base-uri 'self'; "
           "form-action 'self'; frame-ancestors 'self'" % hashes)
    return [("Strict-Transport-Security", "max-age=31536000; includeSubDomains"), ("Content-Security-Policy", csp),
            ("X-Frame-Options", "SAMEORIGIN"), ("Referrer-Policy", "strict-origin-when-cross-origin"),
            ("Permissions-Policy", "geolocation=(), camera=(), microphone=()"), ("X-Content-Type-Options", "nosniff")]


SECURITY_HEADERS = _security_headers() if EDGE_UPSTREAM else []


def is_edge():
    return bool(EDGE_UPSTREAM)


def is_local_api(path):
    return path in LOCAL_API or any(p.endswith("/") and path.startswith(p) for p in LOCAL_API)


class _Body:
    """The request body as a file-like object that ends after `left` bytes (the socket never reports EOF)."""
    def __init__(self, rfile, left):
        self.rfile, self.left = rfile, left

    def read(self, n=-1):
        n = self.left if n is None or n < 0 else min(n, self.left)
        chunk = self.rfile.read(n) if n else b""
        self.left -= len(chunk)
        return chunk


class EdgeMixin:
    def end_headers(self):
        for key, value in SECURITY_HEADERS:
            self.send_header(key, value)
        super().end_headers()

    def edge_trusted(self):
        """Backend side: is this a call forwarded by our own edge?"""
        token = self.headers.get("X-Edge-Token", "")
        return bool(EDGE_TOKEN and EDGE_ALLOW and token and self.client_address[0] in EDGE_ALLOW
                    and hmac.compare_digest(token.encode(), EDGE_TOKEN.encode()))

    def edge_forward(self):
        """Edge side: pass this (already logged-in) request to the backend and stream the answer back."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.fail(400, "요청 형식이 올바르지 않아요")
        if length < 0 or length > MAX_UPLOAD + (1 << 20):
            return self.fail(413, "내용이 너무 길어요")
        target = urlparse(EDGE_UPSTREAM)
        headers = {k: v for k, v in self.headers.items() if k.lower() in REQUEST_HEADERS}
        headers["X-Edge-Token"] = EDGE_TOKEN
        if length or self.command in ("POST", "PUT"):
            headers["Content-Length"] = str(length)
        conn = http.client.HTTPConnection(target.hostname, target.port or 80, timeout=120)
        try:
            conn.request(self.command, self.path, body=_Body(self.rfile, length) if length else None, headers=headers)
            resp = conn.getresponse()
        except OSError:
            return self.fail(502, "개인 데이터 서버(WSL)에 연결할 수 없어요. 꺼져 있거나 Tailscale이 끊겼을 수 있어요.")
        try:
            self.send_response(resp.status)
            for key, value in resp.getheaders():
                if key.lower() not in SKIP_RESPONSE:
                    self.send_header(key, value)
            if resp.getheader("Content-Length") is None:
                self.close_connection = True
            self.end_headers()
            while chunk := resp.read(1 << 16):
                self.wfile.write(chunk)
        finally:
            conn.close()
