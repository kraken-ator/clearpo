"""Synthetic buyer settings. All internal monetary arithmetic is integer paise."""

from pathlib import Path
import json, re
from datetime import datetime
from decimal import Decimal

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "policy.json").read_text())


def paise(v):
    return int(Decimal(str(v)) * 100)


def norm(s):
    return re.sub(
        r"[^a-z0-9]", "", s.lower().replace("private", "pvt").replace("limited", "ltd")
    )


def vendor_for(db, s):
    ids = {v for k, v in CFG["aliases"].items() if norm(k) == norm(s)}
    ids.update(
        r["id"]
        for r in db.execute("select * from vendors")
        if norm(r["name"]) == norm(s)
    )
    if len(ids) == 1:
        return db.execute("select * from vendors where id=?", (ids.pop(),)).fetchone()


def nearby(db, vid, d, run):
    # Only use generation evidence from the buyer-side fixture register.
    path = ROOT / "generation.json"
    if not path.exists():
        return
    times = json.loads(path.read_text())
    stamp = times.get(
        db.execute("select sha from runs where id=?", (run,)).fetchone()[0]
    )
    if not stamp:
        return

    def key(doc):
        return (
            doc.get("PO"),
            doc.get("Currency"),
            paise(doc["Total INR"]),
            sorted((r["item"], r["quantity"], paise(r["price"])) for r in doc["rows"]),
        )

    for row in db.execute(
        "select sha,result,id from runs where result is not null and id<>?", (run,)
    ):
        t = times.get(row["sha"])
        if not t:
            continue
        old = json.loads(row["result"])
        if old.get("status") not in ("Approved", "Partial"):
            continue
        f = old["fields"]
        if f["Invoice"] == d["Invoice"] or key(d) != key(f):
            continue
        if vendor_for(db, f["Vendor"])["id"] != vid:
            continue
        delta = abs(
            (datetime.fromisoformat(stamp) - datetime.fromisoformat(t)).total_seconds()
        )
        if delta <= CFG["seconds"]:
            return dict(other=row["id"], seconds=delta)


def seed(db):
    path = ROOT / "sandbox_orders.json"
    if not path.exists():
        return
    for po, items in json.loads(path.read_text()).items():
        db.execute(
            "insert into orders values(?,?,?,?,?,?,?)",
            (
                po,
                "APX",
                "open",
                "INR",
                sum(paise(p) * q for _, q, p, g in items) * 2,
                "mixed" if po == "MIX" else "18" if po == "TAX18" else "none",
                "express" if po == "SHIP" else "none",
            ),
        )
        db.execute(
            "insert into receipts values(?,?,?,?)",
            ("GR-" + po, po, "2026-12-25", "posted"),
        )
        for i, (prod, q, price, g) in enumerate(items, 1):
            line = "L%02d" % i
            db.execute(
                "insert into po_lines values(?,?,?,?,?)",
                (po, line, prod, q, str(price)),
            )
            if g:
                db.execute(
                    "insert into receipt_lines values(?,?,?,?,?)",
                    ("GR-" + po, line, po, line, g),
                )
