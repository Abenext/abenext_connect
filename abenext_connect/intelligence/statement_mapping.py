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
    if payload["kind"] not in ("Bank Statement", "Credit Card Statement") or provider not in ("Online", "Desktop"):
        return []
    ids = defaultdict(list)
    id_key = "id" if provider == "Online" else "list_id"
    for record in records:
        if record.get("kind") == "Account" and record.get("active") is True:
            ids[record[id_key]].append(record)
    evidence = defaultdict(lambda: defaultdict(set))
    for name, prior in approved:
        if target is None or scope(prior) != target:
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
        if not found:
            fee = explicit_bank_fee(payload["kind"], row, records, provider)
            if fee:
                result.append({"row": i, **fee, "approved_examples": 0, "basis": "Explicit bank fee label"})
            continue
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


def explicit_bank_fee(kind, row, records, provider):
    """Only an unambiguous printed fee and one active matching expense master.

    Transfers, merchant payments, interest, reversals and inferred categories
    are not automatic mappings. These remain review suggestions, not posting.
    """
    import re
    if kind != "Bank Statement":
        return None
    desc = normalized(row.get("Description", ""))
    if not re.fullmatch(r"(?:monthly (?:maintenance|service) fee|bank (?:service charge|service fee|charges)|service fee|wire transfer fee|incoming wire fee|outgoing wire fee|international wire fee|account maintenance fee|overdraft fee|returned item fee|bank service charges|monthly service charge)(?:[ .-]+)?", desc):
        return None
    try:
        if money(row.get("Withdrawal", ""), optional=True) <= 0 or money(row.get("Deposit", ""), optional=True) != 0:
            return None
    except ValueError:
        return None
    id_key, type_key = ("id", "type") if provider == "Online" else ("list_id", "account_type")
    names = {"bank service charges", "bank charges", "bank fees", "bank service fees"}
    candidates = [record for record in records if record.get("kind") == "Account"
                  and record.get("active") is True and record.get(type_key) == "Expense"
                  and normalized(record.get("name", "")) in names and record.get(id_key)]
    if len(candidates) != 1:
        return None
    account = candidates[0]
    if sum(r.get(id_key)==account[id_key] for r in records if r.get("kind")=="Account" and r.get("active") is True)!=1:
        return None
    return {"list_id": account[id_key], "name": account["name"]}


def transaction_candidates(payload, records, provider):
    """Describe statement evidence, without mapping a party to an account.

    A full exact master name within a description is a review candidate only.
    A transfer label does not prove that both accounts belong to the company.
    """
    import re
    kind=payload["kind"]
    if kind not in ("Bank Statement","Credit Card Statement") or provider not in ("Desktop","Online"):
        return []
    id_key="id" if provider=="Online" else "list_id"
    def canonical(value):
        return normalized(value.replace("\u0092","'").replace("\u2019","'").replace("\u2018","'"))
    parties=[]
    for record in records:
        if record.get("kind") not in ("Customer","Vendor") or record.get("active") is not True or not record.get(id_key):
            continue
        try:
            name=canonical(record["name"])
        except (ValueError,TypeError,AttributeError):
            continue
        # Avoid matching short/common abbreviations inside unrelated words.
        if len(name)>=6 and sum(ch.isalnum() for ch in name)>=6:
            parties.append((name,record))
    result=[]
    for index,row in enumerate(payload["rows"]):
        key=row_key(kind,row)
        if not key:
            continue
        desc=canonical(row["Description"])
        direction=key[1]
        if explicit_bank_fee(kind,row,records,provider):
            label="Bank fee"
        elif re.search(r"\b(?:reversal|refund|chargeback|returned payment)\b",desc):
            label="Refund / reversal candidate"
        elif re.search(r"\b(?:online banking transfer|internal transfer|account transfer|transfer (?:from|to)|wire (?:transfer|type)|ach transfer)\b",desc):
            label="Transfer candidate"
        elif kind=="Credit Card Statement" and direction=="-" and re.search(r"\b(?:payment|autopay)\b",desc):
            label="Card payment candidate"
        elif kind=="Credit Card Statement":
            label="Card charge" if direction=="+" else "Card credit"
        else:
            label="Receipt candidate" if direction=="+" else "Payment candidate"
        matches=[]
        for name,record in parties:
            if re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",desc):
                matches.append({"kind":record["kind"],"name":record["name"],"list_id":record[id_key]})
        # A named customer/vendor does not determine invoice, bill, expense,
        # transfer or revenue treatment. Return no inferred posting account.
        result.append({"row":index,"transaction_type":label,
                       "party_candidates":matches[:5],"party_count":len(matches),
                       "review_required":True})
    return result
