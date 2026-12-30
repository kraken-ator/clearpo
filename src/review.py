import operations, azure_invoice, llm_matcher

"""Local AP workspace. Keep app.py and its ledger independent."""

import time
import app, sys, json, sqlite3, webbrowser, threading
from ledger import ROOT, connect, receive
from engine import revalidate
from http.server import ThreadingHTTPServer
from contextlib import closing
from datetime import date
from hashlib import sha256
from pathlib import Path

lock = threading.Lock()
sample = sha256((ROOT / "samples/02-partial.pdf").read_bytes()).hexdigest()


def resolve(path, first):
    with lock:
        with closing(connect(path)) as db:
            row = db.execute(
                "select sha,result from runs where id=?", (first,)
            ).fetchone()
            if not row or row[0] != sample or not row[1]:
                raise ValueError
            r = json.loads(row[1])
            if r.get("parent") or r["status"] != "Partial" or r.get("held") != 5000:
                raise ValueError
            for item in db.execute(
                "select result from runs where parent=? and result is not null",
                (first,),
            ):
                existing = json.loads(item[0])
                if existing["status"] == "Approved":
                    return existing
        import exceptions_ap
        return exceptions_ap.update(path,dict(run=first,line="L03",quantity=5,receipt="DEMO-K3-005",verified=True))


import tempfile, uuid
from http.cookies import SimpleCookie
from intake import ScreenedReader, clean

directory = tempfile.TemporaryDirectory()
scenarios = json.loads((ROOT / "practice/index.json").read_text())
sessions = {}


def correct(path, data):
    run = int(data["run"])
    reason = data["reason"].strip()
    if not 3 <= len(reason) <= 350:
        raise ValueError
    value = data["value"]
    with lock:
        with closing(connect(path)) as db:
            row = db.execute(
                "select original,result from runs where id=?", (run,)
            ).fetchone()
            if not row:
                raise ValueError
            r = json.loads(row["result"])
            if r["reason"].startswith("MAT-001"):
                dispute=operations.model_dispute(db,run)
                if dispute and (data.get("reconsider") is not True or reason==dispute["evidence"]):
                    raise ValueError
            if r["status"] != "Review" or r.get("parent"):
                raise ValueError
            if any(
                json.loads(t[0]).get("correction", {}).get("source_run") == run
                for t in db.execute(
                    "select result from runs where result is not null and id>?", (run,)
                )
            ):
                raise ValueError
        rule = r["reason"].split()[0]
        if data.get("edit") is True:
            if not operations.editable(r) or data.get("verified") is not True:
                raise ValueError
            operations.cleanfields(value)
            field = "Fields"
        elif (rule=="MAT-001" and data.get("manual_model") is True):
            candidate=r.get("manual_product")
            if (not candidate or data.get("verified") is not True or value!=candidate["choice"]
                    or len(r["fields"]["rows"])!=1 or r["fields"]["PO"]!=candidate["po"]
                    or len(reason)<10):
                raise ValueError
            field="Product"
        elif (rule=="MAT-001" and data.get("bundle") is True and data.get("verified") is True
              and len(r["fields"]["rows"])==1 and any(
                  s["kind"]=="bundle" and s["match"] and s["match"]==value
                  for s in r.get("semantic",{}).get("results",[]))):
            field = "Bundle"
        elif (rule=="MAT-001" and data.get("verified") is True and len(r["fields"]["rows"])==1
              and any(s["kind"]=="product" and s["match"] and s["choice"]==value
                      for s in r.get("semantic",{}).get("results",[]))):
            field = "Product"
        elif rule == "PO-003" and value in [c["po"] for c in r["candidates"]]:
            field = "PO"
        elif (
            rule == "MAT-002"
            and data.get("verified") is True
            and isinstance(value,list) and all(isinstance(x,str) for x in value)
            and any(sorted(value)==sorted(group) for group in r["candidates"])
            and len(r["fields"]["rows"]) == 1
        ):
            field = "Bundle"
        elif (
            rule == "DOC-001"
            and r["states"]["Invoice"] == "missing"
            and isinstance(value, str)
            and value.strip()
            and r["issues"] == ["Unparsed line: Document No: " + value]
        ):
            field = "Invoice"
        else:
            raise ValueError
        # Replay only server-approved steps. A new full snapshot supersedes earlier fields.
        prior = r.get("correction")
        steps = []
        if prior and field != "Fields":
            steps = prior.get("steps", []) + [{k:v for k,v in prior.items() if k != "steps"}]
        return list(
            app.process(
                row[0],
                path,
                correction=dict(
                    field=field,
                    steps=steps,
                    value=value,
                    reason=reason,
                    source_run=run,
                    actor="Local AP reviewer",
                ),
            )
        )[-1]


