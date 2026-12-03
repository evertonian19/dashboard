"""Claude usage: official limits plus token counts from local logs."""
import glob
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from backend.config import CLAUDE_DIR


# ---------------------------------------------------------------------------
# Claude usage
#
# Two sources, used together:
#   1. Official limits. Claude Code hands its status line the account's real
#      rate-limit state after every response (5-hour and 7-day used_percentage
#      and resets_at). ~/.claude/statusline-dashboard.py saves that to
#      USAGE_FILE. This is the only source for % and the true reset time.
#   2. Token counts, summed from Claude Code's local logs on this machine.
# Without (1) the window is estimated from the logs and labelled as such.
# ---------------------------------------------------------------------------
USAGE_FILE = os.environ.get("CLAUDE_USAGE_FILE", os.path.expanduser("~/.claude/dashboard-usage.json"))
CLAUDE_SETTINGS = os.environ.get("CLAUDE_SETTINGS_FILE", os.path.expanduser("~/.claude/settings.json"))
STATUS_WRAPPER = os.environ.get("CLAUDE_STATUSLINE_WRAPPER", os.path.expanduser("~/.claude/statusline-wrapper.sh"))
# A status line command that contains one of these still feeds the dashboard.
STATUS_MARKERS = ("statusline-wrapper.sh", "statusline-dashboard.py")
WINDOW = timedelta(hours=5)
_usage_lock = threading.Lock()
_log_cache = {}  # path -> {"pos": bytes already parsed, "seen": {(msg id, request id): entry}}


# ---------------------------------------------------------------------------
# Status line watchdog. The official limits only reach the dashboard through the
# Claude Code status line, so anything that replaces `statusLine` in settings.json
# (/hud, a plugin update, a manual edit) silently stops them. The watchdog notices
# and puts the wrapper (usage writer + claude-hud) back; it touches that one key only.
# ---------------------------------------------------------------------------
_health = {"status_line_ok": None, "repaired_at": None, "repair_error": None, "checked_at": None}
_sessions_cache = {"at": 0.0, "n": None}


def check_status_line(repair=True):
    """Check settings.json and restore the status line when it no longer feeds the dashboard."""
    _health["checked_at"] = time.time()
    try:
        with open(CLAUDE_SETTINGS, encoding="utf-8") as fh:
            before = fh.read()
        settings = json.loads(before)
    except (OSError, ValueError):
        return _health          # missing or half-written file: look again next time
    command = str((settings.get("statusLine") or {}).get("command") or "")
    if any(marker in command for marker in STATUS_MARKERS):
        _health.update(status_line_ok=True, repair_error=None)
        return _health
    _health["status_line_ok"] = False
    if not repair or not os.path.isfile(STATUS_WRAPPER):
        _health["repair_error"] = "상태줄이 대시보드 저장기를 거치지 않아요 (복구용 래퍼 없음)" if repair else None
        return _health
    try:
        with open(CLAUDE_SETTINGS, encoding="utf-8") as fh:   # re-read right before writing
            if fh.read() != before:
                return _health   # someone is editing it right now; try again next minute
        stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
        mode = os.stat(CLAUDE_SETTINGS).st_mode & 0o777
        with open(f"{CLAUDE_SETTINGS}.bak.{stamp}", "w", encoding="utf-8") as fh:
            fh.write(before)
        settings["statusLine"] = {"type": "command", "command": f"'{STATUS_WRAPPER}'"}
        tmp = f"{CLAUDE_SETTINGS}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(settings, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.chmod(tmp, mode)
        os.replace(tmp, CLAUDE_SETTINGS)   # atomic
        _health.update(status_line_ok=True, repaired_at=time.time(), repair_error=None)
        print(f"usage: statusLine was replaced ({command[:80]!r}); restored the dashboard wrapper", flush=True)
    except OSError as exc:
        _health["repair_error"] = f"상태줄을 되돌리지 못했어요: {exc}"
    return _health


def statusline_watchdog(every=60):
    while True:
        try:
            check_status_line()
        except Exception as exc:  # never let the watchdog die
            print(f"usage: watchdog error {exc}", flush=True)
        threading.Event().wait(every)


def _claude_sessions():
    """How many `claude` processes are running (cached for 30 s)."""
    now = time.time()
    if now - _sessions_cache["at"] < 30:
        return _sessions_cache["n"]
    count = 0
    try:
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                with open(f"/proc/{entry}/cmdline", "rb") as fh:
                    argv0 = fh.read().split(b"\0", 1)[0]
            except OSError:
                continue
            if os.path.basename(argv0) == b"claude":
                count += 1
    except OSError:
        count = None
    _sessions_cache.update(at=now, n=count)
    return count


