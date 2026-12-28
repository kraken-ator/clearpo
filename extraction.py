"""Provider boundary: page readers yield observed lines, parsers assign meaning."""

import io
import re
import sys
import threading
from datetime import date
from pathlib import Path
from typing import Protocol

import pypdfium2 as pdfium
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
RENDER_LOCK = threading.Lock()  # PDFium is not thread safe.
MONEY = r"(?:0|[1-9]\d{0,11}|[1-9]\d{0,2}(?:,\d{3})+)(?:\.\d{1,2})?"
REQUIRED = ("Vendor", "Invoice", "Date", "Total INR", "rows", "Tax", "Charges")


class Reader(Protocol):
    def read(self, raw: bytes) -> list[dict]: ...


def render(raw, index, scale=3):
    with RENDER_LOCK, pdfium.PdfDocument(raw) as doc:
        page = doc[index]
        w, h = page.get_size()
        if w * h * scale**2 > 15_000_000 or max(w, h) * scale > 8000:
            raise ValueError("Rendering limit exceeded")
        return page.render(scale=scale).to_pil().copy()


def ocr(image):
    if (
        sys.prefix == sys.base_prefix
        and (ROOT / ".local").exists()
        and str(ROOT / ".local") not in sys.path
    ):
        sys.path.insert(0, str(ROOT / ".local"))
    import tesserocr as tess

    with tess.PyTessBaseAPI(
        path=str(ROOT / "tessdata"), lang="eng", psm=tess.PSM.SINGLE_BLOCK
    ) as api:
        api.SetImage(image)
        api.Recognize()
        iterator = api.GetIterator()
        level = tess.RIL.TEXTLINE
        if iterator:
            for it in tess.iterate_level(iterator, level):
                text = it.GetUTF8Text(level)
                if text and text.strip():
                    yield dict(
                        text=text.rstrip("\n"),
                        box=it.BoundingBox(level),
                        confidence=round(it.Confidence(level), 2),
                    )


# Recognize complete, standalone metadata lines only. Never discard arbitrary
# notes or amounts. Keep the source lines for audit and field verification.
_METADATA = re.compile(
    r"(?:phone|tel|telephone|mobile): *[+()0-9 -]{7,24}"
    r"|(?:e-?mail): *[\w.+-]+@[\w.-]+\.[a-z]{2,15}"
    r"|(?:website|web): *(?:https?://)?[a-z0-9.-]+\.[a-z]{2,15}/?"
    r"|(?:dispatch date|ship date): *\d{4}-\d\d-\d\d"
    r"|(?:account number|bank account no\.?|a/c no\.?): *[0-9X-]{6,24}"
    r"|(?:ifsc|ifsc code): *[a-z]{4}0[a-z0-9]{6}"
    r"|bank(?: name)?: *[a-z][a-z .&'-]{1,60}"
    r"|(?:delivery challan no\.?|tracking number|customer code|tracking id|eway bill no\.?): *[a-z0-9/_.-]{2,36}"
    r"|(?:ship to|shipping address|registered address): *[a-z0-9][a-z0-9 ,.#/'-]{2,135}"
    r"|thank you for your (?:business|order|purchase)[.!]?"
    r"|authori[sz]ed signatory",
    re.I | re.ASCII,
)
_MATERIAL = re.compile(
    r"\b(?:invoice|po|purchase order|amount|total|subtotal|due now|credit|debit|"
    r"discount|fee|freight|tax|gst|gstin|vat|charges?|advance|paid|balance|"
    r"payable|adjustment|rounding|qty|quantity|rate|price|inr|usd|eur|gbp|rs)\b",
    re.I | re.ASCII,
)

def metadata_line(line):
    s=line.strip()
    if s.partition(":")[0].casefold() in _RESERVED or not _METADATA.fullmatch(s):
        return False
    value=s.partition(':')[2]
    if _MATERIAL.search(value):
        return False
    if s.lower().startswith(('phone:', 'mobile:', 'tel:', 'telephone:')):
        return True
    return not re.search(r"\d[.,]\d{2}\b|\d+ +\d+ +\d+",value)