class RevisionError(ValueError):
    pass


def revised_invoice(path, rid, raw, source_hash, preview=None, reason=""):
    """Compare without posting. A verified resubmission invokes the normal engine."""
    from extraction import parse
    if not raw.startswith(b"%PDF-") or len(raw)>4000000:
        raise RevisionError("Choose a PDF up to 4 MB.")
    reader=ScreenedReader(raw)
    if reader.kind!="invoice":
        raise RevisionError("Please select a complete supplier invoice.")
    doc=parse(reader.read(raw))
    fields=doc["fields"]
    needed=("Vendor","Invoice","PO","Currency","Date","rows","Tax","Charges","Total INR")
    if doc["issues"] or any(doc["states"].get(k)!="observed" for k in needed):
        raise RevisionError("The revised document could not be verified. Request a clear copy with all invoice details.")
    with lock:
        with closing(connect(path)) as db:
            original=next((r for r in operations.history(db) if r["id"]==rid),None)
            if not original or original["sha256"]!=source_hash or not original["replaceable"]:
                raise RevisionError("This case has changed. Reopen it from history.")
            old=original.get("fx",{}).get("original") or original["fields"]
            for key in ("Vendor","Invoice","PO","Buyer","Currency"):
                if old.get(key)!=fields.get(key):
                    raise RevisionError("The "+{"PO":"purchase order","Invoice":"invoice number"}.get(key,key.lower())+" differs. Use the original reference or review this as a separate invoice.")
            if db.execute("select 1 from invoices where number=? and po=?",(fields["Invoice"],fields["PO"])).fetchone():
                raise RevisionError("This invoice is already recorded. Check the existing decision in history.")
        from decimal import Decimal
        def comparable(key,v):
            if key=="rows":
                return [(l.get("item"),l.get("sku"),l.get("quantity"),Decimal(l["price"]),
                         Decimal(l["amount"]) if l.get("amount") is not None else Decimal(l["price"])*int(l["quantity"])) for l in v]
            return Decimal(v) if key in ("Charges","Tax","Total INR","Subtotal") and v is not None else v
        changes=[dict(field=k,before=old.get(k),after=fields.get(k)) for k in sorted(set(old)|set(fields))
                 if comparable(k,old.get(k))!=comparable(k,fields.get(k))]
        if not changes or sha256(raw).hexdigest()==source_hash:
            raise RevisionError("No invoice details changed. Please select the corrected copy.")
        # Bind confirmation to both documents, the comparison and the latest case action.
        signature=sha256(raw+json.dumps([rid,source_hash,changes,original.get("actions")],sort_keys=True).encode()).hexdigest()
        if preview is None:
            return dict(changes=changes,preview=signature)
        if preview!=signature or not 3<=len(reason.strip())<=350:
            raise RevisionError("Please compare the latest documents and enter the supplier reference.")
        correction=dict(field="Replacement",source_run=rid,actor="Local AP reviewer",
                        reason=reason.strip(),value=changes,source_hash=source_hash)
        return list(app.process(raw,path,reader=reader,correction=correction))[-1]


def needs_azure(reader, raw):
    from extraction import parse, REQUIRED
    if reader.kind == "uncertain":
        return any(p["kind"] == "scan" for p in reader.pages)
    if reader.kind != "invoice":
        return False
    pages = reader.read(raw)
    if any(p["kind"] != "digital" and not p.get("ocr_consensus") for p in pages):
        return True
    doc = parse(pages)
    return bool(doc["issues"]) or any(
        doc["states"].get(k) != "observed" for k in (*REQUIRED, "Currency", "PO")
    )


