"""Pure membership/folder/receipt boundary rules."""
from .customer_scope import label
from .files.integrity import safe_name


def member_allowed(actor, customer, company, membership, user_enabled):
    if not actor or actor in ("Guest","Administrator") or not user_enabled:
        return False
    if not all(x and x.get("enabled") in (1,True) and x.get("name") for x in (customer,company,membership)):
        return False
    return (membership.get("member")==actor and company.get("customer")==customer["name"]==membership.get("customer")
            and company["name"]==membership.get("company_scope") and bool(company.get("configuration")))


def folder_allowed(folder,customer,company,membership,*,upload=False):
    return bool(folder and folder.get("enabled") in (1,True)
                and folder.get("customer")==customer.get("name")
                and folder.get("company_scope")==company.get("name")
                and folder.get("membership")==membership.get("name")
                and (not upload or folder.get("allow_upload") in (1,True)))


def folder_name(value):
    return safe_name(label(value))


def receipt_allowed(receipt,actor,customer,company,membership,folder):
    return bool(folder_allowed(folder,customer,company,membership)
                and receipt.get("customer")==customer.get("name")
                and receipt.get("company_scope")==company.get("name")
                and receipt.get("membership")==membership.get("name")
                and receipt.get("folder")==folder.get("name")
                and receipt.get("submitted_by")==actor)


def offset(value):
    if isinstance(value,str) and value.isascii() and value.isdecimal() and len(value)<=5:
        value=int(value)
    if type(value) is not int or not 0<=value<=10000:
        raise ValueError("Invalid page offset")
    return value


REQUEST_STATES=("Open","Completed","Cancelled")
INTAKE_STATES=("Queued","Screening","Received","Rejected","Interrupted - review")


def request_title(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=140 or any(ord(x)<32 or ord(x)==127 for x in value):
        raise ValueError("Enter a document request title up to 140 characters")
    return value.strip()


def request_transition(current,target):
    if current!="Open" or target not in ("Completed","Cancelled"):
        raise ValueError("Only an open request can be completed or cancelled")
    return target
