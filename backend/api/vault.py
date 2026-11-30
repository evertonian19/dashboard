"""암호 메모: 브라우저에서 암호화한 내용만 저장한다. 서버는 암호도 평문도 받지 않고 복호화하지 않는다."""
import re
import uuid

from backend.db import db, now_iso, one_line

B64 = re.compile(r"[A-Za-z0-9+/]+={0,2}")
MAX_DATA = 90000          # base64 길이 (원본 약 64KB)
ITER_MIN, ITER_MAX = 100_000, 5_000_000


class VaultMixin:
    """Encrypted short notes (title in clear, body ciphertext)."""

    def list_vault(self):
        with db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT id, title, created_at, updated_at FROM vault_notes ORDER BY updated_at DESC, rowid DESC")]
        self.send_json({"notes": rows})

    def get_vault(self, note_id):
        with db() as conn:
            row = conn.execute(
                "SELECT id, title, salt, iv, data, iter, created_at, updated_at FROM vault_notes WHERE id = ?",
                (note_id,)).fetchone()
        if not row:
            return self.fail(404, "이미 삭제됐거나 없는 암호 메모예요")
        self.send_json({"note": dict(row)})

    @staticmethod
    def vault_blob(data):
        """Validated ciphertext fields, or an error string."""
        out = {}
        for key, low, high in (("salt", 8, 64), ("iv", 8, 32), ("data", 24, MAX_DATA)):
            value = data.get(key)
            if not isinstance(value, str) or not (low <= len(value) <= high) or not B64.fullmatch(value):
                return "암호화된 내용 형식이 올바르지 않아요"
            out[key] = value
        it = data.get("iter")
        if not isinstance(it, int) or isinstance(it, bool) or not (ITER_MIN <= it <= ITER_MAX):
            return "암호화 설정이 올바르지 않아요"
        out["iter"] = it
        return out

    def create_vault(self):
        data = self.read_json()
        if data is None:
            return
        title = one_line(data.get("title"), 60)
        if not title:
            return self.fail(400, "제목을 입력해 주세요")
        blob = self.vault_blob(data)
        if isinstance(blob, str):
            return self.fail(400, blob)
        now = now_iso()
        row = {"id": uuid.uuid4().hex[:12], "title": title, "created_at": now, "updated_at": now, **blob}
        with db() as conn:
            conn.execute("INSERT INTO vault_notes (id, title, salt, iv, data, iter, created_at, updated_at) "
                         "VALUES (:id, :title, :salt, :iv, :data, :iter, :created_at, :updated_at)", row)
        self.send_json({"note": {"id": row["id"], "title": title, "updated_at": now}}, 201)

    def update_vault(self, note_id):
        """제목만 바꾸거나, 새로 암호화한 내용(암호 변경 포함)으로 통째로 교체한다."""
        data = self.read_json()
        if data is None:
            return
        sets, args = ["updated_at = ?"], [now_iso()]
        if "title" in data:
            title = one_line(data.get("title"), 60)
            if not title:
                return self.fail(400, "제목을 입력해 주세요")
            sets.append("title = ?"); args.append(title)
        if "data" in data:
            blob = self.vault_blob(data)
            if isinstance(blob, str):
                return self.fail(400, blob)
            for key in ("salt", "iv", "data", "iter"):
                sets.append(f"{key} = ?"); args.append(blob[key])
        if len(sets) == 1:
            return self.fail(400, "바꿀 내용이 없어요")
        with db() as conn:
            done = conn.execute(f"UPDATE vault_notes SET {', '.join(sets)} WHERE id = ?", (*args, note_id)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 암호 메모예요")
        self.send_json({"ok": True})
