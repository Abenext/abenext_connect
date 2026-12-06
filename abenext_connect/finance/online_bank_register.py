"""Bounded read-only Online bank comparison; not a complete register."""
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from . import online_protocol as q, statement_reconcile as rec

ENTITIES = ("Purchase", "Deposit")


def query(entity, start, end):
    if entity not in ENTITIES or not 0 <= (date.fromisoformat(rec.iso(end))-date.fromisoformat(rec.iso(start))).days <= 92:
        raise ValueError("Online bank comparison supports up to 93 days")
    return "SELECT * FROM " + entity + " WHERE TxnDate >= '" + start + "' AND TxnDate <= '" + end + "' MAXRESULTS 100"


def reference(row, key):
    value = row.get(key)
    return value.get("value") if isinstance(value, dict) else None


def parse(response, entity, account, currency, start, end):
    query(entity, start, end)
    q.realm(account)
    data = response.get("QueryResponse") if isinstance(response, dict) else None
    if not isinstance(data, dict) or set(data) - {entity, "startPosition", "maxResults", "totalCount"}:
        raise ValueError("Invalid Online query response")
    rows = data.get(entity, [])
    if not isinstance(rows, list) or len(rows) >= 100 or (rows and data.get("startPosition", 1) != 1):
        raise ValueError("Online result limit reached; narrower period required")
    if type(data.get("totalCount", len(rows))) is not int or data.get("totalCount", len(rows)) > len(rows):
        raise ValueError("Incomplete Online response")
    results, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Unexpected Online row")
        identity = q.realm(row.get("Id"))
        if identity in seen:
            raise ValueError("Duplicate Online transaction identity")
        seen.add(identity)
        key = "AccountRef" if entity == "Purchase" else "DepositToAccountRef"
        if reference(row, key) != account or reference(row, "CurrencyRef") != currency:
            continue
        when = rec.iso(row.get("TxnDate"))
        if not start <= when <= end:
            raise ValueError("Online transaction outside requested period")
        if entity == "Purchase" and row.get("Credit") is not False:
            continue  # No inference of credit/reversal direction.
        raw = row.get("TotalAmt")
        if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
            raise ValueError("Invalid Online amount")
        try:
            value = Decimal(str(raw))
            if not value.is_finite() or value <= 0 or value >= Decimal("1000000000000") or value != value.quantize(Decimal("0.01")):
                raise ValueError("Invalid Online amount")
        except InvalidOperation:
            raise ValueError("Invalid Online amount") from None
        ref = row.get("DocNumber") or ""
        if not isinstance(ref, str) or len(ref) > 140 or any(ord(ch)<32 or ord(ch)==127 for ch in ref):
            raise ValueError("Invalid Online reference")
        results.append({"txn_id":entity+":"+identity,"date":when,"reference":ref,
                        "amount":format(-value if entity=="Purchase" else value, ".2f")})
    return results


def register(environment, realm, bearer, account, summary):
    if summary["kind"] != "Bank Statement":
        raise ValueError("Online comparison currently supports bank accounts only")
    start, end = summary["period_start"], summary["period_end"]
    rows = []
    for entity in ENTITIES:
        response = q._json("GET", q.base(environment, realm)+"/query?"+urlencode({"query":query(entity,start,end)}), bearer=bearer)
        rows.extend(parse(response, entity, account, summary["currency"], start, end))
    return rows
