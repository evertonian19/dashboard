"""YouTube menu: connect the channel, upload the base video once, then audio + details -> video + lyrics captions."""
import os
import uuid
from urllib.parse import parse_qs, urlparse

from backend import youtube as yt
from backend.config import MAX_UPLOAD


class YouTubeMixin:
    def yt_status(self):
        self.send_json(yt.status())

    def yt_save_config(self):
        data = self.read_json()
        if data is None:
            return None
        cfg = yt.load()
        cid, secret = str(data.get("client_id", "")).strip(), str(data.get("client_secret", "")).strip()
        if cid:
            cfg["client_id"] = cid
        if secret:                      # blank keeps the saved secret
            cfg["client_secret"] = secret
        redirect = str(data.get("redirect_uri", "")).strip()
        if redirect:
            if not redirect.startswith("https://"):
                return self.fail(400, "리디렉션 주소는 https:// 로 시작해야 해요")
            cfg["redirect_uri"] = redirect
        if cid and cid != yt.load().get("client_id"):
            for k in ("refresh_token", "access_token", "access_expires", "channel"):
                cfg.pop(k, None)
        yt.save(cfg)
        return self.send_json(yt.status())

    def yt_auth(self):
        try:
            self.redirect(yt.auth_url())
        except yt.YouTubeError as exc:
            self.fail(400, str(exc))

    def yt_callback(self, q):
        if q.get("error"):
            return self.redirect("/#menu15?yt=denied")
        try:
            yt.finish_auth(q.get("code", [""])[0], q.get("state", [""])[0])
        except yt.YouTubeError as exc:
            return self.fail(400, str(exc))
        return self.redirect("/#menu15")

    def yt_disconnect(self):
        yt.disconnect()
        self.send_json(yt.status())

    def _yt_receive(self, q, exts, dest_dir, fixed_name=None):
        """Stream the raw request body to disk. Returns (id, path) or None after replying with an error."""
        name = os.path.basename(q.get("name", [""])[0])
        ext = os.path.splitext(name)[1].lower()
        if ext not in exts:
            self.fail(415, "올릴 수 없는 형식이에요. 가능한 형식: " + " ".join(e.lstrip(".") for e in exts))
            return None
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.fail(411, "파일 크기를 알 수 없어요")
            return None
        if length <= 0 or length > MAX_UPLOAD:
            self.fail(413, f"파일이 비었거나 너무 커요 (최대 {MAX_UPLOAD // 1024 // 1024}MB)")
            return None
        os.makedirs(dest_dir, exist_ok=True)
        fid = uuid.uuid4().hex[:12]
        final = fixed_name or os.path.join(dest_dir, fid + ext)
        tmp = final + ".part"
        remaining = length
        try:
            with open(tmp, "wb") as fh:
                while remaining:
                    chunk = self.rfile.read(min(remaining, 1 << 16))
                    if not chunk:
                        raise ConnectionError("upload interrupted")
                    fh.write(chunk)
                    remaining -= len(chunk)
            os.replace(tmp, final)
        except Exception:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        return fid, final

    def yt_upload_audio(self, q):
        got = self._yt_receive(q, yt.AUDIO_EXT, yt.INBOX)
        if got:
            self.send_json({"audio_id": got[0]})

    def yt_upload_base(self, q):
        if self._yt_receive(q, yt.VIDEO_EXT, yt.DIR, fixed_name=yt.BASE_VIDEO):
            self.send_json(yt.status())

    def yt_start(self):
        data = self.read_json()
        if data is None:
            return None
        form = {k: data.get(k, "") for k in ("title", "description", "tags", "lyrics", "language", "category")}
        form["privacy"] = data.get("privacy") if data.get("privacy") in ("public", "unlisted", "private") else "public"
        form["captions"] = bool(data.get("captions", True))
        try:
            job = yt.start_job(str(data.get("audio_id", "")), form)
        except yt.YouTubeError as exc:
            return self.fail(400, str(exc))
        return self.send_json({"job": job})