class Review(app.Handler):
    def path_db(self):
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("practice")
        return sessions.get(cookie.value, app.DB) if cookie else app.DB

    def practice(self, index):
        if index < 0 or index > len(scenarios):
            return self.send_error(400)
        token = ""
        if index:
            token = uuid.uuid4().hex
            path = Path(directory.name) / (token + ".db")
            sessions[token] = path
            case = scenarios[index - 1]
            if case["prior"]:
                prior = list(
                    app.process((ROOT / "practice" / case["prior"]).read_bytes(), path)
                )[-1]
                if prior["status"] != "Approved":
                    return self.send_error(409)
        self.send_response(200)
        self.send_header(
            "Set-Cookie", "practice=" + token + "; Path=/; SameSite=Strict; HttpOnly"
        )
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.send(dict(case=index))

    def send(self, data):
        if isinstance(data, dict) and "fields" in data:
            data["editable"] = operations.editable(data)
        super().send(clean(data))

    def screen(self):
        started=time.perf_counter()
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return self.send_error(400)
        if not 0 < length <= 4000000:
            return self.send_error(413)
        raw = self.rfile.read(length)
        self.start("application/x-ndjson")
        self.send(dict(stage="Document check", state="started"))
        reader = ScreenedReader(raw)
        reader.assist = True
        if self.path == "/azure" and needs_azure(reader, raw) and len(reader.pages) <= 2:
            self.send(dict(stage="Checking unclear fields with Azure", state="started"))
            try:
                if getattr(self, 'public_demo',False):
                    from cloud_budget import reserve
                    reserve('azure',len(reader.pages))
                reader.azure = azure_invoice.analyze(raw, len(reader.pages))
                fields = reader.azure.get("fields", {})
                if fields.get("Invoice") and fields.get("Vendor") and fields.get("rows"):
                    reader.kind = "invoice"
            except Exception:
                reader.provider_error = "Azure could not read this file. Check the details against the original invoice."
        if reader.kind != "invoice":
            return self.send(dict(blocked=reader.kind))
        path=self.path_db()
        for event in app.process(raw, path, reader=reader):
            if event.get("status")=="Review" and "id" in event and llm_matcher.enabled() and (
                not llm_matcher.REMOTE or self.headers.get("X-Use-Groq")=="yes"
            ):
                self.send(dict(stage="Check semantic matches",state="started"))
                try:
                    llm_matcher.assist(path,event)
                except Exception:
                    event['semantic']=dict(model=llm_matcher.MODEL,status="unavailable",results=[])
            if event.get("status") and "id" in event:
                total=round((time.perf_counter()-started)*1000,2)
                event["total_ms"]=total
                with closing(connect(path)) as db, db:
                    db.execute("update runs set result=json_set(result,'$.total_ms',?) where id=?",(total,event["id"]))
            self.send(event)

    def do_GET(self):
        if self.path == "/":
            self.start("text/html; charset=utf-8")
            self.wfile.write((ROOT / "review.html").read_bytes())
        elif self.path == "/procurement":
            with closing(connect(self.path_db())) as db:
                result = operations.procurement(db)
            self.start()
            self.send(result)
        elif self.path == "/history":
            with closing(connect(self.path_db())) as db:
                rows = operations.history(db)
                for r in rows:
                    r["editable"] = operations.editable(r)
                self.start()
                self.send(rows)
        elif self.path in {"/practice/" + c["file"] for c in scenarios}:
            self.start("application/pdf")
            self.wfile.write((ROOT / self.path[1:]).read_bytes())
        elif self.path == "/info":
            self.start()
            self.send(
                {
                    "build": "clearpo-05",
                    "automatic_grn": True,
                    "remote": llm_matcher.REMOTE and llm_matcher.enabled(),
                    "llm": llm_matcher.MODEL if llm_matcher.enabled() else None,
                    "fields": operations.FIELDS,
                    "azure": azure_invoice.configured(),
                    "partial": sample,
                    "cases": scenarios,
                    "practice": self.path_db() != app.DB,
                }
            )
        elif self.path.startswith("/source/") and self.path[8:].isdigit():
            with closing(connect(self.path_db())) as db:
                row = db.execute(
                    "select original from runs where id=?", (self.path[8:],)
                ).fetchone()
            if not row or not row[0].startswith(b"%PDF"):
                return self.send_error(404)
            self.start("application/pdf")
            self.wfile.write(row[0])
        else:
            super().do_GET()

    def do_POST(self):
        if self.headers.get("X-ClearPO") != "demo":
            return self.send_error(403)
        if self.path.startswith("/trial/") and self.path[7:].isdigit():
            return self.practice(int(self.path[7:]))
        if self.path == "/azure":
            if not azure_invoice.configured():
                return self.send_error(409)
            return self.screen()
        if self.path in ("/compare","/replace"):
            from urllib.parse import unquote
            try:
                length=int(self.headers.get("Content-Length",0))
                if not 0<length<=4000000:
                    return self.send_error(413)
                commit=self.path=="/replace"
                if commit and self.headers.get("X-Verified")!="yes":
                    raise RevisionError("Confirm the revised document before rechecking.")
                result=revised_invoice(self.path_db(),int(self.headers["X-Run"]),self.rfile.read(length),
                    self.headers.get("X-Original"),self.headers.get("X-Preview","") if commit else None,
                    unquote(self.headers.get("X-Reason","")))
            except (ValueError,TypeError,KeyError,AttributeError) as exc:
                self.send_response(409)
                self.send_header("Content-Type","application/json")
                self.end_headers()
                return self.send(dict(error=str(exc) if isinstance(exc,RevisionError) else "Unable to verify this PDF. Please check the document."))
            self.start()
            return self.send(result)
        if self.path == "/receipt":
            import exceptions_ap
            try:
                n = int(self.headers["Content-Length"])
                if not 0 < n < 5000:
                    raise ValueError
                data = json.loads(self.rfile.read(n))
                with lock:
                    result = exceptions_ap.update(self.path_db(), data)
            except (ValueError, TypeError, AttributeError, KeyError, sqlite3.Error, OverflowError):
                return self.send_error(409)
            self.start()
            return self.send(result)
        if self.path == "/action":
            try:
                n = int(self.headers["Content-Length"])
                if not 0 < n < 5000:
                    raise ValueError
                with lock, closing(connect(self.path_db())) as db:
                    result = operations.action(db, json.loads(self.rfile.read(n)))
            except (ValueError, TypeError, AttributeError, KeyError):
                return self.send_error(409)
            self.start()
            return self.send(result)
        if self.path == "/correct":
            try:
                length = int(self.headers["Content-Length"])
                if not 0 < length < 65000:
                    raise ValueError
                result = correct(self.path_db(), json.loads(self.rfile.read(length)))
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.send_error(409)
            self.start()
            return self.send(result)
        if self.path == "/run" and self.headers.get("X-ClearPO") == "demo":
            return self.screen()
        if self.path != "/receive":
            return super().do_POST()
        if self.headers.get("X-ClearPO") != "demo":
            return self.send_error(403)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n <= 100:
                raise ValueError
            result = resolve(self.path_db(), int(self.rfile.read(n)))
        except (TypeError, ValueError, sqlite3.Error):
            return self.send_error(409)
        self.start()
        self.send(result)


if __name__ == "__main__":
    app.DB = ROOT / "review-local.sqlite"
    if "--test" in sys.argv:
        import tempfile

        tmp = tempfile.TemporaryDirectory()
        app.DB = Path(tmp.name) / "test.sqlite"
    port = 8791 if "--rules05" in sys.argv else 8788 if "--semantic" in sys.argv else 8771 if "--eval100" in sys.argv else 8770 if "--updated" in sys.argv else 8768 if "--azure" in sys.argv else 8767 if "--preview" in sys.argv else 8766
    srv = ThreadingHTTPServer(("127.0.0.1", port), Review)
    print(f"http://127.0.0.1:{port}", flush=True)
    if "--quiet" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{port}")
    srv.serve_forever()
