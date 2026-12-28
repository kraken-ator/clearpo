"""Strict reader for a single native table with independently printed extensions.
Abort to ordinary review extraction if any field, column, or footer is unexplained.
"""

from datetime import datetime
import re
from decimal import Decimal, ROUND_HALF_UP

HEAD = {
    "item description": "item", "product": "item", "product name": "item",
    "units": "q", "qty.": "q", "quantity billed": "q",
    "price per unit": "price", "rate per unit": "price", "incl. gst": "price",
    "line total": "amount", "line amount": "amount", "extended amount": "amount",
    "description": "item",
    "article": "item",
    "goods / model": "item",
    "particulars": "item",
    "goods": "item",
    "model": "item",
    "item": "item",
    "artikel": "item",
    "qty": "q",
    "quantity": "q",
    "nos.": "q",
    "menge": "q",
    "rate": "price",
    "unit price": "price",
    "unit rate": "price",
    "einzelpreis": "price",
    "amount": "amount",
    "extension": "amount",
    "value": "amount",
    "betrag": "amount",
}
# Preserve ambiguous labels for review without granting them an invoice meaning.
UNCERTAIN = {"supply date","billed","requisition","client ref","serial no.","voucher id"}
LABEL = {
    **{name:name for name in UNCERTAIN},
    "gstin": "GSTIN",
    "date of issue": "Date", "invoice issued on": "Date", "invoice no.": "Invoice",
    "invoice #": "Invoice", "invoice no": "Invoice", "invoice identifier": "Invoice",
    "purchase order number": "PO", "po reference": "PO", "purchase order no.": "PO",
    "po number": "PO", "po no.": "PO", "supplier gstin": "GSTIN",
    "invoice number": "Invoice",
    "invoice id": "Invoice",
    "billing reference": "Invoice",
    "bill no.": "Invoice",
    "document id": "Invoice",
    "rechnungsnummer": "Invoice",
    "invoice date": "Date",
    "issue date": "Date",
    "raised on": "Date",
    "issued at": "Date",
    "datum": "Date",
    "purchase order": "PO",
    "your order": "PO",
    "buyer order": "PO",
    "client po": "PO",
    "po ref.": "PO",
    "bestellnummer": "PO",
    "currency": "Currency",
    "bill to": "Bill to",
    "ship to": "Ship to",
}
TAIL = {
    "net amount due": "Total", "invoice total": "Total", "sub-total": "Subtotal",
    "total gst": "Tax", "gst": "Tax", "igst": "Tax", "included gst": "Tax",
    "subtotal": "Subtotal",
    "merchandise": "Subtotal",
    "tax": "Tax",
    "vat": "Tax",
    "other charges": "Charges",
    "freight": "Charges",
    "charges": "Charges",
    "amount due": "Total",
    "total": "Total",
    "grand total": "Total",
    "net payable": "Total",
    "balance due": "Total",
    "please remit": "Total",
}


def read(lines):
    try:
        return decode(lines)
    except (IndexError, KeyError, ValueError):
        return None


