"""Administrator-only name mirror with persistent comparison history.

Explicitly linked provider identities; no automatic provider writes, no
automatic deletion, no baseline advances without an observed/adopted name.
"""
import json
import secrets
import frappe
from frappe.utils import now_datetime
from . import desktop_probe as probe, master_request_api as requests, master_sync_policy as policy
from .master_changes import _required
from abenext_connect import customer_api as c
from abenext_connect.intelligence import draft_api as drafts
from abenext_connect.sync.reconcile import Direction

MAP="Abenext Connect Master Mapping"
EVENT="Abenext Connect Master Sync Event"
KINDS=("Customer","Vendor","Account","Item")


def _capture(configuration,snapshot):
    cfg,company,owner,snap,rows,counts=requests._snapshot(configuration,snapshot)
    # Only latest capture within the exact mapping/revision can be compared.
    filters={"configuration":cfg.name}
    if cfg.provider=="Online":
        filters.update(configuration_revision=str(cfg.modified),realm_id=snap.realm_id,environment=snap.environment)
    else:
        filters.update(configuration_modified=str(cfg.modified),scope_key=snap.scope_key)
    latest=frappe.get_all(snap.doctype,filters=filters,fields=["name"],order_by="creation desc, name desc",limit_page_length=1)
    if not latest or latest[0].name!=snap.name:raise ValueError("Select the latest capture in this mapping")
    return cfg,company,owner,snap,rows,counts,requests._scope_key(cfg,snap)


def _scope(row):
    return {k:row.get(k) for k in ("customer","company_scope","configuration","configuration_revision","provider","mapping_key","kind","remote_id")}


def _event(row,snapshot,action,evidence):
    name=c.rules.key("master-sync-event",row.name,secrets.token_hex(16))
    c._insert(EVENT,name,{**_scope(row),"master_mapping":row.name,"snapshot":snapshot,"action":action,
        "evidence_json":json.dumps(evidence,ensure_ascii=False),"actor":frappe.session.user,"recorded_at":now_datetime()})


def _view(row):
    return {"name":row.name,"configuration":row.configuration,"provider":row.provider,"kind":row.kind,
        "remote_id":row.remote_id,"local_name":row.local_name,"baseline_name":row.baseline_name,
        "baseline_version":row.baseline_version,"revision":int(row.local_revision),"direction":row.direction,
        "last_action":row.last_action,"last_snapshot":row.last_snapshot,"dispatch_enabled":False}


def _checked(mapping,expected_revision,snapshot):
    row=c._get(MAP,mapping)
    if type(expected_revision) is not int or int(row.local_revision)!=expected_revision:
        raise ValueError("Local mapping changed; reload")
    cfg,company,owner,snap,rows,counts,key=_capture(row.configuration,snapshot)
    if (row.customer!=owner.name or row.company_scope!=company.name or row.provider!=cfg.provider
        or row.configuration_revision!=str(cfg.modified) or row.mapping_key!=key or row.kind not in counts):
        raise ValueError("Mapping changed or selected type was not captured")
    observed=policy.remote(rows,row.provider,row.kind,row.remote_id)
    result=policy.compare(row.name,row.local_name,int(row.local_revision),row.baseline_name,
        row.baseline_version,row.remote_id,observed,row.direction)
    return row,snap,result


@frappe.whitelist(methods=["GET"])
def records(configuration):
    probe._admin()
    return [_view(frappe.get_doc(MAP,r.name)) for r in frappe.get_all(MAP,filters={"configuration":configuration},
        fields=["name"],order_by="creation desc",limit_page_length=100)]


