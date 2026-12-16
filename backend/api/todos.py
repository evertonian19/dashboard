"""Main-screen cards: todos, memos and favourite links."""
import re
import uuid
from datetime import datetime
from urllib.parse import urlparse

from backend.db import db, now_iso, one_line


class TodosMixin:
    """Main-screen cards: todos, memos and favourite links."""

    # -- todos, memos, links ------------------------------------------------
    def delete_row(self, table, row_id):
        with db() as conn:
            done = conn.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 항목이에요")
        self.send_json({"ok": True})

    def list_todos(self):
        with db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT id, title, due, priority, done, created_at, done_at FROM todos "
                "ORDER BY done, due IS NULL, due, priority DESC, created_at")]
        self.send_json({"todos": rows, "today": datetime.now().strftime("%Y-%m-%d")})

    @staticmethod
    def todo_fields(data, partial):
        """Validated column values from a todo request, or an error string."""
        out = {}
        if "title" in data or not partial:
            out["title"] = one_line(data.get("title"), 200)
            if not out["title"]:
                return "할 일을 입력해 주세요"
        if "due" in data:
            due = str(data.get("due") or "")
            if due and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
                return "날짜 형식이 올바르지 않아요"
            out["due"] = due or None
        if "priority" in data:
            if data.get("priority") not in (0, 1, 2):
                return "우선순위 값이 올바르지 않아요"
            out["priority"] = data["priority"]
        if "done" in data:
            out["done"] = int(bool(data["done"]))
            out["done_at"] = now_iso() if out["done"] else None
        return out

    def create_todo(self):
        data = self.read_json()
        if data is None:
            return
        fields = self.todo_fields(data, partial=False)
        if isinstance(fields, str):
            return self.fail(400, fields)
        row = {"id": uuid.uuid4().hex[:12], "due": None, "priority": 0, "created_at": now_iso(), **fields}
        with db() as conn:
            conn.execute("INSERT INTO todos (id, title, due, priority, created_at) "
                         "VALUES (:id, :title, :due, :priority, :created_at)", row)
        self.send_json({"todo": row}, 201)

    def update_todo(self, todo_id):
        data = self.read_json()
        if data is None:
            return
        fields = self.todo_fields(data, partial=True)
        if isinstance(fields, str):
            return self.fail(400, fields)
        if not fields:
            return self.fail(400, "바꿀 내용이 없어요")
        with db() as conn:
            done = conn.execute(f"UPDATE todos SET {', '.join(k + ' = ?' for k in fields)} WHERE id = ?",
                                (*fields.values(), todo_id)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 항목이에요")
        self.send_json({"ok": True})

    def list_ddays(self):
        with db() as conn:
            cats = [dict(r) for r in conn.execute("SELECT id, name FROM dday_categories ORDER BY created_at, rowid")]
            rows = [dict(r) for r in conn.execute(
                "SELECT id, title, date, category_id FROM ddays ORDER BY date, created_at, rowid")]
        known = {c["id"] for c in cats}
        for r in rows:
            if r["category_id"] not in known:
                r["category_id"] = None
        self.send_json({"ddays": rows, "categories": cats, "today": datetime.now().strftime("%Y-%m-%d")})

    def dday_fields(self):
        data = self.read_json()
        if data is None:
            return None
        title = one_line(data.get("title"), 60)
        date = str(data.get("date", "")).strip()
        try:
            day = datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            return self.fail(400, "날짜 형식이 올바르지 않아요")
        if not title:
            return self.fail(400, "제목을 입력해 주세요")
        if not 2000 <= day.year <= 2100:
            return self.fail(400, "날짜 범위가 올바르지 않아요")
        cat = str(data.get("category_id") or "") or None
        if cat:
            with db() as conn:
                if not conn.execute("SELECT 1 FROM dday_categories WHERE id = ?", (cat,)).fetchone():
                    return self.fail(404, "없는 카테고리예요")
        return title, date, cat

    def create_dday(self):
        fields = self.dday_fields()
        if not fields:
            return
        row = {"id": uuid.uuid4().hex[:12], "title": fields[0], "date": fields[1], "category_id": fields[2], "created_at": now_iso()}
        with db() as conn:
            conn.execute("INSERT INTO ddays (id, title, date, category_id, created_at) "
                         "VALUES (:id, :title, :date, :category_id, :created_at)", row)
        self.send_json({"dday": {k: row[k] for k in ("id", "title", "date", "category_id")}}, 201)

    def update_dday(self, dday_id):
        fields = self.dday_fields()
        if not fields:
            return
        with db() as conn:
            done = conn.execute("UPDATE ddays SET title = ?, date = ?, category_id = ? WHERE id = ?",
                                (*fields, dday_id)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 항목이에요")
        self.send_json({"ok": True})

    def dday_category_name(self):
        data = self.read_json()
        if data is None:
            return None
        name = one_line(data.get("name"), 30)
        return name or self.fail(400, "카테고리 이름을 입력해 주세요")

    def create_dday_category(self):
        name = self.dday_category_name()
        if not name:
            return
        row = {"id": uuid.uuid4().hex[:12], "name": name, "created_at": now_iso()}
        with db() as conn:
            if conn.execute("SELECT 1 FROM dday_categories WHERE name = ?", (name,)).fetchone():
                return self.fail(409, "이미 있는 카테고리예요")
            conn.execute("INSERT INTO dday_categories (id, name, created_at) VALUES (:id, :name, :created_at)", row)
        self.send_json({"category": {"id": row["id"], "name": name}}, 201)

    def rename_dday_category(self, cat_id):
        name = self.dday_category_name()
        if not name:
            return
        with db() as conn:
            if conn.execute("SELECT 1 FROM dday_categories WHERE name = ? AND id != ?", (name, cat_id)).fetchone():
                return self.fail(409, "이미 있는 카테고리예요")
            done = conn.execute("UPDATE dday_categories SET name = ? WHERE id = ?", (name, cat_id)).rowcount
        if not done:
            return self.fail(404, "없는 카테고리예요")
        self.send_json({"ok": True})

    def delete_dday_category(self, cat_id):
        """The D-days inside stay and move to 미분류."""
        with db() as conn:
            done = conn.execute("DELETE FROM dday_categories WHERE id = ?", (cat_id,)).rowcount
            conn.execute("UPDATE ddays SET category_id = NULL WHERE category_id = ?", (cat_id,))
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 카테고리예요")
        self.send_json({"ok": True})

    def list_memos(self):
        with db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT id, body, created_at, updated_at FROM memos ORDER BY created_at DESC, rowid DESC")]
        self.send_json({"memos": rows})

    def memo_body(self):
        data = self.read_json()
        if data is None:
            return None
        body = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(data.get("body", ""))).strip()
        if not body:
            return self.fail(400, "메모 내용을 입력해 주세요")
        if len(body) > 5000:
            return self.fail(400, "메모는 5000자까지 쓸 수 있어요")
        return body

    def create_memo(self):
        body = self.memo_body()
        if not body:
            return
        row = {"id": uuid.uuid4().hex[:12], "body": body, "created_at": now_iso(), "updated_at": now_iso()}
        with db() as conn:
            conn.execute("INSERT INTO memos (id, body, created_at, updated_at) "
                         "VALUES (:id, :body, :created_at, :updated_at)", row)
        self.send_json({"memo": row}, 201)

    def update_memo(self, memo_id):
        body = self.memo_body()
        if not body:
            return
        with db() as conn:
            done = conn.execute("UPDATE memos SET body = ?, updated_at = ? WHERE id = ?",
                                (body, now_iso(), memo_id)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 메모예요")
        self.send_json({"ok": True})

    def list_links(self):
        with db() as conn:
            folders = [dict(r) for r in conn.execute("SELECT id, name FROM link_folders ORDER BY created_at, rowid")]
            rows = [dict(r) for r in conn.execute(
                "SELECT id, title, url, folder_id, icon FROM links ORDER BY created_at, rowid")]
        known = {f["id"] for f in folders}
        for r in rows:   # 지워진 폴더를 가리키는 링크는 미분류로 보인다
            if r["folder_id"] not in known:
                r["folder_id"] = None
        self.send_json({"links": rows, "folders": folders})

    @staticmethod
    def clean_icon(raw):
        """빈 값(자동) · '@키'(내장 아이콘) · 짧은 글자/이모지. 잘못된 값은 False."""
        text = str(raw or "").strip()
        if not text:
            return None
        if text.startswith("@"):
            return text if re.fullmatch(r"@[a-z0-9-]{1,20}", text) else False
        text = one_line(text, 8)
        return text or None

    @staticmethod
    def clean_url(raw):
        url = str(raw or "").strip()
        if url and not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", url):
            url = "https://" + url
        return url if re.fullmatch(r"https?://[^\s\"<>]{1,2000}", url) else None

    def create_link_folder(self):
        data = self.read_json()
        if data is None:
            return
        name = one_line(data.get("name"), 30)
        if not name:
            return self.fail(400, "폴더 이름을 입력해 주세요")
        row = {"id": uuid.uuid4().hex[:12], "name": name, "created_at": now_iso()}
        with db() as conn:
            if conn.execute("SELECT 1 FROM link_folders WHERE name = ?", (name,)).fetchone():
                return self.fail(409, "같은 이름의 폴더가 이미 있어요")
            conn.execute("INSERT INTO link_folders (id, name, created_at) VALUES (:id, :name, :created_at)", row)
        self.send_json({"folder": {"id": row["id"], "name": name}}, 201)

    def rename_link_folder(self, folder_id):
        data = self.read_json()
        if data is None:
            return
        name = one_line(data.get("name"), 30)
        if not name:
            return self.fail(400, "폴더 이름을 입력해 주세요")
        with db() as conn:
            if conn.execute("SELECT 1 FROM link_folders WHERE name = ? AND id != ?", (name, folder_id)).fetchone():
                return self.fail(409, "같은 이름의 폴더가 이미 있어요")
            done = conn.execute("UPDATE link_folders SET name = ? WHERE id = ?", (name, folder_id)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 폴더예요")
        self.send_json({"ok": True})

    def delete_link_folder(self, folder_id):
        with db() as conn:   # 안의 즐겨찾기는 지우지 않고 미분류로 보낸다
            conn.execute("UPDATE links SET folder_id = NULL WHERE folder_id = ?", (folder_id,))
            done = conn.execute("DELETE FROM link_folders WHERE id = ?", (folder_id,)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 폴더예요")
        self.send_json({"ok": True})

    def update_link(self, link_id):
        data = self.read_json()
        if data is None:
            return
        sets, args = [], []
        if "title" in data:
            title = one_line(data.get("title"), 40)
            if not title:
                return self.fail(400, "이름을 입력해 주세요")
            sets.append("title = ?"); args.append(title)
        if "icon" in data:
            icon = self.clean_icon(data.get("icon"))
            if icon is False:
                return self.fail(400, "아이콘 값을 확인해 주세요")
            sets.append("icon = ?"); args.append(icon)
        if "url" in data:
            url = self.clean_url(data.get("url"))
            if not url:
                return self.fail(400, "주소를 확인해 주세요 (http 또는 https)")
            sets.append("url = ?"); args.append(url)
        with db() as conn:
            if "folder_id" in data:
                fid = data.get("folder_id") or None
                if fid is not None and not conn.execute("SELECT 1 FROM link_folders WHERE id = ?", (str(fid),)).fetchone():
                    return self.fail(400, "없는 폴더예요")
                sets.append("folder_id = ?"); args.append(fid)
            if not sets:
                return self.fail(400, "바꿀 내용이 없어요")
            done = conn.execute(f"UPDATE links SET {', '.join(sets)} WHERE id = ?", (*args, link_id)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 즐겨찾기예요")
        self.send_json({"ok": True})

    def create_link(self):
        data = self.read_json()
        if data is None:
            return
        url = str(data.get("url", "")).strip()
        if url and not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", url):
            url = "https://" + url
        if not re.fullmatch(r"https?://[^\s\"<>]{1,2000}", url):
            return self.fail(400, "주소를 확인해 주세요 (http 또는 https)")
        title = one_line(data.get("title"), 40) or urlparse(url).hostname or url
        folder_id = data.get("folder_id") or None
        icon = self.clean_icon(data.get("icon"))
        if icon is False:
            return self.fail(400, "아이콘 값을 확인해 주세요")
        row = {"id": uuid.uuid4().hex[:12], "title": title, "url": url, "created_at": now_iso(), "folder_id": folder_id, "icon": icon}
        with db() as conn:
            if folder_id is not None and not conn.execute("SELECT 1 FROM link_folders WHERE id = ?", (str(folder_id),)).fetchone():
                return self.fail(400, "없는 폴더예요")
            conn.execute("INSERT INTO links (id, title, url, created_at, folder_id, icon) VALUES (:id, :title, :url, :created_at, :folder_id, :icon)", row)
        self.send_json({"link": row}, 201)
