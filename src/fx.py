"""Demo treasury quotes. No market data or external calls."""

from decimal import Decimal, ROUND_HALF_UP
from copy import deepcopy
import json
from pathlib import Path

FX = json.loads(Path(__file__).with_name("treasury.json").read_text())


def round_minor(amount, rate):
    return int(
        (Decimal(amount) * Decimal(rate)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    )


def quote(d):
    currency = d.get("Currency")
    if currency == "INR":
        return "1"
    return FX["quotes"].get(d.get("Date"), {}).get(currency)


def convert(doc):
    d = doc["fields"]
    if d.get("Currency") in ("INR", None):
        return
    rate = quote(d)
    doc["fx"] = dict(
        source=FX["source"],
        date=d.get("Date"),
        rate=rate,
        currency=d["Currency"],
        basis="Invoice currency",
        original=deepcopy(d),
    )
    if (
        not rate
        or doc["issues"]
        or any(
            doc["states"].get(k) != "observed"
            for k in ("Currency", "Date", "PO", "Total INR", "Tax", "Charges", "rows")
        )
    ):
        return
    if FX["cross"].get(d["PO"]) != d["Currency"]:
        return

    def change(v):
        return str(
            (Decimal(v) * Decimal(rate)).quantize(
                Decimal(".01"), rounding=ROUND_HALF_UP
            )
        )

    for key in ("Total INR", "Tax", "Subtotal", "Charges"):
        if key in d:
            d[key] = change(d[key])
    for row in d["rows"]:
        for key in ("price", "amount"):
            if key in row:
                row[key] = change(row[key])
    doc["fx"]["basis"] = "Contract-authorized conversion to INR"
    d["Currency"] = "INR"


def install(db):
    for po, (currency, price) in FX["orders"].items():
        db.execute(
            "INSERT INTO orders VALUES(?,?,?, ?,?,'none','none')",
            (po, "APX", "open", currency, price * 100 * 100),
        )
        db.execute("INSERT INTO po_lines VALUES(?, 'L01','X1',100,?)", (po, str(price)))
        db.execute(
            "INSERT INTO receipts VALUES(?,?,?,'posted')",
            ("GR-" + po, po, "2026-12-25"),
        )
        db.execute(
            "INSERT INTO receipt_lines VALUES(?,'1',?,'L01',100)", ("GR-" + po, po)
        )
