"""Local receiving simulation. Only the matching engine can release funds."""

import json
import secrets
from contextlib import closing
from datetime import date, datetime, timezone
from ledger import connect, lines
from engine import revalidate
import operations


def gaps(db, result):
    if result.get("parent") or not (result["status"] == "Partial" or result.get("receipt_hold")):
        return []
    inv = db.execute(
        "SELECT id,po FROM invoices WHERE first_run=?", (result["id"],)
    ).fetchone()
    if not inv:
        return []
    billed = {}
    for row in result["lines"]:
        billed[row["id"]] = billed.get(row["id"], 0) + row["billed"]
    remaining = []
    for line in lines(db, inv["po"]):
        key = line["id"]
        if key not in billed:
            continue
        posted = db.execute(
            """SELECT coalesce(sum(qty),0) FROM allocations
            WHERE invoice=? AND line=? AND state IN ('approved','paid','reserved')""",
            (inv["id"], key),
        ).fetchone()[0]
        need = billed[key] - posted
        missing = min(need - line["available"], line["ordered"] - line["received"])
        if need > 0:
            remaining.append(
                dict(
                    line=key,
                    po=inv["po"],
                    name=line["name"],
                    pending=need,
                    available=line["available"],
                    received=line["received"],
                    maximum=max(0, missing),
                )
            )
    return remaining


def update(path, payload):
    rid = int(payload["run"])
    with closing(connect(path)) as db, db:
        operations.init(db)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT result FROM runs WHERE id=?", (rid,)).fetchone()
        if not row or not row[0]:
            raise ValueError
        r = json.loads(row[0])
        outstanding = gaps(db, r)
        if not outstanding:
            raise ValueError("No remaining units")
        if payload.get("recheck") is True:
            from rules import CFG
            contract=CFG["contracts"].get(outstanding[0]["po"],{})
            if not contract.get("invoice_split",CFG["invoice_split"]):
                ready=all(x["available"]>=x["pending"] for x in outstanding)
            elif not contract.get("quantity_split",CFG["quantity_split"]):
                ready=any(x["available"]>=x["pending"] for x in outstanding)
            else:
                ready=any(x["available"]>0 for x in outstanding)
            if not ready:
                return dict(id=rid, unchanged=True, approved=0)
        else:
            qty, key = payload["quantity"], payload["line"]
            ref = payload.get("receipt")
            if "receipt" not in payload:
                ref = "GRN-" + secrets.token_hex(8).upper()
            if (
                not isinstance(ref, str)
                or not 1 <= len(ref) <= 80
                or ref != ref.strip()
                or not ref.isprintable()
            ):
                raise ValueError
            line = next((x for x in outstanding if x["line"] == key), None)
            if (
                not line
                or ("receipt" not in payload and "expected_received" not in payload)
                or ("expected_received" in payload and
                    (type(payload["expected_received"]) is not int or payload["expected_received"] != line["received"]))
                or type(qty) is not int
                or not 1 <= qty <= line["maximum"]
                or payload.get("verified") is not True
            ):
                raise ValueError
            db.execute(
                "INSERT INTO receipts VALUES(?,?,?,'posted')",
                (ref, line["po"], date.today().isoformat()),
            )
            db.execute(
                "INSERT INTO receipt_lines VALUES(?,?,?,?,?)",
                (ref, "1", line["po"], key, qty),
            )
            prior = db.execute(
                "SELECT data FROM case_actions WHERE run=? ORDER BY id DESC LIMIT 1",
                (rid,),
            ).fetchone()
            case = json.loads(prior[0]) if prior else r["case"]
            at = datetime.now(timezone.utc).isoformat()
            item = dict(
                at=at,
                actor="Local AP reviewer",
                owner=case["owner"],
                state="Open",
                priority=case.get("priority", "Normal"),
                receipt=ref,
                line=key,
                quantity=qty,
                note=f"Verified synthetic GRN {ref} · {line['po']} / {key} · +{qty} units",
            )
            db.execute(
                "INSERT INTO case_actions(run,at,data) VALUES(?,?,?)",
                (rid, at, json.dumps(item)),
            )
    # The receipt is a durable fact. A failed match can be retried without reposting.
    result = revalidate(path, rid)
    if payload.get("recheck") is not True:
        result["posted_receipt"] = ref
    return result
