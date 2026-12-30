"""Song Lab menu: the final song of each day (written by ~/song-lab/lab.py, which inserts rows directly)."""
import json

from backend.db import db


class SongsMixin:
    """Read API for the finished songs. Deleting goes through TodosMixin.delete_row."""

    def list_songs(self):
        with db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT id, day, title, genre, concept, lyrics, suno_style, suno_exclude, detail, created_at "
                "FROM songs ORDER BY day DESC, created_at DESC LIMIT 200")]
        for row in rows:
            try:
                row["detail"] = json.loads(row["detail"] or "{}")
            except ValueError:
                row["detail"] = {}
        self.send_json({"songs": rows})
