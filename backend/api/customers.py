"""Customers (cloud inventory): collect a customer's NCP configuration and show the saved result."""
import json
import os
import uuid

from backend.config import FILES
from backend.db import db, now_iso, record
from backend.ncp import load_accounts, load_public
from backend.ncp_ai import summarize
from backend.ncp_arch import draw, to_drawio
from backend.ncp_inventory import collect


def _account(account_id, keys=False):
    """keys=True also needs the master password (NcpLocked while the key file is locked)."""
    return next((a for a in (load_accounts() if keys else load_public()) if a["id"] == account_id), None)


def _counts(inv):
    return {k: len(inv.get(k, [])) for k in ("servers", "storages", "snapshots", "images", "lbs", "publicips", "vpcs", "subnets", "dbs")}


class CustomersMixin:
    """Customers (cloud inventory): collect a customer's NCP configuration and show the saved result."""

    def list_customers(self):
        with db() as conn:
            saved = {r["account_id"]: r for r in conn.execute("SELECT account_id, collected_at, data FROM ncp_inventory")}
        rows = []
        for a in load_public():
            row = {"id": a["id"], "name": a["name"], "collected_at": None, "counts": None, "warnings": 0, "errors": 0, "warns": 0}
            if a["id"] in saved:
                inv = json.loads(saved[a["id"]]["data"])
                row.update(collected_at=saved[a["id"]]["collected_at"], counts=_counts(inv),
                           warnings=sum(1 for c in inv.get("checks", []) if c["level"] in ("warn", "error")),
                           errors=sum(1 for c in inv.get("checks", []) if c["level"] == "error"),
                           warns=sum(1 for c in inv.get("checks", []) if c["level"] == "warn"))
            rows.append(row)
        self.send_json({"customers": rows})

    def get_customer(self, account_id):
        acct = _account(account_id)
        if not acct:
            return self.fail(404, "없는 고객사예요")
        with db() as conn:
            row = conn.execute("SELECT * FROM ncp_inventory WHERE account_id = ?", (account_id,)).fetchone()
        inv = json.loads(row["data"]) if row else None
        self.send_json({"customer": {"id": acct["id"], "name": acct["name"]}, "inventory": inv,
                        "svg": draw(inv, acct["name"]) if inv else None, "drawio": to_drawio(inv, acct["name"]) if inv else None,
                        "summary": row["summary"] if row else None, "summary_at": row["summary_at"] if row else None})

    def collect_customer(self, account_id):
        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1024))
        acct = _account(account_id, keys=True)
        if not acct:
            return self.fail(404, "없는 고객사예요")
        inv = collect(acct)
        if len(inv["errors"]) >= 10:   # 거의 전부 실패 = 키·권한·네트워크 문제. 이전 수집 결과를 덮어쓰지 않는다
            first = next(iter(inv["errors"].values()))
            return self.fail(502, f"구성을 가져오지 못했어요: {first}")
        with db() as conn:
            conn.execute("INSERT INTO ncp_inventory (account_id, collected_at, data) VALUES (?, ?, ?) "
                         "ON CONFLICT(account_id) DO UPDATE SET collected_at = excluded.collected_at, data = excluded.data, summary = NULL, summary_at = NULL",
                         (account_id, inv["collected_at"], json.dumps(inv, ensure_ascii=False)))
            record(conn, "수집", "ncp", acct["name"])
        self.send_json({"customer": {"id": acct["id"], "name": acct["name"]}, "inventory": inv,
                        "svg": draw(inv, acct["name"]), "drawio": to_drawio(inv, acct["name"]), "summary": None, "summary_at": None})

    def summarize_customer(self, account_id):
        """Claude's written summary and review of the saved inventory (only when asked)."""
        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1024))
        acct = _account(account_id)
        if not acct:
            return self.fail(404, "없는 고객사예요")
        with db() as conn:
            row = conn.execute("SELECT data FROM ncp_inventory WHERE account_id = ?", (account_id,)).fetchone()
        if not row:
            return self.fail(409, "먼저 구성을 수집해 주세요")
        try:
            text = summarize(acct["name"], json.loads(row["data"]))
        except RuntimeError as exc:
            return self.fail(502, str(exc))
        at = now_iso()
        with db() as conn:
            conn.execute("UPDATE ncp_inventory SET summary = ?, summary_at = ? WHERE account_id = ?", (text, at, account_id))
        self.send_json({"summary": text, "summary_at": at})

    def save_customer_diagram(self, account_id):
        """Put the current architecture drawing into the 다이어그램 menu (same-day re-save replaces the file)."""
        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1024))
        acct = _account(account_id)
        if not acct:
            return self.fail(404, "없는 고객사예요")
        with db() as conn:
            row = conn.execute("SELECT data FROM ncp_inventory WHERE account_id = ?", (account_id,)).fetchone()
        if not row:
            return self.fail(409, "먼저 구성을 수집해 주세요")
        data = to_drawio(json.loads(row["data"]), acct["name"]).encode()
        name = f"{acct['name']}_클라우드_아키텍처_{now_iso()[:10]}.drawio"
        with db() as conn:
            same = conn.execute("SELECT id FROM files WHERE kind = 'diagram' AND name = ? AND deleted_at IS NULL", (name,)).fetchone()
            file_id = same["id"] if same else uuid.uuid4().hex[:12]
            with open(os.path.join(FILES, file_id + ".drawio"), "wb") as fh:
                fh.write(data)
            if same:
                conn.execute("UPDATE files SET size = ? WHERE id = ?", (len(data), file_id))
            else:
                conn.execute("INSERT INTO files (id, kind, name, ext, size, created_at) VALUES (?, 'diagram', ?, '.drawio', ?, ?)",
                             (file_id, name, len(data), now_iso()))
                record(conn, "등록", "diagram", name)
        self.send_json({"ok": True, "name": name, "file_id": file_id}, 201)