def decode(lines):
    text = [v for v in lines if v]
    if len(text) < 10 or len(text) > 900:
        return
    if text[-2:] == ["SYNTHETIC DOCUMENT    /    NO PAYMENT DUE", "1 / 1"]:
        text = text[:-2]
    titles = {"invoice", "commercial invoice", "tax invoice", "rechnung"}
    if sum(t.casefold() in titles for t in text) != 1:
        return
    title, vendor = text[:2]
    if vendor.casefold() in titles:
        title, vendor = vendor, title
    if title.casefold() not in titles or ":" in vendor:
        return
    german = title.casefold() == "rechnung"

    def money(s):
        if german:
            if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:[.][0-9]{3})+),[0-9]{2}", s):
                raise ValueError
            return s.replace(".", "").replace(",", ".")
        if cur=="INR" and re.fullmatch(r"[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3}(?:[.][0-9]{1,2})?", s):
            return s.replace(",", "")
        if not re.fullmatch(
            r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:[.][0-9]{1,2})?", s
        ):
            raise ValueError
        return s.replace(",", "")

    i = 2

    def take():
        nonlocal i
        v = text[i]
        i += 1
        return v

    def pair(mapping):
        k, sep, v = take().partition(": ")
        key = mapping[k.casefold()]
        return key, v if sep else take()

    fields = {}
    while text[i].casefold().partition(": ")[0] in LABEL:
        k, v = pair(LABEL)
        if k in fields or not v.strip():
            return
        if k == "Ship to" and (
            ":" in v or re.search(r"\b(total|tax|charges|invoice|payable)\b", v, re.I)
        ):
            return
        fields[k] = v
    cur = fields["Currency"]
    if not re.fullmatch("[A-Z]{3}", cur):
        return
    day = fields.get("Date")
    if not day and not UNCERTAIN.intersection(fields):
        return
    if german and day:
        day = datetime.strptime(day, "%d.%m.%Y").date().isoformat()
    elif day and "/" in day:
        a, b, y = map(int, day.split("/"))
        if max(a, b) <= 12:
            return
        day = datetime(y, min(a, b), max(a, b)).date().isoformat()
    header = take()
    grouped = bool(re.search(" {2,}", header))

    def values(first):
        return re.split(" {2,}", first) if grouped else [first, take(), take(), take()]

    columns = [t.casefold() for t in values(header)]
    inclusive_column = "incl. gst" in columns
    keys = [HEAD[t] for t in columns]
    if len(keys) != 4 or set(keys) != {"item", "price", "q", "amount"}:
        return
    rows = []
    def is_summary(s):
        return s.casefold().partition(": ")[0] in TAIL or bool(re.match(r"(?:[csi]?gst\b|unit prices )",s,re.I))

    while not is_summary(text[i]):
        cells = values(take())
        if len(cells) != 4:
            return
        row = dict(zip(keys, cells))
        if not re.fullmatch("[1-9][0-9]{0,7}", row["q"]) or "|" in row["item"]:
            return
        rows.append(
            " | ".join(
                [row["item"], row["q"], money(row["price"]), money(row["amount"])]
            )
        )
    if not rows:
        return
    tail, parts, basis = {}, {}, None
    gst = inclusive_column or "GSTIN" in fields
    while i < len(text):
        label = text[i].casefold().partition(": ")[0]
        if label in ("unit prices inclusive of tax","unit prices exclusive of tax"):
            if basis or ":" in text[i]:
                return
            basis = "Inclusive" if "inclusive" in label else "Exclusive"
            take()
            continue
        component = re.fullmatch(r"([csi]gst)(?: +([0-9]{1,2}(?:[.][0-9]{1,2})?)%)?",label)
        if component:
            name, rate = component.groups()
            if name in parts or "Tax" in tail:
                return
            _, v = pair({label:name})
            parts[name] = (rate, Decimal(money(v.removeprefix(cur+" "))))
            gst = True
            continue
        if label=="included gst":
            if basis=="Exclusive":
                return
            inclusive_column=True
        if "gst" in label:
            gst=True
        k, v = pair(TAIL)
        if k in tail or (k=="Tax" and parts):
            return
        tail[k] = money(v.removeprefix(cur + " "))
    if gst and cur!="INR":
        return
    if inclusive_column:
        if basis=="Exclusive":
            return
        basis="Inclusive"
    if parts:
        if set(parts) not in ({"cgst","sgst"},{"igst"}):
            return
        if "cgst" in parts and parts["cgst"]!=parts["sgst"]:
            return
        tax=sum(v for _,v in parts.values())
        net=Decimal(tail["Subtotal"])-(tax if basis=="Inclusive" else 0)
        for rate,v in parts.values():
            if rate is not None and (net*Decimal(rate)/100).quantize(Decimal(".01"),rounding=ROUND_HALF_UP)!=v:
                return
        tail["Tax"]=format(tax,"f")
    if set(tail)!={"Subtotal","Tax","Charges","Total"}:
        return
    seq = ["INVOICE", "Vendor: " + vendor]
    for key in ("Invoice", "Date", "PO"):
        if key in fields:
            seq.append(key + ": " + (day if key=="Date" else fields[key]))
        elif not UNCERTAIN.intersection(fields):
            return
    # The ordinary parser flags these lines and forces review. Keep their values exact.
    for key in fields:
        if key in UNCERTAIN:
            seq.append("Unverified " + key + ": " + fields[key])
    if basis:
        seq.append("Tax basis: "+basis)
    if "GSTIN" in fields:
        seq.append("GSTIN: "+fields["GSTIN"])
    if "Bill to" in fields:
        seq.append("Bill to: " + fields["Bill to"])
    seq += ["Item | Quantity | Unit price | Amount (" + cur + ")", *rows]
    seq.extend(k + " " + cur + ": " + v for k, v in tail.items())
    return seq
