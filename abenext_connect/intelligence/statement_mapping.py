"""Account suggestions from independently approved same-account history."""
from collections import defaultdict
from .mapping_policy import normalized
from abenext_connect.finance.statement_reconcile import money


def scope(payload):
    fields = payload["fields"]
    institution = normalized(fields.get("Institution", ""))
    last = fields.get("Account Last Four", "")
    currency = fields.get("Currency", "")
    if not institution or len(last) != 4 or not last.isascii() or not last.isdecimal() or len(currency) != 3:
        return None
    return payload["kind"], institution, last, currency


def row_key(kind, row):
    a, b = ("Deposit", "Withdrawal") if kind == "Bank Statement" else ("Charge", "Credit/Payment")
    try:
        plus, minus = money(row.get(a, ""), optional=True), money(row.get(b, ""), optional=True)
        desc = normalized(row.get("Description", ""))
    except ValueError:
        return None
    if not desc or (plus > 0) == (minus > 0):
        return None
    return desc, "+" if plus > 0 else "-"


def suggest_accounts(payload, approved, records, provider):
    target = scope(payload)
    if payload["kind"] not in ("Bank Statement", "Credit Card Statement") or not target or provider not in ("Online", "Desktop"):
        return []
    ids = defaultdict(list)
    id_key = "id" if provider == "Online" else "list_id"
    for record in records:
        if record.get("kind") == "Account" and record.get("active") is True:
            ids[record[id_key]].append(record)
    evidence = defaultdict(lambda: defaultdict(set))
    for name, prior in approved:
        if scope(prior) != target:
            continue
        for row in prior["rows"]:
            key = row_key(prior["kind"], row)
            account = row.get("QuickBooks Account", "")
            if key and account:
                evidence[key][account].add(name)
    result = []
    for i, row in enumerate(payload["rows"]):
        if row.get("QuickBooks Account"):
            continue
        found = evidence.get(row_key(payload["kind"], row), {})
        if len(found) != 1:
            continue
        account, sources = next(iter(found.items()))
        if len(sources) < 2 or len(ids[account]) != 1:
            continue
        result.append({"row": i, "list_id": account, "name": ids[account][0]["name"], "approved_examples": len(sources)})
    return result

def restore_row_positions(matches, original, normalized_rows):
    """Translate compacted review indexes to original UI row indexes safely."""
    positions = [i for i, row in enumerate(original)
                 if any(value.strip() for value in row.values())]
    if len(positions) != len(normalized_rows):
        raise ValueError("Statement row positions changed; refresh suggestions")
    result = []
    for match in matches:
        index = match["row"]
        if type(index) is not int or not 0 <= index < len(positions):
            raise ValueError("Invalid statement suggestion row")
        result.append({**match, "row": positions[index]})
    return result
