"""YouTube upload: audio + looping base video -> mp4 (ffmpeg) -> videos.insert -> captions.insert (lyrics as SRT).

Only the standard library is used. The OAuth client (id/secret) and the refresh token live in data/youtube.json
(mode 600), never in git. Uploads run in a background thread; `JOBS` is what the menu polls.
"""
import http.client
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from backend.config import DATA

DIR = os.path.join(DATA, "youtube")
CFG = os.path.join(DATA, "youtube.json")
BASE_VIDEO = os.path.join(DIR, "base.mp4")
INBOX = os.path.join(DIR, "inbox")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl",
          "https://www.googleapis.com/auth/youtube.readonly"]
DEFAULT_REDIRECT = "https://www.everton.cloud/api/youtube/callback"
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac")
VIDEO_EXT = (".mp4", ".mov", ".webm", ".m4v", ".mkv")
JOBS = {}
_lock = threading.Lock()
_states = {}          # OAuth state -> expiry (CSRF check)


class YouTubeError(Exception):
    pass


# -- config ---------------------------------------------------------------------
def load():
    try:
        with open(CFG, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save(cfg):
    os.makedirs(DATA, exist_ok=True)
    tmp = CFG + ".part"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, CFG)


def tool(name):
    return shutil.which(name) or (os.path.join(os.path.expanduser("~/bin"), name) if os.path.exists(os.path.join(os.path.expanduser("~/bin"), name)) else None)


def status():
    cfg = load()
    return {
        "configured": bool(cfg.get("client_id") and cfg.get("client_secret")),
        "client_id": cfg.get("client_id", ""),
        "redirect_uri": cfg.get("redirect_uri") or DEFAULT_REDIRECT,
        "connected": bool(cfg.get("refresh_token")),
        "channel": cfg.get("channel"),
        "ffmpeg": bool(tool("ffmpeg") and tool("ffprobe")),
        "base_video": os.path.exists(BASE_VIDEO),
        "base_size": os.path.getsize(BASE_VIDEO) if os.path.exists(BASE_VIDEO) else 0,
        "jobs": sorted(JOBS.values(), key=lambda j: j["created"], reverse=True)[:10],
    }


# -- OAuth ----------------------------------------------------------------------
def _post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise YouTubeError(f"Google 인증 오류: {body[:300]}")


def auth_url():
    cfg = load()
    if not (cfg.get("client_id") and cfg.get("client_secret")):
        raise YouTubeError("먼저 Google OAuth 클라이언트 ID와 시크릿을 저장해 주세요")
    state = secrets.token_urlsafe(24)
    now = time.time()
    with _lock:
        for k in [k for k, v in _states.items() if v < now]:
            del _states[k]
        _states[state] = now + 600
    q = urllib.parse.urlencode({
        "client_id": cfg["client_id"], "redirect_uri": cfg.get("redirect_uri") or DEFAULT_REDIRECT, "response_type": "code",
        "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent", "state": state})
    return "https://accounts.google.com/o/oauth2/v2/auth?" + q


def finish_auth(code, state):
    with _lock:
        ok = _states.pop(state, 0) > time.time()
    if not ok:
        raise YouTubeError("인증 요청이 만료됐거나 올바르지 않아요. 다시 연결해 주세요")
    cfg = load()
    tok = _post_form("https://oauth2.googleapis.com/token", {
        "code": code, "client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
        "redirect_uri": cfg.get("redirect_uri") or DEFAULT_REDIRECT, "grant_type": "authorization_code"})
    if not tok.get("refresh_token"):
        raise YouTubeError("refresh token을 받지 못했어요. Google 계정 보안 설정에서 이 앱 접근을 지우고 다시 연결해 주세요")
    cfg["refresh_token"] = tok["refresh_token"]
    cfg["access_token"], cfg["access_expires"] = tok["access_token"], time.time() + tok.get("expires_in", 3600) - 60
    cfg["channel"] = None
    save(cfg)
    try:
        info = api("GET", "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true")
        cfg = load()
        cfg["channel"] = (info.get("items") or [{}])[0].get("snippet", {}).get("title")
        save(cfg)
    except YouTubeError:
        pass


