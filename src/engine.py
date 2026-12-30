from decimal import Decimal

"""Run intake, local extraction and posting with durable stage evidence."""

import hashlib
import json as json
import time
from datetime import datetime, timezone

from extraction import LocalReader, Reader, parse
from ledger import DB, POLICIES, VERSION, connect
from ledger import ROOT as ROOT
from matching import decide


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def process(
    raw, path=DB, *, reader: Reader | None = None, parent=None, correction=None
):
    start = time.perf_counter()
    db = connect(path)
    events = []
    result = None

    def emit(stage, state, policy=None, **facts):
        e = dict(
            stage=stage,
            state=state,
            at=now(),
            policy=policy,
            version=VERSION if policy else None,
            evidence=facts,
        )
        db.execute(
            "INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
            (
                run,
                len(events),
                e["at"],
                stage,
                state,
                policy,
                e["version"],
                json.dumps(facts),
            ),
        )
        events.append(e)
        return dict(e, id=run)

    def save(out):
        # The check summary remains readable by the v0.1 UI.
        summary = []
        if out.get("already_released"):
            summary.append("Already released. No new allocation.")
        if out.get("original"):
            summary.append(f"Compare with run {out['original']}.")
        summary += [
            f"{e['policy']} · {e['state']} · {POLICIES[e['policy']]}"
            for e in events
            if e["policy"] and e["state"] in ("failed", "unknown")
        ]
        for l in out.get("lines", []):
            summary.append(
                f"{l['name']} · {l['ordered']} ordered, {l['received']} received, "
                f"{l['prior']} previously committed, {l['allocated']} cleared, "
                f"{l['available'] - l['allocated']} billable, {max(0, l['ordered'] - l['received'])} outstanding."
            )
        if out.get("candidates"):
            summary.append("Candidates · " + json.dumps(out["candidates"]))
        key = out["reason"].split()[0].split("-")[0]
        owner, action = {
            "GRN": (
                "Receiving",
                "Confirm delivered units and post the missing receipt.",
            ),
            "INV": (
                "Accounts payable",
                "Check identifiers and request any missing original evidence.",
            ),
            "PO": ("Procurement", "Verify the order reference with the buyer."),
            "MAT": ("Procurement", "Confirm the product model or bundle contents."),
            "TIME": ("Supplier", "Confirm these are separate requests for payment."),
            "AUTH": ("Finance", "Obtain delegated authorization for the gross amount."),
            "DOC": (
                "Accounts payable",
                "Compare the original PDF with the extracted fields.",
            ),
            "VEN": ("Procurement", "Verify the supplier master and supplier ID."),
        }.get(key, ("Finance", "Verify amounts, terms and the original agreement."))
        if out.get("receipt_hold"):
            owner,action="Receiving","Please confirm which items have arrived and record any missing receipts."
        if out.get("clarification"):
            owner, action = (
                "Supplier",
                "Please confirm why the invoiced price is lower than the agreed price.",
            )
        closed = out["status"] in ("Approved", "Rejected") and not out.get(
            "clarification"
        )
        out["case"] = dict(
            state="Closed" if closed else "Open",
            owner=None if closed else owner,
            action=None if closed else action,
            blocking=out["status"] in ("Review", "Failed", "Partial"),
        )
        if out["status"] == "Review" and any(
            k in out.get("blockers", []) for k in ("DOC-001",)
        ):
            out.pop("held", None)
        out["cumulative"] = str(
            Decimal(str(out.get("approved", 0))) + Decimal(str(out.get("previous", 0)))
        )
        out.update(
            id=run,
            policy=VERSION,
            checks=summary,
            events=list(events),
            sha256=digest,
            parent=parent,
            elapsed_ms=round((time.perf_counter() - start) * 1000, 2),
            **doc,
        )
        db.execute("UPDATE runs SET result=? WHERE id=?", (json.dumps(out), run))
        return out

    doc = parse([])
    try:
        digest = hashlib.sha256(raw).hexdigest()
        with db:
            run = db.execute(
                "INSERT INTO runs(at,sha,original,parent) VALUES(?,?,?,?)",
                (now(), digest, raw, parent),
            ).lastrowid
            intake = emit("Intake", "started", sha256=digest, size=len(raw))
        yield intake
        reader = reader or LocalReader()
        valid = raw.startswith(b"%PDF-") and len(raw) <= 4_000_000
        with db:
            emit("Intake", "passed" if valid else "failed", size=len(raw))
            extraction = emit(
                "Extract",
                "started" if valid else "skipped",
                provider=type(reader).__name__,
            )
        yield extraction
        if valid:
            try:
                pages = reader.read(raw)
            except ValueError as exc:
                doc["issues"] = [str(exc)]
            except Exception as exc:
                if not type(exc).__module__.startswith("pypdf"):
                    raise
                doc["issues"] = [str(exc)]
            else:
                doc = parse(pages)
                doc["recoverable"] = (
                    doc["states"]["Invoice"] == "missing"
                    and len(doc["issues"]) == 1
                    and doc["issues"][0].startswith("Unparsed line: Document No: ")
                )
                cloud = getattr(reader, "azure", None)
                spatial=pages[0].get("recovery",{}).get("suggestions",{}) if pages else {}
                if cloud or (getattr(reader, "assist", False) and (doc["issues"] or spatial) and not correction):
                    import hybrid
                    try:
                        layout = spatial if spatial else hybrid.layout_fields(raw, pages)
                    except Exception:
                        layout = {}
                        doc["layout_unavailable"] = True
                    draft = hybrid.draft(doc["fields"], cloud or {"fields": {}}, layout)
                    hybrid.show_conflicts(draft, doc["evidence"])
                    if layout or cloud or draft["conflicts"]:
                        doc["draft"] = draft
                if cloud:
                    doc["azure"] = cloud
                    doc["issues"].append(
                        "Verify Azure suggestions against the original before matching"
                    )
                if getattr(reader, "provider_error", None):
                    doc["issues"].append(reader.provider_error)
                if correction:
                    for step in [*correction.get("steps", []), correction]:
                        field, value = step["field"], step["value"]
                        if field == "Replacement":
                            # A new source is matched from scratch. Never carry forward
                            # field overrides or product approvals from an earlier PDF.
                            continue
                        if field == "Fields":
                            from operations import apply_verified
                            apply_verified(doc, step)
                        elif field == "Product":
                            doc["confirmed_product"] = value
                        elif field == "Bundle":
                            doc["confirmed_bundle"] = value
                        else:
                            if field == "Invoice":
                                doc["issues"].remove("Unparsed line: Document No: " + value)
                            doc["fields"][field] = value
                            doc["states"][field] = "observed"
                            doc["evidence"][field] = [dict(method="operator", **step)]
                    doc["recoverable"] = False
                    doc["correction"] = correction
                    with db:
                        emit("Check", "passed", "FIX-001", **correction)
                if any(p.get("error") for p in pages):
                    raise RuntimeError("Visual extraction failed")
        else:
            doc["issues"] = ["Invalid PDF signature or size"]
        ready = (
            bool(doc["pages"])
            and not doc["issues"]
            and all(
                doc["states"][k] == "observed"
                for k in (
                    "Vendor",
                    "Invoice",
                    "Date",
                    "rows",
                    "Total INR",
                    "Tax",
                    "Charges",
                    "Currency",
                )
            )
        )
        with db:
            if valid:
                emit(
                    "Extract",
                    "passed" if ready else "unknown",
                    states=doc["states"],
                    issues=doc["issues"],
                )
            verification = emit(
                "Verify and reconcile",
                "started" if ready else "skipped",
                fields=doc["fields"],
            )
        yield verification
        with db:
            db.execute("BEGIN IMMEDIATE")
            from fx import convert

            convert(doc)
            out = decide(db, doc, run, parent, emit)
            if ready:
                emit(
                    "Verify and reconcile",
                    "passed" if out["status"] == "Approved" else "failed",
                    decision=out["status"],
                )
            emit(
                "Record decision",
                "passed",
                status=out["status"],
                approved=out["approved"],
            )
            result = save(out)
    except (Exception, GeneratorExit) as exc:
        if "run" not in locals():
            raise
        with db:
            events[:] = events[
                : db.execute(
                    "SELECT count(*) FROM events WHERE run=?", (run,)
                ).fetchone()[0]
            ]
            if events and events[-1]["state"] == "started":
                emit(events[-1]["stage"], "failed", error=type(exc).__name__)
            emit("Run", "failed", error=type(exc).__name__)
            if correction and correction.get("field")=="Replacement":
                doc.pop("correction",None)
            result = save(
                dict(
                    status="Failed",
                    approved=0,
                    reason="Technical interruption. Inspect history and retry.",
                    error=type(exc).__name__,
                )
            )
        if isinstance(exc, GeneratorExit):
            raise
    finally:
        db.close()
    yield result


def revalidate(path, first_run):
    """Explicitly release only unallocated units using the original invoice."""
    db = connect(path)
    try:
        original = db.execute(
            "SELECT original,result FROM runs WHERE id=?", (first_run,)
        ).fetchone()
        if not original:
            raise ValueError("Unknown run")
    finally:
        db.close()
    result=json.loads(original[1])
    reader=None
    if any(p.get("ocr_consensus") for p in result.get("pages", [])):
        from intake import ScreenedReader
        reader=ScreenedReader(original[0])
    return list(process(original[0], path, reader=reader, parent=first_run, correction=result.get("correction")))[-1]
