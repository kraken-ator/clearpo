"""AP review operations. Never write an allocation directly."""

from datetime import datetime, timezone, date
import json, re
from copy import deepcopy
from extraction import MONEY, REQUIRED

FIELDS = [
    "Vendor",
    "Invoice",
    "Date",
    "PO",
    "Currency",
    "Total INR",
    "Tax",
    "Charges",
    "Buyer",
    "GSTIN",
    "Supplier ID",
    "Subtotal",
    "Basis",
    "Terms",
    "Reference",
    "Due",
    "Rounding",
]


def cleanfields(fields):
    if not isinstance(fields, dict) or not isinstance(fields.get("rows"), list):
        raise ValueError("Provide invoice fields and line items")
    if set(fields) - set(FIELDS + ["rows"]):
        raise ValueError("Unsupported field")
    out = {}
    for key in FIELDS:
        value = fields.get(key, "")
        if not isinstance(value, str) or len(value) > 200:
            raise ValueError("Invalid field")
        if not value.strip():
            continue
        if key in ("Total INR", "Tax", "Charges", "Subtotal"):
            if not re.fullmatch(MONEY, value, re.ASCII):
                raise ValueError("Invalid amount")
            value = value.replace(",", "")
        if key in ("Date", "Due") and date.fromisoformat(value).isoformat() != value:
            raise ValueError("Invalid date")
        if key == "Currency" and not re.fullmatch("[A-Z]{3}", value):
            raise ValueError("Currency code")
        out[key] = value
    out["rows"] = []
    for row in fields["rows"]:
        if not isinstance(row, dict) or set(row) - {
            "item",
            "sku",
            "quantity",
            "price",
            "amount",
        }:
            raise ValueError
        if (
            not isinstance(row.get("item"), str)
            or not row["item"].strip()
            or not re.fullmatch("[1-9][0-9]{0,7}", str(row["quantity"]))
        ):
            raise ValueError
        if row.get("sku") and not isinstance(row["sku"], str):
            raise ValueError
        r = dict(
            item=row["item"], sku=row.get("sku") or None, quantity=int(row["quantity"])
        )
        for key in ["price", "amount"]:
            if key == "amount" and not row.get(key):
                continue
            v = row[key]
            if not isinstance(v, str) or not re.fullmatch(MONEY, v, re.ASCII):
                raise ValueError
            r[key] = v.replace(",", "")
        out["rows"].append(r)
    if not 1 <= len(out["rows"]) <= 100 or not all(
        out.get(k) for k in (*REQUIRED, "Currency")
    ):
        raise ValueError
    return out


def apply_verified(doc, c):
    # Keep raw observations for audit. Composite pages and conflicting charges remain blocked.
    before = deepcopy(doc["fields"])
    fields = cleanfields(c["value"])
    doc["original_fields"] = before
    doc["original_issues"] = doc["issues"][:]
    doc["fields"] = fields
    doc["states"] = {k: "observed" for k in fields}
    doc["issues"] = [
        x
        for x in doc["issues"]
        if not x.startswith(
            (
                "Unparsed line:",
                "Missing or invalid line amount:",
                "Document title or supplier conflict",
                "Blank ",
            )
        )
    ]
    if len(doc["pages"]) != 1 or doc["pages"][0]["kind"] == "mixed":
        doc["issues"].append("Mixed or multiple pages require additional review")
    for k, v in fields.items():
        doc["evidence"].setdefault(k, []).append(
            dict(method="operator", value=v, prior=before.get(k), reason=c["reason"])
        )
    doc["correction"] = c


def editable(r):
    return (
        r.get("status") == "Review"
        and len(r.get("pages", [])) == 1
        and r["pages"][0]["kind"] != "mixed"
        and not r.get("parent")
        and (
            (r.get("correction") or {}).get("field") == "Fields"
            or (not r.get("correction") and r["reason"].split()[0] in ("INV-001", "DOC-001"))
        )
        and not r.get("recoverable")
        and (
            (r.get("correction") or {}).get("field") == "Fields"
            or r["pages"][0]["kind"] == "scan"
            or any(
                x.startswith(("Unparsed line:", "Missing or invalid line amount:"))
                for x in r["issues"]
            )
            or bool(r.get("azure"))
        )
    )


def init(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS case_actions(id INTEGER PRIMARY KEY, run INTEGER REFERENCES runs, at TEXT, data TEXT)"
    )


def model_dispute(db, rid):
    init(db)
    return next((a for (data,) in db.execute(
        "select data from case_actions where run=? order by id desc",(rid,))
        if (a:=json.loads(data)).get("different_product")),None)


def replaceable(r):
    return bool(r.get("status")=="Review" and not r.get("parent")
                and not r.get("receipt_hold") and not r.get("invoice_id")
                and not r.get("case",{}).get("resolved_by")
                and r["reason"].split()[0].split("-")[0] in {"MAT","FIN","TAX","TERM"}
                and all(r["fields"].get(k) for k in ("Vendor","Invoice","PO","Currency")))