def access_token():
    cfg = load()
    if not cfg.get("refresh_token"):
        raise YouTubeError("유튜브 계정이 연결돼 있지 않아요")
    if cfg.get("access_token") and cfg.get("access_expires", 0) > time.time():
        return cfg["access_token"]
    tok = _post_form("https://oauth2.googleapis.com/token", {
        "client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
        "refresh_token": cfg["refresh_token"], "grant_type": "refresh_token"})
    cfg["access_token"], cfg["access_expires"] = tok["access_token"], time.time() + tok.get("expires_in", 3600) - 60
    save(cfg)
    return cfg["access_token"]


def api(method, url, body=None, headers=None):
    h = {"Authorization": "Bearer " + access_token(), **(headers or {})}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json; charset=UTF-8"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raise YouTubeError(f"YouTube API 오류 {exc.code}: {exc.read().decode('utf-8', 'replace')[:400]}")


def disconnect():
    cfg = load()
    for k in ("refresh_token", "access_token", "access_expires", "channel"):
        cfg.pop(k, None)
    save(cfg)


# -- video + captions -------------------------------------------------------------
def duration(path):
    out = subprocess.run([tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=60)
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise YouTubeError("음원 길이를 읽지 못했어요 (올바른 오디오 파일인지 확인해 주세요)")


def make_video(audio, out):
    cmd = [tool("ffmpeg"), "-y", "-v", "error", "-stream_loop", "-1", "-i", BASE_VIDEO, "-i", audio,
           "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=3600)
    if r.returncode or not os.path.exists(out):
        raise YouTubeError("영상 합성에 실패했어요: " + (r.stderr or "")[-300:])


TS = re.compile(r"^\s*\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]\s*(.*)$")
TAG = re.compile(r"^\s*\[[^\]]*\]\s*$")


def _stamp(sec):
    ms = int(round(sec * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def lyrics_to_srt(text, total):
    """[mm:ss] lines keep their time; otherwise the lines are spread over the song (section tags like [Hook] are skipped)."""
    timed, plain = [], []
    for line in text.splitlines():
        m = TS.match(line)
        if m:
            frac = m.group(3)
            t = int(m.group(1)) * 60 + int(m.group(2)) + (int(frac) / 10 ** len(frac) if frac else 0)
            if m.group(4).strip():
                timed.append((t, m.group(4).strip()))
        elif line.strip() and not TAG.match(line):
            plain.append(line.strip())
    if timed and len(timed) >= len(plain):
        cues = sorted(timed)
    elif plain:
        lead = min(total * 0.04, 8.0)       # leave a short intro before the first line
        step = (total - lead - 1.0) / len(plain)
        cues = [(lead + i * step, line) for i, line in enumerate(plain)]
    else:
        return ""
    blocks = []
    for i, (start, line) in enumerate(cues):
        end = cues[i + 1][0] if i + 1 < len(cues) else total
        end = min(max(end - 0.05, start + 0.8), total)
        blocks.append(f"{i + 1}\n{_stamp(start)} --> {_stamp(end)}\n{line}\n")
    return "\n".join(blocks)


def _upload_video(path, meta):
    token = access_token()
    size = os.path.getsize(path)
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(meta).encode(), method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            session = resp.headers["Location"]
    except urllib.error.HTTPError as exc:
        raise YouTubeError(f"업로드를 시작하지 못했어요 {exc.code}: {exc.read().decode('utf-8', 'replace')[:400]}")
    u = urllib.parse.urlparse(session)
    conn = http.client.HTTPSConnection(u.netloc, timeout=600)
    try:
        with open(path, "rb") as fh:
            conn.request("PUT", u.path + "?" + u.query, body=fh, headers={"Content-Length": str(size), "Content-Type": "video/mp4"})
            resp = conn.getresponse()
            body = resp.read()
    finally:
        conn.close()
    if resp.status not in (200, 201):
        raise YouTubeError(f"영상 업로드 실패 {resp.status}: {body.decode('utf-8', 'replace')[:400]}")
    return json.loads(body)["id"]


def _upload_caption(video_id, srt, language, name):
    token = access_token()
    boundary = "cap" + uuid.uuid4().hex
    meta = json.dumps({"snippet": {"videoId": video_id, "language": language, "name": name, "isDraft": False}})
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n{srt}\r\n--{boundary}--").encode("utf-8")
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/captions?uploadType=multipart&part=snippet", data=body, method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": f"multipart/related; boundary={boundary}"})
    try:
        urllib.request.urlopen(req, timeout=120).read()
    except urllib.error.HTTPError as exc:
        raise YouTubeError(f"자막 업로드 실패 {exc.code}: {exc.read().decode('utf-8', 'replace')[:400]}")


def _set(job, **kw):
    with _lock:
        job.update(kw)


def run_job(job, audio, form):
    work = os.path.join(DIR, "work")
    os.makedirs(work, exist_ok=True)
    out = os.path.join(work, job["id"] + ".mp4")
    try:
        total = duration(audio)
        _set(job, step="영상 만드는 중 (음원 + 기본 영상)")
        make_video(audio, out)
        _set(job, step="유튜브에 올리는 중")
        tags = [t.strip() for t in re.split(r"[,\n]", form.get("tags", "")) if t.strip()][:30]
        meta = {"snippet": {"title": form["title"][:100], "description": form.get("description", "")[:5000], "tags": tags,
                            "categoryId": form.get("category") or "10", "defaultLanguage": form.get("language", "ko"),
                            "defaultAudioLanguage": form.get("language", "ko")},
                "status": {"privacyStatus": form.get("privacy", "public"), "selfDeclaredMadeForKids": False}}
        vid = _upload_video(out, meta)
        _set(job, video_id=vid, url="https://youtu.be/" + vid)
        srt = lyrics_to_srt(form.get("lyrics", ""), total) if form.get("captions", True) else ""
        if srt:
            _set(job, step="자막 올리는 중")
            try:
                _upload_caption(vid, srt, form.get("language", "ko"), "가사")
            except YouTubeError as exc:
                _set(job, caption_error=str(exc))
        _set(job, step="완료", state="done", finished=time.time())
    except Exception as exc:   # shown in the menu; the job never crashes the server
        _set(job, state="error", step="실패", error=str(exc), finished=time.time())
    finally:
        for p in (out, audio):
            try:
                os.remove(p)
            except OSError:
                pass


def start_job(audio_id, form):
    if not status()["connected"]:
        raise YouTubeError("유튜브 계정을 먼저 연결해 주세요")
    if not (tool("ffmpeg") and tool("ffprobe")):
        raise YouTubeError("서버에 ffmpeg가 없어요")
    if not os.path.exists(BASE_VIDEO):
        raise YouTubeError("기본 영상(프로필 영상)을 먼저 올려 주세요")
    if not re.fullmatch(r"[0-9a-f]{12}", audio_id or ""):
        raise YouTubeError("음원 파일을 먼저 올려 주세요")
    matches = [f for f in os.listdir(INBOX)] if os.path.isdir(INBOX) else []
    found = next((f for f in matches if f.startswith(audio_id + ".")), None)
    if not found:
        raise YouTubeError("올린 음원 파일을 찾을 수 없어요. 다시 올려 주세요")
    if not (form.get("title") or "").strip():
        raise YouTubeError("제목을 입력해 주세요")
    if any(j["state"] == "running" for j in JOBS.values()):
        raise YouTubeError("이미 진행 중인 업로드가 있어요. 끝난 뒤 다시 시도해 주세요")
    job = {"id": uuid.uuid4().hex[:12], "title": form["title"][:100], "state": "running", "step": "대기 중",
           "created": time.time(), "privacy": form.get("privacy", "public")}
    JOBS[job["id"]] = job
    threading.Thread(target=run_job, args=(job, os.path.join(INBOX, found), form), daemon=True).start()
    return job
