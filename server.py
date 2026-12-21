#!/usr/bin/env python3
"""Personal dashboard backend. Standard library only.

    python3 server.py            # http://127.0.0.1:8080

Environment:
    python3 server.py set-login USERNAME   # set or change the login (asks for the password)

    HOST            bind address (default 127.0.0.1 - this machine only)
    PORT            port (default 8080)
    DASHBOARD_DATA  where the database and uploaded files live (default ./data)
    CLAUDE_DIR      Claude Code log directory (default ~/.claude/projects)
    CLAUDE_USAGE_FILE  official limit snapshot written by the Claude Code status line
"""
import getpass
import sys
import threading
from http.server import ThreadingHTTPServer

from backend.api.handler import Handler
from backend import totp
from backend.auth import add_user, new_recovery_codes, set_login, set_totp
from backend.bootstrap import init
from backend.config import BIND_EXTRA, DATA, EDGE_ALLOW, EDGE_TOKEN, EDGE_UPSTREAM, HOST, PORT, TOTP_ISSUER
from backend.jobs import housekeeping
from backend.mail import mail_poller
from backend.usage import statusline_watchdog


if __name__ == "__main__":
    if sys.argv[1:2] == ["set-login"]:
        if len(sys.argv) != 3 or not sys.argv[2].strip():
            sys.exit("usage: python3 server.py set-login USERNAME")
        first = getpass.getpass("새 비밀번호: ")
        if not first or first != getpass.getpass("한 번 더: "):
            sys.exit("비밀번호가 비어 있거나 서로 달라요. 바뀌지 않았습니다.")
        set_login(sys.argv[2].strip(), first)
        sys.exit(f"로그인 계정을 {sys.argv[2].strip()} (으)로 설정했어요. 기존 로그인은 모두 해제됩니다.")
    if sys.argv[1:2] == ["add-user"]:
        if len(sys.argv) != 3 or not sys.argv[2].strip():
            sys.exit("usage: python3 server.py add-user USERNAME")
        pw = getpass.getpass("비밀번호: ")
        if not pw or pw != getpass.getpass("한 번 더: "):
            sys.exit("비밀번호가 비어 있거나 서로 달라요.")
        add_user(sys.argv[2].strip(), pw)
        sys.exit(f"계정 {sys.argv[2].strip()} 을(를) 추가했어요. 모든 로그인은 해제됩니다.")
    if sys.argv[1:2] == ["recovery-codes"]:
        if len(sys.argv) != 3 or not sys.argv[2].strip():
            sys.exit("usage: python3 server.py recovery-codes USERNAME")
        try:
            codes = new_recovery_codes(sys.argv[2].strip())
        except RuntimeError as exc:
            sys.exit(str(exc))
        print("새 복구 코드예요. 인증 앱을 잃어버렸을 때 로그인 화면의 '인증 코드' 칸에 입력하면 한 번씩 쓸 수 있어요. 이전 코드는 모두 무효예요.")
        print("\n".join("  " + c for c in codes))
        sys.exit("안전한 곳(비밀번호 관리자 등)에 보관하고 이 화면은 지우세요.")
    if sys.argv[1:2] in (["set-totp"], ["clear-totp"]):
        if len(sys.argv) != 3 or not sys.argv[2].strip():
            sys.exit(f"usage: python3 server.py {sys.argv[1]} USERNAME")
        name = sys.argv[2].strip()
        try:
            if sys.argv[1] == "clear-totp":
                set_totp(name, None)
                sys.exit(f"{name} 의 2단계 인증을 껐어요. 모든 로그인은 해제됩니다.")
            secret = totp.new_secret()
            set_totp(name, secret)
        except RuntimeError as exc:
            sys.exit(str(exc))
        print(f"{name} 의 2단계 인증을 켰어요. 인증 앱(Google Authenticator 등)에 아래 키를 직접 입력하거나 주소를 QR로 만들어 등록하세요.")
        print(f"  키    : {secret}")
        print(f"  주소  : {totp.uri(secret, name, TOTP_ISSUER)}")
        print("복구 코드(인증 앱을 잃어버렸을 때 한 번씩 사용):")
        print("\n".join("  " + c for c in new_recovery_codes(name)))
        sys.exit("복구 코드는 안전한 곳에 보관하고 이 화면은 지우세요. 모든 로그인은 해제됩니다.")
    if EDGE_TOKEN and not EDGE_UPSTREAM and not EDGE_ALLOW:
        sys.exit("EDGE_TOKEN 을 쓰려면 EDGE_ALLOW(엣지의 Tailscale IP)도 정해야 해요.")
    if EDGE_UPSTREAM and not EDGE_TOKEN:
        sys.exit("EDGE_UPSTREAM 을 쓰려면 EDGE_TOKEN 도 필요해요.")
    init()
    if not EDGE_UPSTREAM:   # the edge holds no private data, so it runs none of the private background jobs
        threading.Thread(target=mail_poller, daemon=True).start()
        threading.Thread(target=housekeeping, daemon=True).start()
        threading.Thread(target=statusline_watchdog, daemon=True).start()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    httpd.daemon_threads = True
    for extra in BIND_EXTRA:   # e.g. the Tailscale address, so the edge can reach this machine
        try:
            more = ThreadingHTTPServer((extra, PORT), Handler)
        except OSError as exc:
            print(f"cannot listen on {extra}:{PORT}: {exc}", flush=True)
            continue
        more.daemon_threads = True
        threading.Thread(target=more.serve_forever, daemon=True).start()
        print(f"dashboard: also http://{extra}:{PORT}", flush=True)
    print(f"dashboard: http://{HOST}:{PORT}  (data: {DATA}){'  [edge -> ' + EDGE_UPSTREAM + ']' if EDGE_UPSTREAM else ''}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
