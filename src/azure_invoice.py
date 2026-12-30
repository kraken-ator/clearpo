"""Optional F0 invoice extraction. No credentials in logs or HTTP responses."""

import os, re, json, time
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit
from decimal import Decimal


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def configured():
    return bool(
        os.getenv("CLEARPO_AZURE_TIER") == "F0"
        and os.getenv("CLEARPO_AZURE_KEY")
        and re.fullmatch(
            r"https://[a-zA-Z0-9-]+\.cognitiveservices\.azure\.com/?",
            os.getenv("CLEARPO_AZURE_ENDPOINT", ""),
        )
    )


def analyze(raw, pages, opener=None):
    if not configured() or not 1 <= pages <= 2:
        raise ValueError("Unavailable or page limit")
    base = os.environ["CLEARPO_AZURE_ENDPOINT"].rstrip("/")
    headers = {
        "Ocp-Apim-Subscription-Key": os.environ["CLEARPO_AZURE_KEY"],
        "Content-Type": "application/pdf",
    }
    client = opener or build_opener(NoRedirect)
    path = "/documentintelligence/documentModels/prebuilt-invoice"
    url = base + path + ":analyze?api-version=2024-11-30"
    with client.open(Request(url, raw, headers), timeout=15) as answer:
        location = answer.headers["Operation-Location"]
    if (
        not location.startswith(base + "/documentintelligence/")
        or urlsplit(location).netloc != urlsplit(base).netloc
    ):
        raise ValueError("Unexpected polling host")
    for _ in range(20):
        time.sleep(2)
        with client.open(Request(location, headers=headers), timeout=10) as response:
            result = json.load(response)
        if result["status"] == "succeeded":
            return unpack(result["analyzeResult"])
        if result["status"] == "failed":
            break
    raise ValueError("Analysis incomplete")


def unpack(result):
    docs = result.get("documents", [])
    if len(docs) != 1:
        raise ValueError("Expected one invoice")
    f = docs[0]["fields"]
    vals, proof, currencies = {}, {}, set()

    def take(obj, key, label):
        node = obj.get(key, {})
        if not node:
            return ""
        proof[label] = {
            k: node[k]
            for k in ("content", "confidence", "boundingRegions", "spans")
            if k in node
        }
        if "valueCurrency" in node:
            m = node["valueCurrency"]
            if m.get("currencyCode"):
                currencies.add(m["currencyCode"])
            return str(m.get("amount", ""))
        for prop in ("valueString", "valueDate", "valueNumber", "content"):
            if prop in node:
                return str(node[prop])
        return ""

    for key, label in {
        "VendorName": "Vendor",
        "InvoiceId": "Invoice",
        "InvoiceDate": "Date",
        "PurchaseOrder": "PO",
        "InvoiceTotal": "Total INR",
        "TotalTax": "Tax",
        "SubTotal": "Subtotal",
        "DueDate": "Due",
        "PaymentTerm": "Terms",
        "CustomerName": "Buyer",
    }.items():
        v = take(f, key, label)
        if v:
            vals[label] = v
    vals["rows"] = []
    for i, line in enumerate(f.get("Items", {}).get("valueArray", [])):
        row = {
            b: take(line["valueObject"], a, f"rows.{i}.{b}")
            for a, b in [
                ("Description", "item"),
                ("ProductCode", "sku"),
                ("Quantity", "quantity"),
                ("UnitPrice", "price"),
                ("Amount", "amount"),
            ]
        }
        if re.fullmatch(r"\d+\.0+", row["quantity"]):
            row["quantity"] = str(int(Decimal(row["quantity"])))
        vals["rows"].append(row)
    if len(currencies) == 1:
        vals["Currency"] = currencies.pop()
    if len(currencies) > 1:
        raise ValueError("Mixed currencies")
    return dict(
        fields=vals, evidence=proof, provider="Azure prebuilt-invoice 2024-11-30"
    )