def native_lines(page):
    """Reassemble a split table only when positions and every text cell agree."""
    cells = []

    def visit(t, cm, tm, font, size):
        if t.strip():
            cells.append(
                (
                    tm[4] * cm[0] + tm[5] * cm[2] + cm[4],
                    tm[4] * cm[1] + tm[5] * cm[3] + cm[5],
                    t.rstrip("\r\n"),
                )
            )

    raw = page.extract_text(visitor_text=visit).splitlines()
    if [x[2] for x in cells] != [v for v in raw if v]:
        return raw
    # Some PDFs draw the second line of a product name first. Use printed
    # positions, not drawing order, and require three numeric cells on that row.
    from structured_table import HEAD, TAIL
    # Column-major PDFs store a header followed by all its values. Only
    # reorder a bounded table when every cell has an unambiguous position.
    headers=[(idx,c) for idx,c in enumerate(cells) if c[2].casefold() in HEAD]
    if len(headers)==4 and len({HEAD[c[2].casefold()] for _,c in headers})==4:
        ordered=sorted(headers,key=lambda h:h[1][0])
        start=min(idx for idx,_ in headers)
        top=ordered[0][1][1]
        xs=[h[1][0] for h in ordered]
        end=next((k for k in range(start+1,len(cells)) if cells[k][2].casefold() in TAIL),None)
        if (end and max(idx for idx,_ in headers)<end and
                all(abs(c[1]-top)<=2 for _,c in headers) and
                all(b-a>24 for a,b in zip(xs,xs[1:])) and
                any(idx>=start+4 for idx,_ in headers)):
            body=[c for k,c in enumerate(cells[start:end],start) if k not in {j for j,_ in headers}]
            if body and all(cells[end][1]<c[1]<top-3 and min(abs(c[0]-x) for x in xs)<=5 for c in body):
                flat=[c for _,c in ordered]+sorted(body,key=lambda c:(-c[1],c[0]))
                item_col=next(i for i,c in enumerate(flat[:4]) if HEAD[c[2].casefold()]=="item")
                j=4
                rebuilt=flat[:4]
                while j+4<=len(flat):
                    row=flat[j:j+4]
                    if any(abs(c[0]-xs[i])>5 or abs(c[1]-row[0][1])>2 for i,c in enumerate(row)):
                        break
                    j+=4
                    if j<len(flat):
                        x,y,v=flat[j]
                        a,b,name=row[item_col]
                        if (abs(x-a)<=2 and 5<=b-y<=22 and re.fullmatch(r"[A-Za-z][A-Za-z -]*",name)
                                and re.fullmatch(r"[A-Za-z]+[0-9][A-Za-z0-9-]*",v)):
                            row[item_col]=(a,b,name+" "+v)
                            j+=1
                    rebuilt.extend(row)
                if j==len(flat):
                    return [c[2] for c in cells[:start]+rebuilt+cells[end:]]
    for start in range(len(cells)-3):
        header = cells[start:start+4]
        columns = [HEAD.get(c[2].lower()) for c in header]
        if columns[0] != "item" or set(columns[1:]) != {"q","price","amount"}:
            continue
        if any(abs(c[1]-header[0][1])>2 for c in header):
            continue
        j=start+4
        joined=[c[2] for c in cells[:j]]
        while j+5<=len(cells):
            a,b,*nums=cells[j:j+5]
            upper,lower=sorted((a,b),key=lambda c:-c[1])
            if not (abs(a[0]-b[0])<=2 and abs(a[0]-header[0][0])<=4
                    and 5<=upper[1]-lower[1]<=22
                    and re.fullmatch(r"[A-Za-z][A-Za-z -]*",upper[2])
                    and re.fullmatch(r"[A-Za-z]+[0-9][A-Za-z0-9-]*",lower[2])
                    and all(abs(c[1]-upper[1])<=2 and re.fullmatch(r"[0-9.,]+",c[2]) for c in nums)
                    and upper[0]<nums[0][0]<nums[1][0]<nums[2][0]):
                break
            joined.extend([upper[2]+" "+lower[2],*(c[2] for c in nums)])
            j+=5
        if j>start+4:
            return joined+[c[2] for c in cells[j:]]
    if "Quantity" not in raw:
        return raw
    rows = []
    for x, y, text in cells:
        if not rows or abs(rows[-1][0][1] - y) > 1:
            rows.append([])
        if rows[-1] and x <= rows[-1][-1][0]:
            return raw
        rows[-1].append((x, y, text))
    result, columns = [], None
    for row in rows:
        values = [t for _, _, t in row]
        if len(row) == 1:
            result.append(values[0])
        elif len(row) == 2 and values[0].endswith(":"):
            result.append(" ".join(values))
        elif len(row) == 3:
            if values[:2] == ["Item", "Quantity"] and re.fullmatch(
                r"Unit price \([A-Z]{3}\)", values[2]
            ):
                columns = [v[0] for v in row]
            if not columns or any(abs(v[0] - a) > 2 for v, a in zip(row, columns)):
                return raw
            result.append(" | ".join(values))
        else:
            return raw
    return result if columns else raw


