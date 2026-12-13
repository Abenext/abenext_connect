"""Bounded polling of already received Frappe mail; no mailbox login or send."""
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard, usage
from abenext_connect.finance import desktop_probe as probe
from . import api,email_api,email_policy

DOCTYPE="Abenext Connect Email Schedule"
BATCH=5


def _name(channel):
    return c.rules.key("email-schedule",channel)


def _licensed(owner,company):
    return all(guard.scoped_available(k,owner.name,company.name)
               for k in ("connect.mail","connect.chat","connect.automation"))


def _ready(owner,company):
    return (frappe.conf.get("abenext_connect_email_intake_verified") is True
            and frappe.conf.get("abenext_connect_email_schedule_verified") is True
            and _licensed(owner,company))


def _current(row,ch,owner,company,cfg):
    return bool(row and row.customer==owner.name and row.company_scope==company.name
        and row.configuration==cfg.name and row.configuration_revision==str(cfg.modified)
        and row.channel==ch.name and int(row.channel_revision)==int(ch.revision))


def _view(row,ch,owner,company,cfg):
    current=_current(row,ch,owner,company,cfg)
    return {"requested":bool(current and row.requested),"effective":bool(current and row.requested and _ready(owner,company)),
            "status":row.status if current else "Not configured","cursor":str(row.cursor_created) if current else "",
            "checked_at":str(row.checked_at) if current and row.checked_at else ""}


@frappe.whitelist(methods=["GET"])
def status(company_scope,channel):
    probe._admin()
    ch,owner,company,cfg=email_api._context(company_scope,channel)
    name=_name(ch.name)
    row=frappe.get_doc(DOCTYPE,name) if frappe.db.exists(DOCTYPE,name) else None
    return _view(row,ch,owner,company,cfg)


@frappe.whitelist(methods=["POST"])
def configure(company_scope,channel,requested,confirmation):
    probe._admin()
    if type(requested) is not bool or confirmation!="CONFIRM_DEDICATED_MAILBOX_AUTOMATION":
        frappe.throw("Confirm dedicated mailbox and future intake.",frappe.ValidationError)
    with probe._lock():
        ch,owner,company,cfg=email_api._context(company_scope,channel)
        name=_name(ch.name)
        row=frappe.get_doc(DOCTYPE,name) if frappe.db.exists(DOCTYPE,name) else None
        if row and not _current(row,ch,owner,company,cfg):
            frappe.throw("Stale schedule needs operator review.",frappe.PermissionError)
        now=now_datetime()
        values={"requested":int(requested),"changed_by":frappe.session.user,"changed_at":now,
            "status":"Requested - gated" if requested else "Disabled"}
        # Start prospectively, never import historic mailbox automatically.
        if not row:
            row=c._insert(DOCTYPE,name,{**values,"customer":owner.name,"company_scope":company.name,
                "configuration":cfg.name,"configuration_revision":str(cfg.modified),"channel":ch.name,
                "channel_revision":int(ch.revision),"cursor_created":now,"cursor_name":"","checked_at":now})
        else:
            if requested and not row.requested:
                values.update(cursor_created=now,cursor_name="")
            frappe.db.set_value(DOCTYPE,row.name,values)
        frappe.db.commit()
        return _view(frappe.get_doc(DOCTYPE,name),ch,owner,company,cfg)


def tick():
    # No new intake work without central entitlement.
    if not all(guard.allowed(k) for k in ("connect.mail","connect.chat","connect.automation")):return
    if frappe.conf.get("abenext_connect_email_schedule_verified") is not True:return
    rows=frappe.get_all(DOCTYPE,filters={"requested":1},fields=["name"],order_by="checked_at asc,name asc",limit_page_length=5)
    for entry in rows:
        try:
            with probe._lock():
                row=c._get(DOCTYPE,entry.name)
                ch,owner,company,cfg=email_api._context(row.company_scope,row.channel)
                if not row.requested or row.changed_by!="Administrator" or not frappe.db.get_value("User",row.changed_by,"enabled") or not _current(row,ch,owner,company,cfg) or not _ready(owner,company):
                    continue
                # Stable keyset cursor; scope to the exact dedicated account.
                records=frappe.db.sql("""SELECT name, creation FROM tabCommunication
                    WHERE email_account=%s AND sent_or_received='Received'
                    AND communication_medium='Email' AND communication_type='Communication'
                    AND (creation>%s OR (creation=%s AND name>%s))
                    ORDER BY creation,name LIMIT 5""",
                    (ch.email_account,row.cursor_created,row.cursor_created,row.cursor_name or ""),as_dict=True)
                for item in records:
                    if not _ready(owner,company):break
                    source=frappe.get_doc("Communication",item.name)
                    try:email_policy.evidence(source.as_dict(),ch.email_account)
                    except ValueError:
                        # Unsupported text requires manual review, not HTML fallback.
                        frappe.db.set_value(DOCTYPE,row.name,{"cursor_created":item.creation,"cursor_name":item.name,
                            "status":"Unsupported email skipped - manual review","checked_at":now_datetime()})
                        frappe.db.commit()
                        continue
                    args=dict(customer=owner.name,company_scope=company.name,feature="connect.mail",
                        action="schedule",operation_id=c.rules.key("email-scheduled-intake-v2",row.name,item.name),
                        payload={"channel":ch.name,"revision":int(ch.revision),"configuration_revision":str(cfg.modified),
                                 "communication":item.name,"evidence":c.rules.key(email_policy.evidence(source.as_dict(),ch.email_account))})
                    if not usage.completed_used(**args):
                        usage.execute(**args,invoke=lambda:email_api._import_current(ch,owner,company,cfg,item.name,row.changed_by))
                    frappe.db.set_value(DOCTYPE,row.name,{"cursor_created":item.creation,"cursor_name":item.name,
                        "status":"Processed received text","checked_at":now_datetime()})
                    frappe.db.commit()
                if not records:
                    frappe.db.set_value(DOCTYPE,row.name,{"checked_at":now_datetime(),"status":"No new received text"})
                    frappe.db.commit()
        except Exception:
            frappe.db.rollback()
            # Leave cursor on failed item; explicit disable/review required.
            try:
                with probe._lock():
                    frappe.db.set_value(DOCTYPE,entry.name,{"requested":0,"status":"Interrupted - review","checked_at":now_datetime()})
                    frappe.db.commit()
            except Exception:frappe.db.rollback()
