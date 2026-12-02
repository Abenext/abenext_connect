"""Offline master-change preparation and approval rules.

No Frappe calls, transport or database writes. The caller must obtain company
and actor identities from an authenticated, authorized source, not a request
body. An approval here is not permission to dispatch to QuickBooks.
"""
from dataclasses import asdict, dataclass, replace
from decimal import Decimal, InvalidOperation
import hashlib
import json

from .qbxml import _match, _name, _validate, query

ACCOUNT_TYPES = frozenset((
    "Bank", "AccountsReceivable", "OtherCurrentAsset", "FixedAsset",
    "OtherAsset", "AccountsPayable", "CreditCard", "OtherCurrentLiability",
    "LongTermLiability", "Equity", "Income", "CostOfGoodsSold", "Expense",
    "OtherIncome", "OtherExpense",
))
INCOME_TYPES = frozenset(("Income", "OtherIncome"))


def _field(value, limit):
    if not isinstance(value, str) or len(value) > limit or any(
        ord(char) < 32 or ord(char) == 127 for char in value
    ):
        raise ValueError("Invalid master field")
    return value.strip()


def _required(value, limit):
    value = _field(value, limit)
    if not value:
        raise ValueError("Required value missing")
    return value


@dataclass(frozen=True)
class CompanyScope:
    mapping_id: str
    company_id: str

    def __post_init__(self):
        for value in (self.mapping_id, self.company_id):
            if _required(value, 140) != value:
                raise ValueError("Noncanonical company identity")


@dataclass(frozen=True)
class MasterIdentity:
    scope: CompanyScope
    kind: str
    list_id: str
    edit_sequence: str
    name: str
    active: bool = True
    account_type: str = ""
    sales_mode: str = ""

    def __post_init__(self):
        _validate(self.kind, "identity")
        _match(self.list_id, r"[A-Za-z0-9-]{5,90}", "ListID")
        _match(self.edit_sequence, r"[A-Za-z0-9-]{3,80}", "EditSequence")
        _required(self.name, 140)


@dataclass(frozen=True)
class MasterChange:
    scope: CompanyScope
    kind: str
    operation: str
    ref: str
    requested_by: str
    name: str
    email: str = ""
    phone: str = ""
    account_type: str = ""
    income_account: MasterIdentity | None = None
    sales_price: str = ""
    source: MasterIdentity | None = None
    status: str = "Draft"
    approved_by: str = ""
    approved_digest: str = ""

    @property
    def digest(self):
        payload = asdict(self)
        for field in ("status", "approved_by", "approved_digest"):
            payload.pop(field)
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()


def prepare_change(scope, kind, operation, ref, *, requested_by, name,
                   email="", phone="", account_type="", income_account=None,
                   sales_price=None, source=None):
    _validate(kind, ref)
    if not isinstance(scope, CompanyScope) or operation not in ("Add", "Mod"):
        raise ValueError("Invalid master change")
    name = _name(name, kind)
    requested_by = _required(requested_by, 140)
    email, phone = _field(email, 1023), _field(phone, 21)
    if operation == "Mod":
        if not isinstance(source, MasterIdentity) or (
            source.scope != scope or source.kind != kind
        ):
            raise ValueError("Verified same-company master identity required")
    elif source is not None:
        raise ValueError("New master cannot have an existing identity")
    if kind not in ("Customer", "Vendor") and (email or phone):
        raise ValueError("Contact fields only allowed on Customer/Vendor")
    if kind == "Account":
        if operation == "Add" and account_type not in ACCOUNT_TYPES:
            raise ValueError("Supported AccountType required")
        if operation == "Mod" and account_type:
            raise ValueError("Account type changes not supported")
    elif account_type:
        raise ValueError("AccountType only allowed on Account")
    price = ""
    if kind == "ItemService":
        if not isinstance(income_account, MasterIdentity) or (
            income_account.scope != scope or income_account.kind != "Account"
            or not income_account.active or income_account.account_type not in INCOME_TYPES
        ):
            raise ValueError("Active same-company Income/OtherIncome account required")
        if source is not None and source.sales_mode != "SalesOrPurchase":
            raise ValueError("Service pricing mode requires manual review")
        try:
            value = Decimal(str(sales_price))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError("Invalid sales price") from exc
        if not value.is_finite() or not 0 <= value <= Decimal("99999999.99") or value.as_tuple().exponent < -2:
            raise ValueError("Invalid sales price")
        price = format(value, ".2f")
    elif income_account is not None or sales_price is not None:
        raise ValueError("Item pricing fields only allowed on Service Item")
    return MasterChange(scope, kind, operation, ref, requested_by, name,
                        email, phone, account_type, income_account, price, source)


def submit(change, *, actor, scope):
    if change.scope != scope or actor != change.requested_by or change.status != "Draft":
        raise ValueError("Invalid submission")
    return replace(change, status="Pending Approval")


def approve(change, *, actor, scope):
    actor = _required(actor, 140)
    if change.scope != scope or change.status != "Pending Approval" or actor == change.requested_by:
        raise ValueError("Same-company independent approver required")
    return replace(change, status="Approved", approved_by=actor,
                   approved_digest=change.digest)


def reject(change, *, actor, scope):
    _required(actor, 140)
    if change.scope != scope or change.status not in ("Draft", "Pending Approval", "Approved"):
        raise ValueError("Invalid rejection")
    return replace(change, status="Rejected", approved_by="", approved_digest="")


def require_approval(change, scope):
    if (change.scope != scope or change.status != "Approved"
            or not change.approved_by or change.approved_by == change.requested_by
            or change.approved_digest != change.digest):
        raise ValueError("Current independent approval required")


def preflight_query(change, *, scope, ref):
    """Create a READ request before any proposed write."""
    require_approval(change, scope)
    if change.operation == "Mod" and change.source is not None:
        return query(change.kind, ref, list_id=change.source.list_id)
    if change.operation == "Add" and change.source is None:
        return query(change.kind, ref, full_name=change.name)
    raise ValueError("Inconsistent master operation")