class LocalReader:
    def read(self, raw):
        if not raw.startswith(b"%PDF-") or not 0 < len(raw) <= 4_000_000:
            raise ValueError("Invalid PDF or size")
        pdf = PdfReader(io.BytesIO(raw), strict=True)
        if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 5:
            raise ValueError("Encrypted or outside 1–5 pages")
        pages = []
        for n, page in enumerate(pdf.pages, 1):
            native = native_lines(page)
            image = bool(page.images.keys())
            kind = "mixed" if native and image else "digital" if native else "scan"
            observed = [dict(text=s, method="native") for s in native if s]
            record = dict(
                page=n, kind=kind, lines=observed, annotated=bool(page.get("/Annots"))
            )
            if kind == "digital" and not record["annotated"] and len(pdf.pages) == 1:
                from structured_table import read

                content = [v for v in native if not metadata_line(v)]
                table = read(content)
                if len(content) != len(native):
                    record["metadata_lines"] = [v for v in native if metadata_line(v)]
                if table:
                    record["original_lines"] = observed
                    record["lines"] = [
                        dict(text=s, method="native", layout="four-column")
                        for s in table
                    ]
            if kind != "digital":
                try:
                    observed.extend(
                        dict(method="ocr", **line) for line in ocr(render(raw, n - 1))
                    )
                except Exception as exc:
                    record["error"] = type(exc).__name__ + ": " + str(exc)
            pages.append(record)
        return pages


LABELS = {
    "Invoice Number": "Invoice",
    "Invoice #": "Invoice",
    "Invoice Date": "Date",
    "Purchase Order": "PO",
    "PO Number": "PO",
    "Grand Total INR": "Total INR",
    "GSTIN": "GSTIN",
    "Supplier ID": "Supplier ID",
    "Tax basis": "Basis",
    "GST INR": "Tax",
    "Subtotal INR": "Subtotal",
    "Rounding": "Rounding",
    "Payment terms": "Terms",
    "Contract reference": "Reference",
    "Due date": "Due",
    "Vendor": "Vendor",
    "Supplier": "Vendor",
    "Invoice": "Invoice",
    "Invoice No": "Invoice",
    "PO": "PO",
    "Order ref": "PO",
    "Date": "Date",
    "Issued": "Date",
    "Total INR": "Total INR",
    "Amount due INR": "Total INR",
    "Final payable INR": "Total INR",
    "Tax INR": "Tax",
    "Charges INR": "Charges",
    "Freight INR": "Charges",
    "Bill to": "Buyer",
    "Currency": "Currency",
}
HEADERS = (
    "Item | Quantity | Unit price (INR)",
    "Description   Qty   Rate INR",
    "Item | SKU | Quantity | Unit price (INR)",
)



_RESERVED = frozenset(key.casefold() for key in LABELS)

def canonical_line(text):
    # Change label spelling and structural padding only. IDs retain case,
    # punctuation and trailing characters, including trailing spaces.
    label, colon, value = text.partition(":")
    if colon and label.endswith(" "):
        text = label.rstrip(" ") + ": " + value.lstrip(" ")
    if " | " in text and not colon:
        text = re.sub(r" +[|] +", " | ", text)
    return text


