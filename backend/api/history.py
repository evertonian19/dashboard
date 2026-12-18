"""History menu: short dated log lines, one list per top-level folder of the File menu."""
import uuid

from backend.db import db, now_iso, one_line

MAX_LINE = 500


class HistoryMixin:
    """History menu: short dated log lines, one list per top-level folder of the File menu."""

    def list_history(self, q):
        """Categories = top-level document folders. Entries of ?folder=ID, newest first."""
        folder_id = q.get("folder", [""])[0]
        with db() as conn:
            cats = [dict(r) for r in conn.execute(
                "SELECT f.id, f.name, (SELECT COUNT(*) FROM history h WHERE h.folder_id = f.id) AS count "
                "FROM folders f WHERE f.kind = 'document' AND f.parent_id IS NULL "
                "ORDER BY f.name COLLATE NOCASE")]
            if not any(c["id"] == folder_id for c in cats):   # 없거나 지워진 폴더는 첫 카테고리로
                folder_id = cats[0]["id"] if cats else ""
            entries = [dict(r) for r in conn.execute(
                "SELECT id, body, created_at FROM history WHERE folder_id = ? "
                "ORDER BY created_at DESC, rowid DESC", (folder_id,))] if folder_id else []
        self.send_json({"categories": cats, "selected": folder_id, "entries": entries})

    def create_history(self):
        data = self.read_json()
        if data is None:
            return
        body = one_line(data.get("body"), MAX_LINE)
        if not body:
            return self.fail(400, "내용을 입력해 주세요")
        folder_id = str(data.get("folder_id") or "")
        with db() as conn:
            if not conn.execute("SELECT 1 FROM folders WHERE id = ? AND kind = 'document' AND parent_id IS NULL",
                                (folder_id,)).fetchone():
                return self.fail(404, "없는 카테고리예요")
            row = {"id": uuid.uuid4().hex[:12], "folder_id": folder_id, "body": body, "created_at": now_iso()}
            conn.execute("INSERT INTO history (id, folder_id, body, created_at) "
                         "VALUES (:id, :folder_id, :body, :created_at)", row)
        self.send_json({"entry": {k: row[k] for k in ("id", "body", "created_at")}}, 201)
