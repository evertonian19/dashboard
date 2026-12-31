"""Song Lab menu: the final song of each day.

The songs are written by song-lab/lab.py on the cloud VM, so on the VM (the edge) they live in their own
SQLite file named by SONGS_DB; without SONGS_DB the normal dashboard database is used.
"""
import json
import os
import sqlite3

from backend.db import db

SONGS_DB = os.environ.get("SONGS_DB")

SCHEMA = """CREATE TABLE IF NOT EXISTS songs (
    id TEXT PRIMARY KEY, day TEXT NOT NULL, title TEXT NOT NULL, genre TEXT NOT NULL, concept TEXT,
    lyrics TEXT NOT NULL, suno_style TEXT NOT NULL, suno_exclude TEXT, detail TEXT, created_at TEXT NOT NULL)"""


def songs_db():
    if not SONGS_DB:
        return db()
    conn = sqlite3.connect(SONGS_DB, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    return conn


class SongsMixin:
    def list_songs(self):
        with songs_db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT id, day, title, genre, concept, lyrics, suno_style, suno_exclude, detail, created_at "
                "FROM songs ORDER BY day DESC, created_at DESC LIMIT 200")]
        for row in rows:
            try:
                row["detail"] = json.loads(row["detail"] or "{}")
            except ValueError:
                row["detail"] = {}
        self.send_json({"songs": rows})

    def delete_song(self, song_id):
        with songs_db() as conn:
            done = conn.execute("DELETE FROM songs WHERE id = ?", (song_id,)).rowcount
        if not done:
            return self.fail(404, "이미 삭제됐거나 없는 곡이에요")
        self.send_json({"ok": True})
