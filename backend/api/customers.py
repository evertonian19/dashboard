"""Customers (cloud inventory): collect a customer's NCP configuration and show the saved result."""
import json

from backend.db import db, now_iso, record
from backend.ncp import load_accounts, public_view
from backend.ncp_inventory import collect


def _account(account_id):
    return next((a for a in load_accounts() if a["id"] == account_id), None)


def _counts(inv):
    return {k: len(inv.get(k, [])) for k in ("servers", "storages", "snapshots", "images", "lbs", "publicips", "vpcs", "subnets", "dbs")}


class CustomersMixin:
    """Customers (cloud inventory): collect a customer's NCP configuration and show the saved result."""

    def list_customers(self):
        with db() as conn:
            saved = {r["account_id"]: r for r in conn.execute("SELECT account_id, collected_at, data FROM ncp_inventory")}
        rows = []
        for a in load_accounts():
            row = {"id": a["id"], "name": a["name"], "collected_at": None, "counts": None, "warnings": 0}
            if a["id"] in saved:
                inv = json.loads(saved[a["id"]]["data"])
                row.update(collected_at=saved[a["id"]]["collected_at"], counts=_counts(inv),
                           warnings=sum(1 for c in inv.get("checks", []) if c["level"] in ("warn", "error")))
            rows.append(row)
        self.send_json({"customers": rows})

    def get_customer(self, account_id):
        acct = _account(account_id)
        if not acct:
            return self.fail(404, "없는 고객사예요")
        with db() as conn:
            row = conn.execute("SELECT * FROM ncp_inventory WHERE account_id = ?", (account_id,)).fetchone()
        self.send_json({"customer": {"id": acct["id"], "name": acct["name"]},
                        "inventory": json.loads(row["data"]) if row else None,
                        "summary": row["summary"] if row else None, "summary_at": row["summary_at"] if row else None})

    def collect_customer(self, account_id):
        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1024))
        acct = _account(account_id)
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
        self.send_json({"customer": {"id": acct["id"], "name": acct["name"]}, "inventory": inv, "summary": None, "summary_at": None})
