from fx import quote, round_minor
from rules import CFG, vendor_for, nearby
from datetime import date, timedelta
import json, re
from decimal import Decimal
from itertools import combinations

from extraction import REQUIRED
from ledger import POLICIES, lines


def paise(value):
    return int(Decimal(value) * 100)


def amount(n):
    return n // 100 if n % 100 == 0 else format(Decimal(n) / 100, ".2f")


def decide(db, doc, run, parent, emit):
    d = doc["fields"]
    rate_inr = quote(d)
    unit = d.get("Currency", "INR")
    states = doc["states"]
    rows = d.get("rows", [])
    original_exists = False
    failures = []
    decisions = []
    evaluated = set()
    tier = "exact"
    manual_product = None
    clarification = 0
    deltas = []
    due = None

    def check(code, ok, **facts):
        evaluated.add(code)
        state = "unknown" if ok is None else "passed" if ok else "failed"
        emit("Check", state, code, **facts)
        if not ok:
            failures.append(code)
        return ok

    def finish(status="Review", code=None, approved=0, held=None, **extra):
        for policy in POLICIES:
            if policy not in evaluated:
                emit(
                    "Check",
                    "skipped",
                    policy,
                    reason="Not applicable or prerequisite unavailable",
                )
        key = code or failures[0]
        r = dict(
            approved_inr=amount(round_minor(approved, rate_inr)) if rate_inr else 0,
            identity=tier if decisions else "unresolved",
            rounding=deltas,
            due=due,
            authority=CFG["gross_limit_inr"],
            clarification=amount(clarification) if approved else 0,
            status=status,
            reason=key + " · " + POLICIES[key],
            approved=amount(approved),
            lines=decisions,
            blockers=list(dict.fromkeys(failures)),
            **extra,
        )
        if key=="MAT-001" and manual_product and status=="Review" and not parent:
            r["manual_product"]=manual_product
        if held is not None:
            r["held"] = amount(held)
        elif (
            status == "Review"
            and parent is None
            and not original_exists
            and states.get("Total INR") == "observed"
            and not doc["issues"]
            and (
                "FIN-002" not in failures
                or (
                    not d.get("Basis")
                    and states.get("rows") == "observed"
                    and states.get("Tax") == "observed"
                    and states.get("Charges") == "observed"
                    and sum(r["quantity"] * paise(r["price"]) for r in rows)
                    + paise(d["Tax"])
                    + paise(d["Charges"])
                    == paise(d["Total INR"])
                )
            )
        ):
            r["held"] = amount(paise(d["Total INR"]))
        return r

    if "Currency labels conflict" in doc["issues"]:
        check("FX-001", False, labels="Conflicting currencies")
    check(
        "DOC-001",
        not doc["issues"],
        issues=doc["issues"],
        pages=[p["kind"] for p in doc["pages"]],
    )
    gaps = {
        k: v for k, v in states.items() if v != "observed" and (k in REQUIRED or k in d)
    }
    check("INV-001", None if gaps else True, gaps=gaps)
    check(
        "FX-001",
        bool(rate_inr) if "Currency" in d else None,
        currency=d.get("Currency"),
        fx_rate=rate_inr,
    )
    if "INV-001" in failures or "DOC-001" in failures or "FX-001" in failures:
        if (
            len(doc["pages"]) == 1
            and doc["pages"][0]["kind"] == "scan"
            and "INV-001" in failures
        ):
            return finish(code="INV-001")
        return finish()
    total = paise(d["Total INR"])

    def reconcile(label, expected, observed):
        delta = observed - expected
        if delta:
            deltas.append(dict(level=label, paise=delta))
        ok = delta == 0 or (
            d.get("Rounding") == "Nearest INR"
            and abs(delta) * Decimal(rate_inr) <= CFG["rounding_paise"]
        )
        check(
            "FIN-002",
            ok,
            level=label,
            expected=amount(expected),
            observed=amount(observed),
            delta_paise=delta,
        )
        return observed

    subtotal = 0
    for index, row in enumerate(rows, 1):
        expected = row["quantity"] * paise(row["price"])
        subtotal += reconcile(
            str(index), expected, paise(row["amount"]) if "amount" in row else expected
        )
    if "Subtotal" in d:
        subtotal = reconcile("subtotal", subtotal, paise(d["Subtotal"]))
    tax = paise(d["Tax"])
    fee = paise(d["Charges"])
    vendor = vendor_for(db, d["Vendor"])
    if not check(
        "VEN-001", bool(vendor and vendor["status"] == "active"), vendor=d["Vendor"]
    ):
        return finish()
    vid = vendor["id"]
    if "GSTIN" in d and not check(
        "VEN-002", CFG.get("vendor_gstin", {}).get(vid) == d["GSTIN"],
        gstin=d["GSTIN"],
    ):
        return finish()
    if "Supplier ID" in d and not check(
        "VEN-002",
        CFG["vendor_ids"].get(vid) == d["Supplier ID"],
        observed=d["Supplier ID"],
    ):
        return finish()
    original = db.execute(
        "SELECT * FROM invoices WHERE vendor=? AND number=?", (vid, d["Invoice"])
    ).fetchone()
    # Compare semantic money values, leaving identifier strings untouched.
    canonical = dict(d, rows=[dict(r, price=paise(r["price"])) for r in rows])
    for key in ("Total INR", "Tax", "Charges"):
        canonical[key] = paise(d[key])
    if doc.get("fx") and unit == "INR":
        canonical["source"] = doc["fx"]["original"]
    details = json.dumps(canonical, sort_keys=True)
    original_exists = bool(original)
    same = bool(original and original["details"] == details)
    first = original["first_run"] if original else None
    if parent is not None:
        prior = db.execute("SELECT result FROM runs WHERE id=?", (parent,)).fetchone()
        valid = (
            same
            and first == parent
            and prior
            and (json.loads(prior[0])["status"] == "Partial" or json.loads(prior[0]).get("receipt_hold"))
        )
        if not check("INV-003", bool(valid), parent=parent):
            return finish()
    elif same:
        check("INV-002", False, original=first)
        return finish("Rejected", "INV-002", original=first)
    elif original:
        check("INV-003", False, original=first)
        return finish(original=first)
    else:
        check("INV-002", True, number=d["Invoice"], vendor=vid)

    timing = nearby(db, vid, d, run)
    if timing and parent is None:
        check("TIME-001", False, **timing)
        return finish(original=timing["other"])
    po = d.get("PO")
    if not po:
        if not d.get("Basis"):
            check(
                "FIN-002",
                subtotal + tax + fee == total,
                expected=amount(subtotal + tax + fee),
                observed=amount(total),
            )
        candidates = []
        for order in db.execute(
            "SELECT id FROM orders WHERE vendor=? AND status='open'", (vid,)
        ):
            if not order[0].startswith("PO-"):
                continue
            options = lines(db, order[0])
            matches = [
                [
                    l
                    for l in options
                    if l["name"] == r["item"] and paise(l["price"]) == paise(r["price"])
                ]
                for r in rows
            ]
            if all(len(m) == 1 for m in matches) and all(
                not r["sku"]
                or db.execute(
                    "select 1 from vendor_skus where vendor=? and sku=? and product=?",
                    (vid, r["sku"], m[0]["product"]),
                ).fetchone()
                for m, r in zip(matches, rows)
            ):
                candidates.append(
                    dict(
                        po=order[0],
                        available=[m[0]["available"] for m in matches],
                        exact=all(
                            m[0]["available"] == r["quantity"]
                            for m, r in zip(matches, rows)
                        ),
                    )
                )
        candidates.sort(key=lambda x: not x["exact"])
        check("PO-003", None, candidates=candidates)
        return finish(candidates=candidates)
    order = db.execute("SELECT * FROM orders WHERE id=?", (po,)).fetchone()
    if not check(
        "PO-002",
        bool(order and order["vendor"] == vid and order["status"] == "open"),
        po=po,
        vendor=vid,
    ):
        return finish()
    check("FX-001", order["currency"] == d.get("Currency"), contract=order["currency"])
    contract = CFG["contracts"].get(po, {})
    rates = contract.get("rates", {})
    rate = contract.get("rate", 0)
    taxed = bool(rate or rates)
    expected_tax = 0
    basis = d.get("Basis", "")
    inclusive = basis == "Inclusive"
    if rate and not basis and tax > 0:
        # A nonzero independently printed tax amount and the contract must disambiguate.
        if total == subtotal + fee:
            basis = "Inclusive"
        elif total == subtotal + fee + tax:
            basis = "Exclusive"
        inclusive = basis == "Inclusive"
    valid_basis = (
        (
            basis in ("Inclusive", "Exclusive")
            and order["tax"] == ("mixed" if rates else str(rate))
        )
        if taxed
        else (order["tax"] == "none" and tax == 0 and not basis)
    )
    check(
        "TAX-001", valid_basis, contract=order["tax"], basis=basis, observed=amount(tax)
    )
    if not valid_basis:
        return finish()
    if "Terms" in d or "Due" in d or "terms" in contract:
        if contract.get("terms") == "Net 30":
            due = (date.fromisoformat(d["Date"]) + timedelta(days=30)).isoformat()
        check(
            "TERM-001",
            bool(due)
            and d.get("Terms", "Net 30") == "Net 30"
            and d.get("Due", due) == due,
            expected=due,
            observed=d.get("Due"),
        )
    triggered = (
        bool(contract.get("trigger"))
        and d.get("Reference") == contract["trigger"]
        and d["Date"] == contract["date"]
    )
    check(
        "FIN-005",
        not fee
        or (
            order["charges"] == "express"
            and triggered
            and fee == contract.get("freight_paise")
        ),
        observed=amount(fee),
    )
    options = lines(db, po)
    seen = set()
    cleared = previous = net = 0
    expanded = []
    for r in rows:
        is_kit = re.search(r"\b(bundle|kit|pack|set|combo)\b",r["item"],re.I)
        if (not is_kit and not doc.get("confirmed_bundle")) or any(l["name"]==r["item"] for l in options):
            expanded.append(r)
            continue
        q = r["quantity"]
        sets = [
            group
            for count in range(2, min(len(options), 12) + 1)
            for group in combinations(options[:12], count)
            if sum(paise(l["price"]) for l in group) == paise(r["price"])
        ]
        allowed = CFG["bundle_names"].get(r["item"])
        good = [
            g
            for g in sets
            if allowed and sorted(l["name"].split()[0] for l in g) == sorted(allowed)
        ]
        confirmed = doc.get("confirmed_bundle")
        if confirmed and len(rows) == 1:
            good = [
                g for g in sets if sorted(l["name"] for l in g) == sorted(confirmed)
            ]
        if not check(
            "MAT-002",
            len(options) <= 12
            and len(good) == 1
            and not r["sku"]
            and not taxed
            and all(l["available"] >= q for l in good[0]),
            possible=[[l["name"] for l in g] for g in sets],
        ):
            can_confirm=len(options)<=12 and len(rows)==1 and not r["sku"] and not taxed
            choices=[g for g in sets if can_confirm and all(l["available"]>=q for l in g)]
            groups=[[{k:l[k] for k in ("id","name","price","received","prior","available")}
                     for l in group] for group in sets[:12]]
            return finish(candidates=[[l["name"] for l in g] for g in choices[:12]],
                          bundle_groups=groups,bundle_quantity=q,bundle_price=r["price"],
                          bundle_count=len(sets))
        tier = "bundle"
        expanded.extend(
            dict(item=l["name"], sku=None, quantity=q, price=l["price"])
            for l in good[0]
        )
    for i, r in enumerate(expanded, 1):
        q = r["quantity"]
        price = paise(r["price"])
        hits = [l for l in options if l["name"] == r["item"]]
        alias = None
        term, _, model = r["item"].partition(" ")
        mapped = CFG["product_terms"].get(vid, {}).get(term)
        if not hits and mapped and model and tier != "bundle":
            canonical = mapped + " " + model
            candidates = [l for l in options if l["name"] == canonical]
            if len(candidates)==1 and paise(candidates[0]["price"])==price:
                hits = candidates
                tier = "item"
                alias = r["item"]
        if not hits and r["item"] in CFG["descriptions"]:
            hits = [
                l
                for l in options
                if l["name"].split()[0] in CFG["descriptions"][r["item"]]
                and paise(l["price"]) == price
            ]
            if not r["sku"] and tier != "bundle":
                tier = "item"
        if doc.get("confirmed_product") and len(rows)==1 and len(expanded)==1:
            hits=[l for l in options if l["id"]==doc["confirmed_product"] and paise(l["price"])==price]
            tier="item"
        if r["sku"] is not None:
            hits = [
                l
                for l in hits
                if db.execute(
                    "SELECT 1 FROM vendor_skus WHERE vendor=? AND sku=? AND product=?",
                    (vid, r["sku"], l["product"]),
                ).fetchone()
            ]
        # Allow an evidenced, invoice-specific model check, never a catalogue change.
        if (not hits and len(options)==len(rows)==len(expanded)==1 and not r["sku"]
                and not failures and not doc.get("confirmed_product") and d.get("PO")==po
                and paise(options[0]["price"])==price):
            target=options[0]
            family,_,other=target["name"].partition(" ")
            if (family in (term,mapped) and model and other and model!=other
                    and all(re.fullmatch(r"(?=.*[0-9])[a-zA-Z0-9-]+",m) for m in (model,other))):
                manual_product=dict(choice=target["id"],source=r["item"],match=target["name"],po=po)
        if not check(
            "MAT-001",
            len(hits) == 1 and hits[0]["id"] not in seen,
            row=i,
            item=r["item"],
            sku=r["sku"],
        ):
            continue
        l = hits[0]
        key = l["id"]
        seen.add(key)
        expected = paise(l["price"])
        if triggered:
            expected += contract.get("increase_paise", 0)
        net += q * expected
        line_rate = rates.get(l["product"], rate)
        if rates and l["product"] not in rates:
            check("TAX-001", False, line=key)
        line_tax = (expected * q * line_rate + 50) // 100
        expected_tax += line_tax
        expected_gross = (
            (expected * (100 + line_rate) + 50) // 100 if inclusive else expected
        )
        lower = price < expected_gross
        permitted = (
            lower
            and contract.get("lower")
            and not taxed
            and r["item"] == l["name"]
            and tier == "exact"
            and price > 0
        )
        if permitted:
            gap = (expected - price) * q
            if not (
                contract.get("discount_reference") == d.get("Reference")
                and contract.get("discount_paise") == gap
            ):
                clarification += gap
        check(
            "FIN-004" if lower else "FIN-001",
            bool(permitted or price == expected_gross),
            line=key,
            expected=amount(expected_gross),
            observed=amount(price),
        )
        already = 0
        if parent is not None:
            already = db.execute(
                "SELECT coalesce(sum(qty),0) FROM allocations WHERE invoice=? AND invoice_line=? AND state IN ('approved','paid','reserved')",
                (original["id"], i),
            ).fetchone()[0]
        remaining = q - already
        previous += already * price
        take = min(l["available"], remaining)
        check("GRN-001", True if l["grns"] else None, line=key, receipts=l["grns"])
        if l["grns"]:
            ok = remaining <= l["available"]
            evaluated.add("GRN-002")
            emit(
                "Check",
                "passed" if ok else "failed",
                "GRN-002",
                line=key,
                required=remaining,
                available=l["available"],
                prior=l["prior"],
                received=l["received"],
                ordered=l["ordered"],
            )
            if l["prior"] > min(l["received"], l["ordered"]) or remaining < 0:
                failures.append("GRN-002")
        if take < remaining and not contract.get(
            "quantity_split", CFG["quantity_split"]
        ):
            take = 0
        decisions.append(
            dict(
                l,
                row=i,
                billed=q,
                already=already,
                eligible=take,
                allocated=0,
                billed_price=r["price"],
                matched_alias=alias,
                tax_rate=line_rate,
                expected_tax=amount(line_tax),
                posting=take * price + (line_tax if not inclusive and take == q else 0),
            )
        )
        cleared += take * price
    if taxed:
        reconcile("tax", expected_tax, tax)
    reconcile("total", subtotal + fee + (0 if inclusive else tax), total)
    check(
        "AUTH-001",
        0 < Decimal(total) * Decimal(rate_inr) <= CFG["gross_limit_inr"] * 100,
        identity=tier,
        gross=amount(total),
        limit=CFG["gross_limit_inr"],
    )
    split = any(l["eligible"] + l["already"] < l["billed"] for l in decisions)
    if split and (
        not contract.get("invoice_split", CFG["invoice_split"])
        or taxed
        or fee
        or deltas
        or clarification
    ):
        check("SPLIT-001", False, eligible=amount(cleared))
    if not split and any(l["eligible"] and l["posting"] <= 0 for l in decisions):
        check("FIN-002", False)
    if clarification and tier != "exact":
        check("FIN-004", False)
    if not failures and not split and cleared:
        # Attribute shared residual once. All quantities must be independently covered.
        last = max(decisions, key=lambda l: l["posting"])
        adjustment = total - previous - sum(l["posting"] for l in decisions)
        last["posting"] += adjustment
        last["adjustment_paise"] = adjustment
        cleared = total - previous
        check(
            "FIN-002",
            all(l["posting"] > 0 for l in decisions if l["eligible"]),
            adjustment=adjustment,
        )
    spent = db.execute(
        "SELECT coalesce(sum(paise),0) FROM allocations WHERE po=? AND state IN ('approved','reserved','paid')",
        (po,),
    ).fetchone()[0]
    check(
        "FIN-003",
        spent + cleared <= order["limit_paise"],
        limit=amount(order["limit_paise"]),
        committed=amount(spent),
        proposed=amount(cleared),
    )
    def register_invoice():
        # Reserve the document identity even when zero units can be allocated.
        invoice = db.execute(
            "INSERT INTO invoices(vendor,number,po,issued,details,first_run) VALUES(?,?,?,?,?,?)",
            (vid, d["Invoice"], po, d["Date"], details, run),
        ).lastrowid
        db.executemany(
            "INSERT INTO invoice_lines VALUES(?,?,?,?,?,?)",
            [(invoice,l["row"],l["product"],l["billed"],l["billed_price"],l["id"])
             for l in decisions],
        )
        return invoice

    # A posted GRN may already be fully consumed, or the contract may
    # require the complete line. Both can be resolved by a later receipt.
    if parent is None and split and (failures or not cleared):
        receipt_only = set(failures) <= {"GRN-001", "SPLIT-001"}
        if (
            receipt_only
            and not (taxed or fee or deltas or clarification)
            and spent + total <= order["limit_paise"]
            and all(
                l["prior"] <= l["received"]
                and l["billed"] <= l["ordered"] - l["prior"]
                for l in decisions
            )
        ):
            return finish(
                code=failures[0] if failures else "GRN-002",
                held=total,
                receipt_hold=True,
                previous=amount(previous),
                invoice_id=register_invoice(),
            )
    if failures:
        return finish(held=max(0, total - previous) if parent else None)
    if not cleared and previous == total:
        check("PAY-001", True, new=0, held=0, previous=amount(previous))
        return finish(
            "Approved",
            "PAY-001",
            0,
            0,
            previous=amount(previous),
            invoice_id=original["id"],
            already_released=True,
        )
    if not cleared:
        return finish(code="GRN-002", held=total - previous, previous=amount(previous))
    held = total - previous - cleared
    check(
        "PAY-001",
        True,
        new=amount(cleared),
        held=amount(held),
        previous=amount(previous),
    )
    invoice = register_invoice() if parent is None else original["id"]
    for l in decisions:
        take = l["eligible"]
        if take:
            db.execute(
                """INSERT INTO allocations(invoice,invoice_line,po,line,qty,paise,run,state)
                          VALUES(?,?,?,?,?,?,?,'approved')""",
                (invoice, l["row"], po, l["id"], take, l["posting"], run),
            )
        l.update(
            allocated=take,
            committed=l["prior"] + take,
            billable=l["available"] - take,
            outstanding=max(0, l["ordered"] - l["received"]),
            cleared=amount(l["posting"]),
            held=amount((l["billed"] - l["already"] - take) * paise(l["billed_price"])),
        )
    return finish(
        "Partial" if held else "Approved",
        "GRN-002" if held else "PAY-001",
        cleared,
        held,
        previous=amount(previous),
        invoice_id=invoice,
    )
