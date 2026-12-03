#!/usr/bin/env python3
"""Claude Code status line (dashboard usage writer).

Claude Code passes session data as JSON on stdin after every response. For
Pro/Max subscribers that includes the account's real rate-limit usage
(`rate_limits`). This script merges it into ~/.claude/dashboard-usage.json for
the dashboard (~/dashboard) and prints a one-line summary.

Several Claude sessions run at once and all write the same file, so every write
is serialized with a lock and merged per window instead of overwritten:
  - a window the new payload lacks is kept while it is still running,
  - the same window keeps the larger percentage (usage only grows inside a window),
  - a newer window (later resets_at) replaces an older one, a stale session's
    older window never replaces a newer one.
Each write is logged to dashboard-usage.log (last 300 lines) for diagnosis.
Set CLAUDE_USAGE_FILE to use another path (tests).
"""
import fcntl
import json
import os
import sys
import time

OUT = os.environ.get("CLAUDE_USAGE_FILE") or os.path.expanduser("~/.claude/dashboard-usage.json")
LOG = os.path.splitext(OUT)[0] + ".log"
KEEP_LOG_LINES = 300
WINDOWS = ("five_hour", "seven_day")
SAME_WINDOW_SECONDS = 60   # resets_at can jitter by a few seconds between sessions


def _valid(win):
    try:
        return win.get("used_percentage") is not None and float(win["resets_at"]) > 0
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def merge(old, new, now):
    """(merged rate_limits, accepted) where accepted says a new window was taken."""
    merged, accepted = {}, False
    for key in WINDOWS:
        o, n = (old or {}).get(key) or {}, (new or {}).get(key) or {}
        o_live = _valid(o) and float(o["resets_at"]) > now
        n_ok = _valid(n)
        if n_ok and not o_live:
            pick, took = n, True
        elif o_live and not n_ok:
            pick, took = o, False
        elif n_ok and o_live:
            ro, rn = float(o["resets_at"]), float(n["resets_at"])
            if abs(rn - ro) <= SAME_WINDOW_SECONDS:      # same window: keep the larger usage
                pick = dict(n)
                pick["used_percentage"] = max(float(o["used_percentage"]), float(n["used_percentage"]))
                took = True
            elif rn > ro:                                 # a newer window began
                pick, took = n, True
            else:                                         # a stale session's older window
                pick, took = o, False
        else:
            continue
        merged[key] = pick
        accepted = accepted or took
    return merged, accepted


def _trim_log():
    try:
        if os.path.getsize(LOG) < 64 * 1024:
            return
        with open(LOG, encoding="utf-8") as fh:
            lines = fh.readlines()[-KEEP_LOG_LINES:]
        with open(LOG, "w", encoding="utf-8") as fh:
            fh.writelines(lines)
    except OSError:
        pass


def save(data, limits):
    now = time.time()
    sid = str(data.get("session_id") or "")[:8] or "-"
    model = (data.get("model") or {}).get("display_name") or "-"
    got = ",".join(f"{k}={(limits.get(k) or {}).get('used_percentage')}" for k in WINDOWS if limits.get(k)) or "none"
    verdict = "skipped"
    try:
        with open(OUT + ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                with open(OUT) as fh:
                    old = json.load(fh)
            except (OSError, ValueError):
                old = {}
            if limits:
                merged, accepted = merge(old.get("rate_limits"), limits, now)
                if merged:
                    snapshot = {"captured_at": now if accepted else old.get("captured_at", now),
                                "rate_limits": merged,
                                "model": model if accepted else old.get("model")}
                    tmp = f"{OUT}.{os.getpid()}.tmp"
                    with open(tmp, "w") as fh:
                        json.dump(snapshot, fh)
                    os.replace(tmp, OUT)  # atomic: readers never see a half-written file
                    verdict = "saved" if accepted else "kept-old"
            with open(LOG, "a", encoding="utf-8") as fh:
                fh.write(f"{time.strftime('%F %T', time.localtime(now))} {sid} {model} got[{got}] {verdict}\n")
            _trim_log()
    except OSError:
        pass


try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

limits = data.get("rate_limits") or {}
save(data, limits)

parts = []
model = (data.get("model") or {}).get("display_name")
if model:
    parts.append(model)
for key, label in (("five_hour", "5h"), ("seven_day", "7d")):
    win = limits.get(key) or {}
    pct = win.get("used_percentage")
    if pct is None:
        continue
    text = f"{label} {pct:.0f}%"
    if key == "five_hour" and win.get("resets_at"):
        text += time.strftime(" (%H:%M 초기화)", time.localtime(win["resets_at"]))
    parts.append(text)
print(" · ".join(parts))