def parse(pages):
    fields, evidence, issues, states = {}, {}, [], {}
    titles, headings = [], []
    extended = False

    def put(key, value, source):
        evidence.setdefault(key, []).append(dict(**source, value=value))
        if key == "rows":
            fields.setdefault(key, []).append(value)
        elif key in fields:
            issues.append("Repeated or conflicting " + key)
            states[key] = "uncertain"
        else:
            fields[key] = value

    aliases = {label.casefold(): key for label, key in LABELS.items()}
    for label, key in [
        ("invoice no.", "Invoice"),
        ("invoice id", "Invoice"),
        ("issue date", "Date"),
        ("po no.", "PO"),
        ("po reference", "PO"),
        ("po number", "PO"),
    ]:
        aliases[label] = key
    for page in pages:
        if len(pages) > 1 and page["page"] == 1:
            issues.append("Multiple pages require verification")
        if page.get("annotated"):
            issues.append("Annotations require visual verification")
        if page["kind"] == "mixed":
            issues.append("Mixed page requires visual verification")
        if page.get("error") or not page["lines"]:
            issues.append("Unreadable page")
        for i, line in enumerate(page["lines"], 1):
            src = dict(page=page["page"], line=i, **line)
            s = canonical_line(line["text"])
            if page["kind"] == "digital" and line["method"] == "native" and metadata_line(s):
                continue
            table = re.fullmatch(
                r"Item [|] Quantity [|] Unit price [|] Amount [(]([A-Z]{3})[)]", s
            )
            if table:
                extended = True
                put("Currency", table[1], src)
                continue
            foreign = re.fullmatch(
                r"(Item [|] Quantity [|] Unit price )[(]([A-Z]{3})[)]", s
            )
            if foreign and foreign[2] != "INR":
                put("Currency", foreign[2], src)
                continue
            # Every monetary alias must participate in currency consistency checks.
            label = re.fullmatch(
                r"(Charges|Tax|Total|Subtotal|Freight|GST|Amount due|Grand Total|Final payable) ([a-z]{3}): (.+)",
                s,
                re.I | re.ASCII,
            )
            if label:
                page.setdefault("money_codes", []).append(label[2].upper())
                s = label[1] + " INR: " + label[3]
            if page["kind"] == "mixed" and line["method"] == "ocr":
                # Preserve the visual reading without duplicating native item rows.
                for key, pattern in [
                    ("Charges", r"freight(?: +INR[: ]*|[: ]+)([0-9.,]+)"),
                    ("Total INR", r"final payable(?: INR)?[: ]+([0-9.,]+)"),
                ]:
                    for m in re.finditer(pattern, s, re.I):
                        put(key, m[1], src)
                continue
            if s.upper() in ("INVOICE", "TAX INVOICE", "COMMERCIAL INVOICE"):
                titles.append(src)
            elif re.fullmatch(r"Description +Qty +Rate INR +Amount INR", s):
                extended = True
                put("Currency", "INR", src)
            elif s in HEADERS or (
                line["method"] == "ocr"
                and re.fullmatch(r"Description +Qty +Rate INR", s)
            ):
                put("Currency", "INR", src)
            elif ": " in s and s.split(": ", 1)[0].casefold() in aliases:
                label, value = s.split(": ", 1)
                if value.strip():
                    put(aliases[label.casefold()], value, src)
                else:
                    issues.append("Blank " + label)
            elif i == 1 and page["page"] == 1 and ": " not in s:
                headings.append(s)
            else:
                parts = s.split(" | ") if " | " in s else re.split(r" {2,}", s)
                printed = {}
                if extended:
                    if len(parts) != 4 or not re.fullmatch(MONEY, parts[-1], re.ASCII):
                        issues.append("Missing or invalid line amount: " + s)
                        continue
                    printed["amount"] = parts.pop().replace(",", "")
                if len(parts) == 1 and line["method"] == "ocr":
                    parts = s.rsplit(" ", 2)
                if (
                    len(parts) in (3, 4)
                    and all(v.strip() for v in parts)
                    and re.fullmatch("[1-9][0-9]{0,7}", parts[-2])
                    and re.fullmatch(MONEY, parts[-1])
                ):
                    put(
                        "rows",
                        dict(
                            item=parts[0],
                            sku=parts[1] if len(parts) == 4 else None,
                            quantity=int(parts[-2]),
                            price=parts[-1].replace(",", ""),
                            **printed,
                        ),
                        src,
                    )
                else:
                    issues.append("Unparsed line: " + s)
    if any(
        code != fields.get("Currency")
        for page in pages
        for code in page.get("money_codes", [])
    ):
        issues.append("Currency labels conflict")
    if not pages:
        issues.append("No readable pages")
    if len(titles) != 1 or (headings and headings != [fields.get("Vendor")]):
        issues.append("Document title or supplier conflict")
    visual = any(p["kind"] != "digital" and not p.get("ocr_consensus") for p in pages)
    for k in (*REQUIRED, "PO", "Currency", *fields):
        states.setdefault(
            k,
            ("unreadable" if visual else "missing")
            if k not in fields
            else "uncertain"
            if visual
            else "observed",
        )
    for k in ("Tax", "Charges", "Total INR", "Subtotal"):
        if k in fields:
            if not re.fullmatch(MONEY, fields[k], re.ASCII):
                states[k] = "uncertain"
            else:
                fields[k] = fields[k].replace(",", "")
    if "Date" in fields:
        try:
            if date.fromisoformat(fields["Date"]).isoformat() != fields["Date"]:
                raise ValueError
        except ValueError:
            states["Date"] = "uncertain"
    return dict(
        fields=fields, evidence=evidence, states=states, issues=issues, pages=pages
    )
