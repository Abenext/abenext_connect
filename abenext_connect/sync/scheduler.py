"""Durable read-only jobs. No impersonation, financial writes or file transfers.

Central entitlements, exact company scope and operator worker verification
are required. Every provider page has a durable grant fence.
"""
import hashlib
import json
import secrets
import time
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard, usage
from abenext_connect.customer_scope import key
from abenext_connect.finance import desktop_probe as probe, online_api as online, online_protocol as q
from abenext_connect.files import sharefile_api as sf, sharefile_import_api as imports, sharefile_protocol as protocol
from . import schedule_policy as p

SCHEDULE="Abenext Connect Sync Schedule"
RUN="Abenext Connect Sync Run"


def _now():
    return int(time.time())


def _epoch(value):
    try:return int(value or 0)
    except (ValueError,TypeError):return 0


def _operator():
    return frappe.conf.get("abenext_connect_read_scheduler_verified") is True


def _entitled(integration,customer=None,company_scope=None):
    features=("connect.automation",p.INTEGRATIONS[integration])
    if customer is None and company_scope is None:
        # Coarse prefilter only, never a dispatch authorization.
        return all(guard.allowed(k) for k in features)
    return all(guard.scoped_available(k,customer,company_scope) for k in features)


def _scope(company_scope,integration):
    company=c._active(c._get(c.COMPANY,company_scope))
    owner=c._active(c._get(c.CUSTOMER,company.customer))
    cfg=frappe.get_doc(probe.DOCTYPE,company.configuration)
    if integration=="QuickBooks Online":
        if cfg.provider!="Online":raise ValueError("Online company required")
        conn=online._doc(cfg,company,owner)
        if not conn.authorized:raise ValueError("Authorize Online company")
        mapping=key(conn.environment,conn.realm_id,conn.connection_generation)
    elif integration=="ShareFile":
        conn=frappe.get_doc(sf.DOCTYPE,sf._key(cfg.name))
        if conn.configuration!=cfg.name or conn.configuration_revision!=str(cfg.modified) or not conn.authorized or not conn.folder_id:
            raise ValueError("Authorize and map ShareFile folder")
        mapping=imports._scope(conn)
    else:raise ValueError("Unsupported schedule")
    digest=key(integration,owner.name,company.name,cfg.name,str(cfg.modified),mapping)
    return owner,company,cfg,conn,digest


def _current(row):
    owner,company,cfg,conn,digest=_scope(row.company_scope,row.integration)
    if owner.name!=row.customer or cfg.name!=row.configuration or str(cfg.modified)!=row.configuration_revision or digest!=row.mapping_digest:
        raise ValueError("Mapping changed")
    return owner,company,cfg,conn


def _view(row):
    active=bool(row.requested and _operator() and _entitled(row.integration,row.customer,row.company_scope))
    return {"name":row.name,"integration":row.integration,"frequency":row.frequency,
        "requested":bool(row.requested),"effective_enabled":active,"state":row.state,
        "next_due_epoch":_epoch(row.next_due) if active else None,"last_run":row.last_run or ""}


@frappe.whitelist(methods=["GET"])
def schedules(company_scope):
    probe._admin()
    company=c._get(c.COMPANY,company_scope)
    rows=frappe.get_all(SCHEDULE,filters={"customer":company.customer,"company_scope":company.name},
        fields=["name","customer","company_scope","integration","frequency","requested","state","next_due","last_run"],limit_page_length=2)
    return [_view(r) for r in rows]


@frappe.whitelist(methods=["POST"])
def configure(company_scope,integration,frequency,requested):
    probe._admin()
    try:p.settings(integration,frequency,requested)
    except ValueError as exc:frappe.throw(str(exc),frappe.ValidationError)
    with probe._lock():
        owner,company,cfg,conn,digest=_scope(company_scope,integration)
        name=key("scheduled-read",company.name,integration)
        old=frappe.db.get_value(SCHEDULE,name,"last_run")
        if old and frappe.db.get_value(RUN,old,"state") in p.ACTIVE:
            frappe.throw("Resolve active run before changing schedule.",frappe.ValidationError)
        data={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"integration":integration,"mapping_digest":digest,
            "frequency":frequency,"requested":int(requested),"generation":secrets.token_hex(16),
            "next_due":str(p.next_slot(_now(),frequency)) if requested else "",
            "state":"Requested; activation blocked" if requested and not (_operator() and _entitled(integration,owner.name,company.name)) else "Requested" if requested else "Disabled",
            "changed_by":frappe.session.user,"changed_at":now_datetime()}
        if frappe.db.exists(SCHEDULE,name):frappe.db.set_value(SCHEDULE,name,data)
        else:c._insert(SCHEDULE,name,data)
        frappe.db.commit()
        return _view(frappe.get_doc(SCHEDULE,name))