def history(db):
    init(db)
    from exceptions_ap import gaps

    result = []
    closed = {}
    latest = {}
    for i, t, data in db.execute(
        "select id,at,result from runs where result is not null order by id desc"
    ):
        r = dict(json.loads(data), id=i, at=t)
        r["actions"] = [
            json.loads(x[0])
            for x in db.execute(
                "select data from case_actions where run=? order by id", (i,)
            )
        ]
        if r["actions"]:
            r["case"].update(r["actions"][-1])
        dispute=next((a for a in reversed(r["actions"]) if a.get("different_product")),None)
        if dispute:
            r["dispute"]=dispute
        parent = r.get("parent")
        source = r.get("correction", {}).get("source_run")
        if parent:
            latest.setdefault(parent, i)
            if r["status"] == "Approved":
                closed.setdefault(parent, i)
            r["case"].update(state="Linked", blocking=False)
        elif source:
            closed[source] = i
        if i in closed:
            r["case"].update(state="Resolved", blocking=False, resolved_by=closed[i])
        elif not parent and (r["status"] == "Partial" or r.get("receipt_hold")):
            r["outstanding"] = gaps(db, r)
            r["latest_check"] = latest.get(i)
            if any(g["pending"]>g["maximum"]+g["available"] for g in r["outstanding"]):
                if not any(not act.get("receipt") for act in r["actions"]):
                    r["case"]["owner"]="Procurement"
                r["case"]["action"]="Please review the excess quantity and request an order amendment or supplier credit."
        r["replaceable"]=replaceable(r)
        result.append(r)
    return result


def action(db, p):
    init(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        rid = int(p["run"])
        row = db.execute("select result from runs where id=?", (rid,)).fetchone()
        if not row:
            raise ValueError
        r = json.loads(row[0])
        last = db.execute(
            "SELECT data FROM case_actions WHERE run=? ORDER BY id DESC LIMIT 1", (rid,)
        ).fetchone()
        if (
            r.get("parent")
            or (last and json.loads(last[0])["state"] == "Resolved")
            or r["case"]["state"] != "Open"
        ):
            raise ValueError
        if any(
            (
                x.get("correction", {}).get("source_run") == rid
                or (x.get("parent") == rid and x["status"] == "Approved")
            )
            for x in (
                json.loads(t[0])
                for t in db.execute(
                    "select result from runs where id>? and result is not null", (rid,)
                )
            )
        ):
            raise ValueError
        if p.get("different_product") is True:
            choice=r.get("manual_product") or next((x for x in r.get("semantic",{}).get("results",[])
                if x.get("kind")=="product" and x.get("match") and x.get("choice")==p.get("choice")),None)
            evidence=p.get("evidence","")
            if (not choice or choice["choice"]!=p.get("choice") or r["status"]!="Review"
                    or r["reason"].split()[0]!="MAT-001" or len(r["fields"]["rows"])!=1
                    or not isinstance(evidence,str) or not 3<=len(evidence.strip())<=350
                    or model_dispute(db,rid)):
                raise ValueError
            p=dict(p,owner="Procurement",state="Escalated",
                   priority=(json.loads(last[0]) if last else r["case"]).get("priority","Normal"),
                   note=f'Different products confirmed. Invoice {r["fields"]["Invoice"]} lists {choice["source"]}. Order {r["fields"]["PO"]} lists {choice["match"]}. Evidence: {evidence.strip()}')
        owner = p["owner"]
        state = p["state"]
        priority = p["priority"]
        note = p["note"].strip()
        if (
            owner
            not in (
                "Accounts payable",
                "Receiving",
                "Finance",
                "Procurement",
                "Supplier",
            )
            or priority not in ("Normal", "High", "Urgent")
            or state not in ("Open", "Awaiting response", "Escalated", "Resolved")
            or not 3 <= len(note) <= 600
        ):
            raise ValueError
        if state == "Resolved" and r["case"]["blocking"]:
            raise ValueError
        at = datetime.now(timezone.utc).isoformat()
        item = dict(
            owner=owner,
            state=state,
            priority=priority,
            note=note,
            at=at,
            actor="Local AP reviewer",
        )
        if p.get("different_product") is True:
            item.update(different_product=True,evidence=evidence.strip())
        db.execute(
            "insert into case_actions(run,at,data) values(?,?,?)",
            (rid, at, json.dumps(item)),
        )
    return item


def procurement(db):
    """Read the same ledger as matching in a single consistent snapshot."""
    from ledger import lines

    def rows(sql, *args):
        return [dict(row) for row in db.execute(sql, args)]

    with db:
        db.execute("BEGIN")
        vendors = rows("SELECT * FROM vendors ORDER BY name")
        for v in vendors:
            v["skus"] = rows(
                """SELECT s.sku, s.product, p.name FROM vendor_skus s
                JOIN products p ON p.id=s.product WHERE s.vendor=? ORDER BY s.sku""",
                v["id"],
            )
        orders = rows("SELECT * FROM orders ORDER BY id")
        for order in orders:
            order["lines"] = lines(db, order["id"])
        receipts = rows("SELECT * FROM receipts ORDER BY posted_on DESC, id")
        for receipt in receipts:
            receipt["lines"] = rows(
                """SELECT r.line, r.qty, l.product, p.name FROM receipt_lines r
                JOIN po_lines l ON l.po=r.po AND l.id=r.line
                JOIN products p ON p.id=l.product WHERE r.receipt=? ORDER BY r.id""",
                receipt["id"],
            )
        return dict(vendors=vendors, orders=orders, receipts=receipts)