def _load_usage_entries():
    """All assistant responses with token usage, oldest first.
    Log files only grow, so each call parses just the bytes added since the last one."""
    paths = glob.glob(os.path.join(CLAUDE_DIR, "**", "*.jsonl"), recursive=True)
    with _usage_lock:
        for gone in set(_log_cache) - set(paths):
            del _log_cache[gone]
        for path in paths:
            try:
                size = os.path.getsize(path)
                state = _log_cache.get(path)
                if state is None or size < state["pos"]:
                    state = _log_cache[path] = {"pos": 0, "seen": {}}
                if size == state["pos"]:
                    continue
                with open(path, "rb") as fh:
                    fh.seek(state["pos"])
                    chunk = fh.read()
            except OSError:
                continue
            end = chunk.rfind(b"\n") + 1  # leave a partially written last line for next time
            state["pos"] += end
            for raw in chunk[:end].splitlines():
                if b'"usage"' not in raw:
                    continue
                try:
                    d = json.loads(raw)
                    msg = d.get("message") or {}
                    usage = msg.get("usage")
                    if not usage or not d.get("timestamp"):
                        continue
                    ts = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00"))
                except (ValueError, AttributeError, TypeError):
                    continue
                # One response is logged once per content block; the copies are identical.
                state["seen"][(msg.get("id"), d.get("requestId"))] = {
                    "ts": ts,
                    "model": msg.get("model") or "unknown",
                    "input": int(usage.get("input_tokens") or 0),
                    "output": int(usage.get("output_tokens") or 0),
                    "cache_write": int(usage.get("cache_creation_input_tokens") or 0),
                    "cache_read": int(usage.get("cache_read_input_tokens") or 0),
                }
        merged = {}
        for state in _log_cache.values():
            merged.update(state["seen"])
        return sorted(merged.values(), key=lambda e: e["ts"])


def _totals(entries):
    t = {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0, "messages": len(entries)}
    models = {}
    for e in entries:
        for k in ("input", "output", "cache_write", "cache_read"):
            t[k] += e[k]
        models[e["model"]] = models.get(e["model"], 0) + e["input"] + e["output"] + e["cache_write"]
    # "tokens" leaves out cache reads: re-reading cached context is counted on every
    # turn and would otherwise swamp the figure (often 90%+ of the raw total).
    t["tokens"] = t["input"] + t["output"] + t["cache_write"]
    t["by_model"] = [{"model": m, "tokens": v} for m, v in sorted(models.items(), key=lambda kv: -kv[1])]
    return t


def _official_limits(now):
    try:
        with open(USAGE_FILE) as fh:
            snap = json.load(fh)
        captured = datetime.fromtimestamp(float(snap["captured_at"]), timezone.utc)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    out = {"captured_at": captured.astimezone().isoformat(timespec="seconds"),
           "age_seconds": max(0, int((now - captured).total_seconds()))}
    for key in ("five_hour", "seven_day"):
        win = (snap.get("rate_limits") or {}).get(key) or {}
        if win.get("used_percentage") is None or not win.get("resets_at"):
            continue
        reset = datetime.fromtimestamp(float(win["resets_at"]), timezone.utc)
        out[key] = {
            "used_percentage": float(win["used_percentage"]),
            "resets_at": reset.astimezone().isoformat(timespec="seconds"),
            # Past its reset time the saved percentage no longer applies.
            "expired": now >= reset,
            "_reset": reset,
        }
    return out if ("five_hour" in out or "seven_day" in out) else None


def claude_usage():
    entries = _load_usage_entries()
    now = datetime.now(timezone.utc)
    local = lambda dt: dt.astimezone().isoformat(timespec="seconds")
    limits = _official_limits(now)
    five = (limits or {}).get("five_hour")

    window = None
    if five and not five["expired"]:
        start = five["_reset"] - WINDOW
        # The window opens with its first request, which can be logged a few minutes
        # before the rounded start time implied by resets_at.
        inside = [e for e in entries if e["ts"] >= start - timedelta(minutes=10)]
        window = {"source": "official", "start": local(start), "reset": local(five["_reset"]), **_totals(inside)}
    elif not five:
        # No official data yet: estimate a window from the logs.
        blocks = []
        for e in entries:
            cur = blocks[-1] if blocks else None
            if cur is None or e["ts"] >= cur["start"] + WINDOW or e["ts"] - cur["last"] >= WINDOW:
                cur = {"start": e["ts"].replace(minute=0, second=0, microsecond=0), "entries": []}
                blocks.append(cur)
            cur["entries"].append(e)
            cur["last"] = e["ts"]
        if blocks and now < blocks[-1]["start"] + WINDOW:
            b = blocks[-1]
            window = {"source": "estimate", "start": local(b["start"]), "reset": local(b["start"] + WINDOW),
                      **_totals(b["entries"])}

    if limits:
        for key in ("five_hour", "seven_day"):
            limits.get(key, {}).pop("_reset", None)

    today = datetime.now().astimezone().date()
    days = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        days.append({"date": day.isoformat(),
                     "tokens": _totals([e for e in entries if e["ts"].astimezone().date() == day])["tokens"]})

    iso = lambda ts: datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds") if ts else None
    health = {"status_line_ok": _health["status_line_ok"], "repaired_at": iso(_health["repaired_at"]),
              "repair_error": _health["repair_error"], "sessions_running": _claude_sessions(),
              "snapshot_age_seconds": (limits or {}).get("age_seconds")}
    return {
        "health": health,
        "available": bool(entries) or bool(limits),
        "now": local(now),
        "limits": limits,
        "window": window,
        "today": _totals([e for e in entries if e["ts"].astimezone().date() == today]),
        "days": days,
        "last_message": local(entries[-1]["ts"]) if entries else None,
    }