@frappe.whitelist(methods=["GET"])
def history(company_scope):
    probe._admin()
    company=c._get(c.COMPANY,company_scope)
    rows=frappe.get_all(RUN,filters={"customer":company.customer,"company_scope":company.name},
        fields=["name","integration","state","slot","reason","result_json"],order_by="creation desc",limit_page_length=50)
    return [{"name":r.name,"integration":r.integration,"state":r.state,"slot":_epoch(r.slot),
        "reason":r.reason,"result":json.loads(r.result_json) if r.result_json else None} for r in rows]


def tick():
    if not _operator():return
    allowed=[k for k in p.INTEGRATIONS if _entitled(k)]
    if not allowed:return
    now=_now()
    # All due values written by configure are UTC epoch strings, ten digits
    # for present-day deployments. The due predicate is rechecked numerically.
    rows=frappe.get_all(SCHEDULE,filters={"requested":1,"integration":["in",allowed],
        "next_due":["<=",str(now)]},fields=["name"],order_by="next_due asc,name asc",limit_page_length=20)
    for item in rows:
        try:_queue(item.name,now)
        except Exception:
            frappe.db.rollback()
            frappe.logger("abenext_connect").warning("Scoped read scheduling failed")


def _queue(name,now):
    with probe._lock():
        row=frappe.get_doc(SCHEDULE,name)
        if not (_operator() and _entitled(row.integration,row.customer,row.company_scope) and p.due(row.requested,row.frequency,_epoch(row.next_due),now)):
            return
        if row.last_run:
            old=frappe.get_doc(RUN,row.last_run)
            if old.state in p.ACTIVE:
                if p.stale(old.state,_epoch(old.started_epoch),now):
                    frappe.db.set_value(RUN,old.name,{"state":"Interrupted - review","reason":"Lease expired","ended_epoch":str(now),"lease":""})
                    frappe.db.set_value(SCHEDULE,row.name,{"requested":0,"state":"Interrupted; review"})
                    frappe.db.commit()
                return
        try:_current(row)
        except (ValueError,frappe.PermissionError,frappe.DoesNotExistError,frappe.ValidationError):
            frappe.db.set_value(SCHEDULE,row.name,{"requested":0,"state":"Mapping changed; reconfigure"})
            frappe.db.commit();return
        slot=_epoch(row.next_due)
        run_name=key("scheduled-read-run",row.name,row.generation,slot)
        if frappe.db.exists(RUN,run_name):return
        c._insert(RUN,run_name,{"schedule":row.name,"customer":row.customer,"company_scope":row.company_scope,
            "configuration":row.configuration,"integration":row.integration,"generation":row.generation,
            "slot":str(slot),"state":"Queued","started_epoch":str(now),"reason":"Read job queued"})
        frappe.db.set_value(SCHEDULE,row.name,{"last_run":run_name,"next_due":str(p.next_slot(now,row.frequency)),"state":"Queued"})
        frappe.db.commit()
    try:
        frappe.enqueue("abenext_connect.sync.scheduler.run",queue="long",timeout=720,run_name=run_name)
    except Exception:
        with probe._lock():
            if frappe.db.get_value(RUN,run_name,"state")=="Queued":
                frappe.db.set_value(RUN,run_name,{"state":"Failed","reason":"Queue unavailable","ended_epoch":str(_now())})
                frappe.db.set_value(SCHEDULE,name,{"state":"Queue unavailable","requested":0})
                frappe.db.commit()


def _active(run_name,lease):
    job=frappe.get_doc(RUN,run_name)
    row=frappe.get_doc(SCHEDULE,job.schedule)
    if (job.state!="Running" or job.lease!=lease or row.last_run!=job.name or row.generation!=job.generation
        or job.customer!=row.customer or job.company_scope!=row.company_scope or job.configuration!=row.configuration
        or job.integration!=row.integration or not row.requested or not _operator() or not _entitled(row.integration,row.customer,row.company_scope)
        or p.stale(job.state,_epoch(job.started_epoch),_now())):
        raise ValueError("Job fence expired")
    return job,row,_current(row)