@frappe.whitelist(methods=["POST"])
def link_record(configuration,snapshot,kind,remote_id,direction,confirmation):
    probe._admin()
    if confirmation!="LINK_EXACT_MASTER_NAME" or kind not in KINDS:
        frappe.throw("Confirm exact identity link.",frappe.ValidationError)
    direction=drafts._validate(Direction,direction).value
    with probe._lock():
        cfg,company,owner,snap,rows,counts,key=drafts._validate(_capture,configuration,snapshot)
        if kind not in counts:frappe.throw("Master type not captured.",frappe.ValidationError)
        observed=drafts._validate(policy.remote,rows,cfg.provider,kind,remote_id)
        if not observed or not observed["active"]:frappe.throw("Choose exact active provider identity.",frappe.ValidationError)
        # Stable identity across configuration revisions; no duplicate mirror
        # just because a new capture has changed selected master kinds.
        name=c.rules.key("master-mirror",company.name,cfg.provider,kind,remote_id)
        if frappe.db.exists(MAP,name):frappe.throw("Identity already linked; no automatic relink.",frappe.ValidationError)
        row=c._insert(MAP,name,{"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"provider":cfg.provider,"mapping_key":key,"kind":kind,
            "remote_id":remote_id,"local_name":observed["name"],"baseline_name":observed["name"],
            "baseline_version":observed["version"],"baseline_snapshot":snap.name,"local_revision":0,
            "direction":direction,"last_action":"Linked","last_snapshot":snap.name})
        _event(row,snap.name,"Linked",observed);frappe.db.commit()
        return _view(row)


@frappe.whitelist(methods=["POST"])
def edit_local(mapping,expected_revision,snapshot,local_name):
    probe._admin()
    name=drafts._validate(_required,local_name,256)
    with probe._lock():
        row,snap,result=drafts._validate(_checked,mapping,expected_revision,snapshot)
        if row.direction=="Import only":frappe.throw("Local edits disabled by direction.",frappe.PermissionError)
        if not result["remote"] or not result["remote"]["active"]:frappe.throw("Missing or inactive master requires review.",frappe.ValidationError)
        _event(row,snap.name,"Local name edited",{"before":row.local_name,"after":name})
        frappe.db.set_value(MAP,row.name,{"local_name":name,"local_revision":int(row.local_revision)+1,"last_action":"Local edit"})
        frappe.db.commit()
        return _view(frappe.get_doc(MAP,row.name))


@frappe.whitelist(methods=["POST"])
def compare(mapping,expected_revision,snapshot):
    probe._admin()
    with probe._lock():
        row,snap,result=drafts._validate(_checked,mapping,expected_revision,snapshot)
        _event(row,snap.name,result["action"],result)
        frappe.db.set_value(MAP,row.name,{"last_action":result["action"],"last_snapshot":snap.name})
        frappe.db.commit()
        return result


@frappe.whitelist(methods=["POST"])
def adopt_remote(mapping,expected_revision,snapshot,confirmation):
    probe._admin()
    if confirmation not in ("ADOPT_REMOTE_NAME","RESOLVE_CONFLICT_USE_REMOTE"):
        frappe.throw("Confirm local adoption only.",frappe.ValidationError)
    with probe._lock():
        row,snap,result=drafts._validate(_checked,mapping,expected_revision,snapshot)
        if row.direction=="Export only":frappe.throw("Import direction disabled.",frappe.PermissionError)
        name,version=drafts._validate(policy.accept_remote,result,confirmation=="RESOLVE_CONFLICT_USE_REMOTE")
        _event(row,snap.name,"Remote name adopted locally",result)
        frappe.db.set_value(MAP,row.name,{"local_name":name,"baseline_name":name,"baseline_version":version,
            "baseline_snapshot":snap.name,"local_revision":int(row.local_revision)+1,"last_action":"Remote adopted","last_snapshot":snap.name})
        frappe.db.commit()
        return _view(frappe.get_doc(MAP,row.name))


@frappe.whitelist(methods=["GET"])
def history(mapping):
    probe._admin()
    row=c._get(MAP,mapping)
    records=frappe.get_all(EVENT,filters={"master_mapping":row.name,"customer":row.customer,"company_scope":row.company_scope},
        fields=["action","snapshot","actor","recorded_at","evidence_json"],order_by="creation desc",limit_page_length=50)
    return [{"action":r.action,"snapshot":r.snapshot,"actor":r.actor,"recorded_at":str(r.recorded_at),
             "evidence":json.loads(r.evidence_json)} for r in records]
