"""SQLite connection, schema and small helpers shared by every feature."""
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime

from backend.config import DB_PATH, FILES


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_schema():
    os.makedirs(FILES, exist_ok=True)
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS files (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
                ext TEXT NOT NULL, size INTEGER NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS folders (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
                parent_id TEXT, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
                action TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS files_kind ON files (kind, created_at);
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL,
                body_text TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS comments (
                id TEXT PRIMARY KEY, post_id TEXT NOT NULL, body TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS comments_post ON comments (post_id, created_at);
            CREATE TABLE IF NOT EXISTS categories (
                id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS todos (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, due TEXT, priority INTEGER NOT NULL DEFAULT 0,
                done INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, done_at TEXT
            );
            CREATE TABLE IF NOT EXISTS ddays (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, date TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS dday_categories (
                id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ncp_inventory (
                account_id TEXT PRIMARY KEY, collected_at TEXT NOT NULL, data TEXT NOT NULL,
                summary TEXT, summary_at TEXT
            );
            CREATE TABLE IF NOT EXISTS memos (
                id TEXT PRIMARY KEY, body TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS links (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS link_folders (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS vault_notes (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, salt TEXT NOT NULL, iv TEXT NOT NULL,
                data TEXT NOT NULL, iter INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS history (
                id TEXT PRIMARY KEY, folder_id TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS history_folder ON history (folder_id, created_at);
            CREATE TABLE IF NOT EXISTS songs (
                id TEXT PRIMARY KEY, day TEXT NOT NULL, title TEXT NOT NULL, genre TEXT NOT NULL, concept TEXT,
                lyrics TEXT NOT NULL, suno_style TEXT NOT NULL, suno_exclude TEXT, detail TEXT, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS logins (
                id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, ip TEXT NOT NULL,
                username TEXT NOT NULL, ok INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS logins_at ON logins (at);
            CREATE TABLE IF NOT EXISTS access_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, ip TEXT NOT NULL, country TEXT,
                method TEXT NOT NULL, path TEXT NOT NULL, status INTEGER NOT NULL, user TEXT, ua TEXT, ms INTEGER
            );
            CREATE INDEX IF NOT EXISTS access_log_at ON access_log (at);
            """
        )
        for table, column, decl in (("posts", "category_id", "TEXT"), ("posts", "deleted_at", "TEXT"),
                                    ("posts", "pinned", "INTEGER NOT NULL DEFAULT 0"),
                                    ("posts", "updated_at", "TEXT"), ("files", "deleted_at", "TEXT"),
                                    ("files", "title", "TEXT"), ("files", "note", "TEXT"), ("files", "grp", "TEXT"), ("files", "folder_id", "TEXT"),
                                    ("links", "folder_id", "TEXT"), ("links", "icon", "TEXT"), ("ddays", "category_id", "TEXT"),
                                    ("logins", "country", "TEXT"), ("logins", "ua", "TEXT"), ("logins", "reason", "TEXT"), ("sessions", "user", "TEXT")):
            if column not in [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
        # 예전 "묶음"(files.grp)을 최상위 폴더로 옮깁니다 (한 번만)
        for kind, name in conn.execute("SELECT DISTINCT kind, grp FROM files WHERE grp IS NOT NULL AND folder_id IS NULL").fetchall():
            row = conn.execute("SELECT id FROM folders WHERE kind = ? AND name = ? AND parent_id IS NULL", (kind, name)).fetchone()
            fid = row[0] if row else uuid.uuid4().hex[:12]
            if not row:
                conn.execute("INSERT INTO folders (id, kind, name, parent_id, created_at) VALUES (?, ?, ?, NULL, ?)", (fid, kind, name, now_iso()))
            conn.execute("UPDATE files SET folder_id = ? WHERE kind = ? AND grp = ? AND folder_id IS NULL", (fid, kind, name))


def record(conn, action, kind, name):
    conn.execute("INSERT INTO activity (at, action, kind, name) VALUES (?, ?, ?, ?)",
                 (now_iso(), action, kind, name))


def get_setting(conn, key, default=None):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    try:
        return json.loads(row["value"]) if row else default
    except ValueError:
        return default


def set_setting(conn, key, value):
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                 (key, json.dumps(value, ensure_ascii=False)))


def one_line(raw, limit):
    """Single-line text: control characters and runs of spaces collapsed, length capped."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(raw or ""))).strip()[:limit]