def _finish(run_name,lease,state,reason,result=None):
    with probe._lock():
        job=frappe.get_doc(RUN,run_name)
        row=frappe.get_doc(SCHEDULE,job.schedule)
        if job.state!="Running" or job.lease!=lease or row.generation!=job.generation or row.last_run!=job.name:return
        frappe.db.set_value(RUN,job.name,{"state":state,"reason":reason,"ended_epoch":str(_now()),
            "lease":"","result_json":json.dumps(result) if result else ""})
        values={"state":state}
        if state!="Completed":values["requested"]=0
        frappe.db.set_value(SCHEDULE,row.name,values)
        frappe.db.commit()


def run(run_name):
    if not probe._valid(run_name,64):return
    lease=secrets.token_hex(32)
    with probe._lock():
        job=frappe.get_doc(RUN,run_name)
        row=frappe.get_doc(SCHEDULE,job.schedule)
        if job.state!="Queued" or row.last_run!=job.name or row.generation!=job.generation:return
        if not (_operator() and row.requested and _entitled(row.integration,row.customer,row.company_scope)):
            frappe.db.set_value(RUN,job.name,{"state":"Blocked","reason":"Authorization unavailable","ended_epoch":str(_now())})
            frappe.db.set_value(SCHEDULE,row.name,{"requested":0,"state":"Blocked"})
            frappe.db.commit();return
        frappe.db.set_value(RUN,job.name,{"state":"Running","lease":lease,"started_epoch":str(_now()),"reason":"Reading provider"})
        frappe.db.set_value(SCHEDULE,row.name,"state","Running")
        frappe.db.commit()
    try:
        if job.integration=="QuickBooks Online":result=_online_read(run_name,lease)
        elif job.integration=="ShareFile":result=_sharefile_read(run_name,lease)
        else:raise ValueError("Unsupported job")
        _finish(run_name,lease,"Completed","Read-only job completed",result)
    except Exception:
        frappe.db.rollback()
        _finish(run_name,lease,"Failed","Read failed or scope changed; review before resuming")


def _online_read(run_name,lease):
    state=None;deadline=time.monotonic()+600
    while time.monotonic()<deadline:
        with probe._lock():
            job,row,(owner,company,cfg,conn)=_active(run_name,lease)
            if state is None:
                kinds=[k for k,f in zip(q.KINDS,("sync_customers","sync_vendors","sync_accounts","sync_items")) if cfg.get(f)]
                if not kinds:raise ValueError("No selected masters")
                state={"kinds":kinds,"index":0,"start":1,"rows":[],"done":False}
            kind=state["kinds"][state["index"]];start=state["start"]
            def read_page():
                _active(run_name,lease)
                bearer=online._access(conn)
                return q.page(conn.environment,conn.realm_id,bearer,kind,start)
            rows=usage.execute(customer=owner.name,company_scope=company.name,
                feature="connect.finance",action="sync",
                operation_id=key("online-scheduled-page-v2",job.name,kind,start),
                payload={"run":job.name,"mapping":row.mapping_digest,"kind":kind,"start":start},
                invoke=read_page)
            q.append_page(state,rows)
            job,row,(owner,company,cfg,conn)=_active(run_name,lease)
            if state["done"]:
                data=q.canonical(state["rows"])
                snapshot=key("scheduled-online-snapshot",job.name)
                if not frappe.db.exists(online.SNAPSHOT,snapshot):
                    c._insert(online.SNAPSHOT,snapshot,{"configuration":cfg.name,"customer":owner.name,
                        "company_scope":company.name,"configuration_revision":str(cfg.modified),"environment":conn.environment,
                        "realm_id":conn.realm_id,"content_digest":hashlib.sha256(data).hexdigest(),"row_count":len(state["rows"]),
                        "counts_json":json.dumps({k:sum(r["kind"]==k for r in state["rows"]) for k in state["kinds"]}),
                        "rows_json":data.decode(),"captured_at":now_datetime()})
                    frappe.db.commit()
                return {"snapshot":snapshot,"records":len(state["rows"]),"provider_writes":0}
    raise ValueError("Read deadline exceeded")


def _sharefile_read(run_name,lease):
    from abenext_connect.files import scheduled_import
    return scheduled_import.run_batch(run_name,lease)
