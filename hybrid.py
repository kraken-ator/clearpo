"""Advisory drafts only. The ledger always receives the original local fields."""

from copy import deepcopy
from decimal import Decimal, InvalidOperation

MONEY = {"Total INR", "Subtotal", "Tax", "Charges", "price", "amount", "quantity"}
EMPTY = (None, "", [])


def equivalent(key, a, b):
    if key == "rows":
        return len(a) == len(b) and all(
            equivalent(k, left.get(k), right.get(k))
            for left, right in zip(a, b)
            for k in ("sku", "item", "quantity", "price", "amount")
            if left.get(k) not in EMPTY and right.get(k) not in EMPTY
        )
    if key in MONEY:
        try:
            return Decimal(str(a)) == Decimal(str(b))
        except InvalidOperation:
            return False
    return a == b


def trusted(key, value, evidence):
    def high(path):
        return (evidence.get(path, {}).get("confidence") or 0) >= 0.8

    if key != "rows":
        return value if high(key) else None
    if not all(
        row.get(k) not in EMPTY and high(f"rows.{i}.{k}")
        for i, row in enumerate(value)
        for k in ("item", "quantity", "price")
    ):
        return None
    return [
        {k: v for k, v in row.items() if high(f"rows.{i}.{k}")}
        for i, row in enumerate(value)
    ]


def draft(original, azure, layout=None):
    fields = deepcopy(original)
    added, conflicts, withheld = {}, [], []
    cloud = azure["fields"]
    for source, values in (("Local layout", layout or {}), ("Azure", cloud)):
        for key, value in values.items():
            if value in EMPTY:
                continue
            if fields.get(key) not in EMPTY:
                if not equivalent(key, fields[key], value):
                    conflicts.append(
                        dict(
                            field=key,
                            local=fields[key],
                            source=source,
                            alternative=value,
                        )
                    )
                continue
            if source == "Azure":
                value = trusted(key, value, azure.get("evidence", {}))
                if value is None:
                    withheld.append(key)
                    continue
            fields[key] = value
            added[key] = source
    return dict(fields=fields, added=added, conflicts=conflicts, withheld=withheld)


def layout_fields(raw, pages):
    if len(pages) != 1:
        return {}
    from ApproachB.layout import Reader
    from extraction import parse

    reader = Reader(raw)
    if reader.kind != "invoice":
        return {}
    fields = parse(reader.read(raw))["fields"]
    # The experimental layout parser accepts loose aliases. Never insert
    # unrelated identifiers or delivery dates into a correction form.
    import re
    for line in pages[0].get("original_lines", pages[0]["lines"]):
        label = line["text"].partition(":")[0].strip().casefold()
        for key, pattern in (("Date",r"supply date|delivery date|billed"),
                             ("Invoice",r"serial no[.]?|voucher id"),
                             ("PO",r"requisition|client ref[.]?")):
            if re.fullmatch(pattern,label):
                fields.pop(key,None)
    return fields


def show_conflicts(draft, evidence):
    """Surface conflicting printed values even if the second reader misses them."""
    for key, entries in evidence.items():
        if key == "rows" or len(entries) < 2:
            continue
        original = entries[0]["value"]
        for entry in entries[1:]:
            alternative = entry["value"]
            if equivalent(key, original, alternative):
                continue
            if any(
                c["field"] == key and equivalent(key, c["alternative"], alternative)
                for c in draft["conflicts"]
            ):
                continue
            draft["conflicts"].append(
                dict(
                    field=key,
                    local=original,
                    alternative=alternative,
                    source="Page %s · %s"
                    % (entry.get("page", "?"), entry.get("method", "source")),
                )
            )
