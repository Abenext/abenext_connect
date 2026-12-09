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


def due_date(value):
    from datetime import date
    if value in (None,""):
        return ""
    if not isinstance(value,str) or len(value)!=10:
        raise ValueError("Use a valid due date (YYYY-MM-DD)")
    try:
        parsed=date.fromisoformat(value)
    except ValueError:
        raise ValueError("Use a valid due date (YYYY-MM-DD)") from None
    if parsed.isoformat()!=value:
        raise ValueError("Use a valid due date (YYYY-MM-DD)")
    return value


def overdue(status,due,today):
    return bool(status=="Open" and due and str(due)<str(today))


def export_cell(value):
    # Prevent spreadsheet formula injection, including leading whitespace/control characters.
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        return value
    text=str(value if value is not None else "")
    if text.lstrip().startswith(("=","+","-","@")) or text.startswith(("\t","\r","\n")):
        return "'"+text
    return text


def reminder_text(title,due,channel):
    if channel not in ("Email","WhatsApp"):
        raise ValueError("Select Email or WhatsApp")
    title=request_title(title)
    due=due_date(due)
    return "Please sign in to your Abenext Connect customer portal to submit the requested document: "+title+(" (due "+due+")" if due else "")+". Thank you."


PORTAL_ACCENTS=("Abenext","Blue","Teal","Slate")


def portal_text(value,limit):
    if not isinstance(value,str) or len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError("Invalid portal text")
    return value.strip()


def branding(title,welcome,accent):
    if accent not in PORTAL_ACCENTS:
        raise ValueError("Select an approved portal accent")
    return {"portal_title":portal_text(title,100),"portal_welcome":portal_text(welcome,240),"portal_accent":accent}


def category(value):
    return portal_text(value,80) or "General"


def welcome_draft(customer,company):
    return ("Welcome to "+portal_text(customer,140)+". Your Abenext Connect membership is assigned for "+portal_text(company,140)+". Sign in to the customer portal using your existing authorized account when your administrator confirms access is active. Never share your password or upload documents outside your assigned folders.")
