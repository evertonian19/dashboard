"""Files (Menus 2 and 4): upload, metadata, PDF conversion, download."""
import os
import re
import uuid
from urllib.parse import quote

from backend.config import FILES, INLINE_TYPES, KINDS, LISTED_KINDS, MAX_UPLOAD
from backend.db import db, now_iso, one_line, record
from backend.filenames import clean_name
from backend.pdf import PDF_SOURCES, convert_to_pdf
from backend.sanitize import MAX_JSON, MAX_TITLE

EDITABLE = (".txt", ".md", ".csv", ".xlsx")   # 대시보드 안에서 열어 고치고 저장할 수 있는 형식
MAX_GROUP = 60
MAX_DEPTH = 8


class FilesMixin:
    """Files (Menus 2 and 4): upload, metadata, PDF conversion, download."""

    def list_files(self, kind):
        if kind not in KINDS:
            return self.fail(400, "kind 값이 올바르지 않아요")
        with db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT id, kind, name, ext, size, created_at, title, note, folder_id FROM files "
                "WHERE kind = ? AND deleted_at IS NULL "
                "ORDER BY created_at DESC, rowid DESC", (kind,))]
            folders = [dict(r) for r in conn.execute(
                "SELECT id, name, parent_id, created_at FROM folders WHERE kind = ? ORDER BY name COLLATE NOCASE", (kind,))]
        self.send_json({"files": rows, "folders": folders})

    def upload(self, q):
        kind = q.get("kind", [""])[0]
        name = clean_name(q.get("name", [""])[0])
        ext = os.path.splitext(name)[1].lower()
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.fail(411, "파일 크기를 알 수 없어요")
        if kind not in KINDS:
            return self.fail(400, "kind 값이 올바르지 않아요")
        if not name or ext not in KINDS[kind]["ext"]:
            allowed = " ".join(e.lstrip(".") for e in KINDS[kind]["ext"])
            return self.fail(415, f"등록할 수 없는 형식이에요. 가능한 형식: {allowed}")
        if length <= 0:
            return self.fail(400, "빈 파일은 등록할 수 없어요")
        if length > MAX_UPLOAD:
            return self.fail(413, f"파일이 너무 커요 (최대 {MAX_UPLOAD // 1024 // 1024}MB)")

        folder_id = q.get("folder", [""])[0] or None
        if folder_id:
            with db() as conn:
                if not conn.execute("SELECT 1 FROM folders WHERE id = ? AND kind = ?", (folder_id, kind)).fetchone():
                    return self.fail(404, "없는 폴더예요")
        file_id = uuid.uuid4().hex[:12]
        final = os.path.join(FILES, file_id + ext)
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
        row = {"id": file_id, "kind": kind, "name": name, "ext": ext, "size": length, "created_at": now_iso(), "folder_id": folder_id}
        with db() as conn:
            conn.execute("INSERT INTO files (id, kind, name, ext, size, created_at, folder_id) "
                         "VALUES (:id, :kind, :name, :ext, :size, :created_at, :folder_id)", row)
            if kind in LISTED_KINDS:
                record(conn, "등록", kind, name)
        self.send_json({"file": row}, 201)

    def save_file_meta(self, file_id):
        """Title and description shown for an architecture entry (Menu 2)."""
        data = self.read_json()
        if data is None:
            return
        title = one_line(data.get("title"), MAX_TITLE)
        note = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(data.get("note") or "")).strip()
        if len(note) > 20000:
            return self.fail(400, "설명이 너무 길어요")
        with db() as conn:
            row = conn.execute("SELECT name FROM files WHERE id = ? AND deleted_at IS NULL", (file_id,)).fetchone()
            if not row:
                return self.fail(404, "삭제됐거나 없는 파일이에요")
            conn.execute("UPDATE files SET title = ?, note = ? WHERE id = ?", (title or None, note or None, file_id))
        self.send_json({"ok": True, "title": title or None, "note": note or None})

    def move_files(self):
        """Move the given files into a folder (folder_id null = top level)."""
        data = self.read_json()
        if data is None:
            return
        ids = data.get("ids")
        if not isinstance(ids, list) or not ids or len(ids) > 500 or not all(
                isinstance(i, str) and re.fullmatch(r"[0-9a-f]{12}", i) for i in ids):
            return self.fail(400, "옮길 파일을 선택해 주세요")
        folder_id = data.get("folder_id") or None
        with db() as conn:
            if folder_id and not conn.execute("SELECT 1 FROM folders WHERE id = ?", (folder_id,)).fetchone():
                return self.fail(404, "없는 폴더예요")
            marks = ",".join("?" * len(ids))
            cur = conn.execute(f"UPDATE files SET folder_id = ? WHERE id IN ({marks}) AND deleted_at IS NULL", [folder_id, *ids])
        self.send_json({"ok": True, "changed": cur.rowcount})

    # -- folders (documents menu) ------------------------------------------
    def _folder_ok(self, conn, kind, name, parent_id, skip_id=None):
        """Validate name and parent; returns an error message or None."""
        if not name:
            return "폴더 이름을 입력해 주세요"
        if parent_id:
            depth, cur = 1, parent_id
            while cur:
                row = conn.execute("SELECT parent_id, kind FROM folders WHERE id = ?", (cur,)).fetchone()
                if not row or row["kind"] != kind:
                    return "없는 폴더예요"
                if cur == skip_id:
                    return "폴더를 자기 안으로 옮길 수 없어요"
                cur, depth = row["parent_id"], depth + 1
            if depth > MAX_DEPTH:
                return f"폴더는 {MAX_DEPTH}단계까지만 만들 수 있어요"
        same = conn.execute("SELECT id FROM folders WHERE kind = ? AND name = ? AND parent_id IS ? AND id IS NOT ?",
                            (kind, name, parent_id, skip_id)).fetchone()
        return "같은 이름의 폴더가 이미 있어요" if same else None

    def create_folder(self):
        data = self.read_json()
        if data is None:
            return
        kind = data.get("kind") or "document"
        if kind not in KINDS:
            return self.fail(400, "kind 값이 올바르지 않아요")
        name, parent_id = one_line(data.get("name"), MAX_GROUP), data.get("parent_id") or None
        with db() as conn:
            err = self._folder_ok(conn, kind, name, parent_id)
            if err:
                return self.fail(409 if "이미" in err else 400, err)
            folder = {"id": uuid.uuid4().hex[:12], "kind": kind, "name": name, "parent_id": parent_id, "created_at": now_iso()}
            conn.execute("INSERT INTO folders (id, kind, name, parent_id, created_at) VALUES (:id, :kind, :name, :parent_id, :created_at)", folder)
        self.send_json({"folder": folder}, 201)

    def update_folder(self, folder_id):
        """Rename and/or move a folder (send "name" and/or "parent_id")."""
        data = self.read_json()
        if data is None:
            return
        with db() as conn:
            row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
            if not row:
                return self.fail(404, "없는 폴더예요")
            name = one_line(data["name"], MAX_GROUP) if "name" in data else row["name"]
            parent_id = (data.get("parent_id") or None) if "parent_id" in data else row["parent_id"]
            err = self._folder_ok(conn, row["kind"], name, parent_id, skip_id=folder_id)
            if err:
                return self.fail(409 if "이미" in err else 400, err)
            conn.execute("UPDATE folders SET name = ?, parent_id = ? WHERE id = ?", (name, parent_id, folder_id))
        self.send_json({"ok": True, "name": name, "parent_id": parent_id})

    def delete_folder(self, folder_id):
        """Delete the folder only: its files and sub-folders move up one level."""
        with db() as conn:
            row = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
            if not row:
                return self.fail(404, "이미 삭제됐거나 없는 폴더예요")
            conn.execute("UPDATE files SET folder_id = ? WHERE folder_id = ?", (row["parent_id"], folder_id))
            for sub in conn.execute("SELECT id, name FROM folders WHERE parent_id = ?", (folder_id,)).fetchall():
                name, n = sub["name"], 2   # 위 폴더에 같은 이름이 있으면 번호를 붙입니다
                while conn.execute("SELECT 1 FROM folders WHERE kind = ? AND name = ? AND parent_id IS ?", (row["kind"], name, row["parent_id"])).fetchone():
                    name, n = f"{sub['name']} ({n})", n + 1
                conn.execute("UPDATE folders SET parent_id = ?, name = ? WHERE id = ?", (row["parent_id"], name, sub["id"]))
            conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
        self.send_json({"ok": True})

    def file_to_pdf(self, file_id):
        """Convert a registered document and register the PDF next to it."""
        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), MAX_JSON))
        with db() as conn:
            row = conn.execute("SELECT * FROM files WHERE id = ? AND deleted_at IS NULL AND kind = 'document'",
                               (file_id,)).fetchone()
        source = os.path.join(FILES, file_id + row["ext"]) if row else ""
        if not row or not os.path.isfile(source):
            return self.fail(404, "파일을 찾을 수 없어요")
        if row["ext"] not in PDF_SOURCES:
            return self.fail(415, "이 형식은 PDF로 변환할 수 없어요")
        new_id = uuid.uuid4().hex[:12]
        target = os.path.join(FILES, new_id + ".pdf")
        try:
            convert_to_pdf(source, row["ext"], target)
        except RuntimeError as exc:
            return self.fail(422, str(exc))
        name = clean_name(os.path.splitext(row["name"])[0] + ".pdf")
        new = {"id": new_id, "kind": "document", "name": name, "ext": ".pdf",
               "size": os.path.getsize(target), "created_at": now_iso()}
        with db() as conn:
            conn.execute("INSERT INTO files (id, kind, name, ext, size, created_at) "
                         "VALUES (:id, :kind, :name, :ext, :size, :created_at)", new)
            record(conn, "변환", "document", name)
        self.send_json({"file": new}, 201)

    def save_content(self, file_id):
        """Overwrite a registered document with the edited bytes (in-browser editor)."""
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.fail(411, "파일 크기를 알 수 없어요")
        if length <= 0 or length > MAX_UPLOAD:
            return self.fail(400, "저장할 내용의 크기가 올바르지 않아요")
        with db() as conn:
            row = conn.execute("SELECT * FROM files WHERE id = ? AND deleted_at IS NULL AND kind = 'document'",
                               (file_id,)).fetchone()
        if not row or not os.path.isfile(os.path.join(FILES, file_id + row["ext"])):
            self.rfile.read(length)
            return self.fail(404, "파일을 찾을 수 없어요")
        if row["ext"] not in EDITABLE:
            self.rfile.read(length)
            return self.fail(415, "이 형식은 대시보드에서 편집할 수 없어요")
        data = self.rfile.read(length)
        if len(data) != length or (row["ext"] == ".xlsx" and data[:2] != b"PK"):
            return self.fail(400, "저장할 내용이 올바르지 않아요")
        final = os.path.join(FILES, file_id + row["ext"])
        tmp = final + ".part"
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, final)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        with db() as conn:
            conn.execute("UPDATE files SET size = ? WHERE id = ?", (length, file_id))
            record(conn, "수정", "document", row["name"])
        self.send_json({"ok": True, "size": length})

    def delete_file(self, file_id):
        with db() as conn:
            row = conn.execute("SELECT * FROM files WHERE id = ? AND deleted_at IS NULL", (file_id,)).fetchone()
            if not row:
                return self.fail(404, "이미 삭제됐거나 없는 파일이에요")
            conn.execute("UPDATE files SET deleted_at = ? WHERE id = ?", (now_iso(), file_id))
            record(conn, "삭제", row["kind"], row["name"])
        self.send_json({"ok": True})

    def raw_file(self, file_id, download):
        with db() as conn:
            row = conn.execute("SELECT * FROM files WHERE id = ? AND deleted_at IS NULL", (file_id,)).fetchone()
        path = os.path.join(FILES, file_id + row["ext"]) if row else ""
        if not row or not os.path.isfile(path):
            return self.fail(404, "파일을 찾을 수 없어요")
        inline = row["ext"] in INLINE_TYPES and not download
        ctype = INLINE_TYPES[row["ext"]] if inline else "application/octet-stream"
        disposition = "inline" if inline else "attachment"
        headers = {
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(row['name'])}",
            "Cache-Control": "no-cache",
        }
        if not (inline and row["ext"] == ".pdf"):
            # Uploaded content must never run as a page on this origin. (The browser's
            # PDF viewer refuses to open inside a sandbox, and PDFs cannot script the page.)
            headers["Content-Security-Policy"] = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"
        self.send_path(path, ctype, headers)
