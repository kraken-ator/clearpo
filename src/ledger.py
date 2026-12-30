"""Local synthetic master data, immutable receipt postings and allocation history."""

import json
import sqlite3
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "clearpo-v02.sqlite"
VERSION = "0.5"
POLICIES = {
    "AUTH-001": "Gross invoice exceeds delegated authority. Request finance approval",
    "TIME-001": "Confirm near-simultaneous invoices with the supplier",
    "VEN-002": "Check conflicting supplier identifier",
    "TERM-001": "Verify payment terms with procurement",
    "ROUND-001": "Verify documented rounding within one rupee per calculation",
    "SPLIT-001": "Shared amounts or contract prevent a safe partial release",
    "FIX-001": "Analyst verified against supporting evidence",
    "DOC-001": "Use a complete single supported invoice with verified evidence",
    "INV-001": "Require mandatory fields and verified exact identifiers",
    "VEN-001": "Require an active vendor",
    "INV-002": "Reject an identical posted invoice",
    "INV-003": "Review changed details or invalid release links",
    "PO-002": "Require an open order belonging to the vendor",
    "PO-003": "Confirm missing order reference",
    "FX-001": "Verify contract currency, conversion permission and dated treasury rate",
    "MAT-001": "Match one product and all supplied SKUs exactly",
    "MAT-002": "Verify bundle components, unit price and available receipts",
    "GRN-001": "Require posted receipt evidence",
    "GRN-002": "Limit approval to uncommitted ordered and received units",
    "FIN-001": "Validate price against contract or approved change",
    "FIN-004": "Review lower price",
    "FIN-002": "Reconcile printed amounts and totals",
    "FIN-003": "Do not exceed cumulative PO authority",
    "FIN-005": "Require documented, authorized charges",
    "TAX-001": "Reconcile tax basis and amount with the order",
    "PAY-001": "Verified amount cleared under buyer policy",
}


def connect(path=DB):
    db = sqlite3.connect(path, timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version != 2:
            if (
                version
                or db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='runs'"
                ).fetchone()
            ):
                if db.execute("PRAGMA user_version").fetchone()[0] != 2:
                    raise ValueError("Use a separate empty v0.2 database")
                return db
            db.executescript("BEGIN IMMEDIATE;\n" + (ROOT / "schema.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] != 2:
                for table, rows in json.loads(
                    (ROOT / "orders.json").read_text()
                ).items():
                    names = ",".join(rows[0])
                    db.executemany(
                        f"INSERT INTO {table} ({names}) VALUES ({','.join(':' + k for k in rows[0])})",
                        rows,
                    )
                db.executemany(
                    "INSERT INTO policies VALUES(?,?,?)",
                    [(k, VERSION, v) for k, v in POLICIES.items()],
                )
                db.execute("PRAGMA user_version=2")
            db.commit()
        if (
            not db.execute(
                "select 1 from policies where version=?", (VERSION,)
            ).fetchone()
            or not db.execute(
                "select 1 from sqlite_master where name='policy_install'"
            ).fetchone()
        ):
            from rules import seed

            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "create table if not exists policy_install(version text primary key)"
                )
                if db.execute(
                    "insert or ignore into policy_install values(?)", (VERSION,)
                ).rowcount:
                    if not db.execute(
                        "select 1 from policy_install where version in ('0.3','0.4')"
                    ).fetchone():
                        seed(db)
                    from fx import install

                    if not db.execute("select 1 from policy_install where version='0.4'").fetchone():
                        install(db)
                    db.executemany(
                        "insert or ignore into policies values(?,?,?)",
                        [(k, VERSION, v) for k, v in POLICIES.items()],
                    )
        return db
    except Exception:
        db.close()
        raise


def receive(path, receipt, po, quantities, posted_on):
    """Local operator action. One immutable posting per GRN ID."""
    if (
        not receipt.strip()
        or not quantities
        or any(type(q) != int or q <= 0 for q in quantities.values())
    ):
        raise ValueError("Positive receipt quantities required")
    date.fromisoformat(posted_on)
    db = connect(path)
    try:
        with db:
            db.execute(
                "INSERT INTO receipts VALUES(?,?,?,'posted')", (receipt, po, posted_on)
            )
            db.executemany(
                "INSERT INTO receipt_lines VALUES(?,?,?,?,?)",
                [
                    (receipt, str(i), po, k, v)
                    for i, (k, v) in enumerate(quantities.items(), 1)
                ],
            )
    finally:
        db.close()


def lines(db, po):
    result = []
    for row in db.execute(
        "SELECT l.*,p.name FROM po_lines l JOIN products p ON p.id=l.product WHERE po=?",
        (po,),
    ):
        ids = (po, row["id"])
        grns = [
            dict(r)
            for r in db.execute(
                """SELECT receipt,qty,posted_on FROM receipt_lines l
          JOIN receipts r ON r.id=l.receipt WHERE l.po=? AND line=? AND status='posted'""",
                ids,
            )
        ]
        used = db.execute(
            """SELECT coalesce(sum(qty),0) FROM allocations WHERE po=? AND line=?
                            AND state IN ('approved','reserved','paid')""",
            ids,
        ).fetchone()[0]
        received = sum(g["qty"] for g in grns)
        result.append(
            dict(
                row,
                grns=grns,
                received=received,
                prior=used,
                available=max(0, min(row["ordered"], received) - used),
            )
        )
    return result
