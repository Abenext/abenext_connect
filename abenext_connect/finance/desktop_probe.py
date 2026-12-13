"""Administrator-authorized, expiring read-only QBWC diagnostic.

Never grants commercial features, writes QuickBooks records or accepts caller
QBXML. One site-scoped window; revocable and closed by default.
"""
import hashlib
import hmac
import re
import secrets
import time
from uuid import NAMESPACE_URL, uuid5

import frappe
from werkzeug.wrappers import Response

from abenext_connect.api import foundation_access
from . import desktop_probe_protocol as protocol
from . import master_preview as preview
from . import master_import as importer
from . import desktop_licensing as licensing

TTL = 900
DOCTYPE = "Abenext Connect QB Configuration"
PREFIX = "abenext_connect:desktop_probe:"
ACTIVE = PREFIX + "active"
CONFIRMATION = "READ_ONLY_QUICKBOOKS_TEST"


def _admin():
    if not foundation_access(frappe.session.user):
        frappe.throw("Administrator access required.", frappe.PermissionError)


def _cache():
    return frappe.cache()


def _key(kind, token):
    return PREFIX + kind + ":" + token


def _valid(value, size):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{" + str(size) + "}", value) is not None


def _read(user):
    if not _valid(user, 32) or _cache().get_value(ACTIVE) != user:
        return None
    state = _cache().get_value(_key("user", user))
    return state if state and state["expires"] > time.time() else None


def _write(user, state):
    remaining = max(1, int(state["expires"] - time.time()))
    _cache().set_value(_key("user", user), state, expires_in_sec=remaining)


def _lock():
    # Redis raw lock names must be explicitly site scoped.
    scope = hashlib.sha256(str(frappe.local.site).encode()).hexdigest()
    return _cache().lock(PREFIX + scope + ":window", timeout=180, blocking_timeout=3)


def _digest(secret):
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _active():
    user = _cache().get_value(ACTIVE)
    return user if _read(user) else None


def _clear_active():
    # Called only while holding the site window lock.
    user = _cache().get_value(ACTIVE)
    state = _read(user)
    if state:
        if state.get("mode")=="desktop_test_write":
            from . import desktop_write_session
            if state.get("status")!="Complete":desktop_write_session._unknown(state)
        licensing.settle_pending(state,"unknown")
    _cache().delete_value(ACTIVE)
    if _valid(user, 32):
        _cache().delete_value(_key("user", user))
    if state and _valid(state.get("ticket"), 64):
        _cache().delete_value(_key("ticket", state["ticket"]))


@frappe.whitelist(methods=["POST"])
def stop():
    _admin()
    with _lock():
        _clear_active()
    return {"status": "Disabled", "connection_verified": False}


@frappe.whitelist(methods=["GET"])
def window_status():
    _admin()
    with _lock():
        user = _active()
        state = _read(user)
        return {"enabled": bool(state),
                "expires_in": max(0, int(state["expires"] - time.time())) if state else 0,
                "configuration": state["configuration"] if state else ""}


@frappe.whitelist(methods=["POST"])
def prepare(name, company_file=None, confirmation=None, mode='preview', review=None, draft=None, revision=None, snapshot=None, account=None, include_extended=False):
    _admin()
    if confirmation != CONFIRMATION:
        frappe.throw("Confirm the read-only diagnostic scope first.", frappe.ValidationError)
    doc = frappe.get_doc(DOCTYPE, name)
    doc.check_permission("read")
    licensing.require_configuration(doc.name, str(doc.modified))
    if doc.provider != "Desktop":
        frappe.throw("Choose QuickBooks Desktop first.", frappe.ValidationError)
    try:
        expected_path = "" if mode=="bank_check" and not company_file else preview.canonical_file(company_file)
    except ValueError as exc:
        frappe.throw(str(exc), frappe.ValidationError)
    if mode not in ("preview", "snapshot", "transaction_check", "master_check", "bank_check"):
        frappe.throw("Invalid test mode.", frappe.ValidationError)
    bank_check=None
    if mode=="bank_check":
        if type(include_extended) is not bool:
            frappe.throw("Invalid extended capture option.",frappe.ValidationError)
        from . import statement_check_api
        try:bank_check=statement_check_api.desktop_target(draft,revision,snapshot,account,doc,expected_path,authorize=True,allow_unbound=True)
        except ValueError as exc:frappe.throw(str(exc),frappe.ValidationError)
    master_check = None
    if mode == "master_check":
        from . import master_preflight_api
        try:master_check,_=master_preflight_api.selection(review,doc,expected_path)
        except ValueError as exc:frappe.throw(str(exc),frappe.ValidationError)
    transaction_check = None
    if mode == "transaction_check":
        from . import transaction_check_api
        try:
            transaction_check = transaction_check_api.check_review(review, doc, expected_path)
        except ValueError as exc:
            frappe.throw(str(exc), frappe.ValidationError)
    kinds = preview.selected_kinds(doc)
    if not kinds:
        frappe.throw("Select at least one master type.", frappe.ValidationError)
    import_state = importer.new_state(["Item" if k == "ItemService" else k for k in kinds]) if mode == "snapshot" else None
    username, password = secrets.token_hex(16), secrets.token_hex(24)
    # Trust configured site origin, never request Host or client-supplied URL.
    try:
        site_url = protocol.site_origin(frappe.conf.get("host_name"), frappe.local.site)
    except ValueError as exc:
        frappe.throw(str(exc), frappe.ValidationError)
    owner = uuid5(NAMESPACE_URL, "abenext-connect:desktop-diagnostic")
    file_id = uuid5(owner, str(frappe.local.site) + ":" + doc.name)
    qwc = protocol.qwc(site_url, username, owner, file_id,
                       "Abenext Connect diagnostic " + doc.name[:12], registration_write=True)
    state = {"expires": time.time() + TTL, "password_hash": _digest(password),
             "configuration": doc.name, "expected": doc.company_hint,
             "mode": mode, "import_state": import_state, "transaction_check": transaction_check, "master_check":master_check,"bank_check":bank_check,
             "bank_protocol":2 if bank_check else 0,"bank_entities":list(protocol.BANK_ENTITIES if include_extended else protocol.BANK_MOVEMENTS) if bank_check else [],"bank_index":0,"bank_rows":[],"bank_excluded_currency":0,"bank_excluded_zero":0,
             "expected_path": expected_path, "kinds": kinds, "preview": [],
             "configuration_modified": str(doc.modified), "company_verified": False,
             "status": "Waiting for Web Connector", "ticket": "", "ref": "",
             "error": ""}
    with _lock():
        from . import desktop_schedule
        if mode=="bank_check":
            existing=_active()
            previous=_read(existing) if existing else None
            if previous and not previous.get("ticket") and (
                (previous.get("mode")=="bank_check" and (previous.get("bank_saved") or previous.get("status")=="Failed"))
                or (previous.get("scheduled") and previous.get("status")=="Snapshot complete")
            ):
                _clear_active()
            if _active():
                frappe.throw("Another Desktop read or posting window is active. Finish or close it first.",frappe.ValidationError)
            reusable=_bank_reusable(state)
            if reusable:
                username,expires,extra=reusable
                state.update(extra)
                state.update(expires=expires,password_hash="",scheduled=True,bank_reuse=True,bank_saved=False)
                _write(username,state)
                _cache().set_value(ACTIVE,username,expires_in_sec=max(1,int(expires-time.time())))
                return {"username":username,"reused":True,"expires_in":max(1,int(expires-time.time()))}
        if desktop_schedule.available():
            frappe.throw("Disable the scheduled test before starting a manual test.", frappe.ValidationError)
        if _active() and ((_read(_active()) or {}).get("persistent_registration") or (_read(_active()) or {}).get("mode")=="desktop_test_write"):
            frappe.throw("Persistent Desktop session is active.",frappe.ValidationError)
        if mode=="bank_check" and _active():
            frappe.throw("Close the active Desktop session before starting a bank comparison.",frappe.ValidationError)
        _clear_active()
        _write(username, state)
        _cache().set_value(ACTIVE, username, expires_in_sec=TTL)
    return {"username": username, "password": password, "qwc": qwc,
            "reused": False, "expires_in": TTL}


@frappe.whitelist(methods=["GET"])
def status(name, username):
    _admin()
    doc = frappe.get_doc(DOCTYPE, name)
    doc.check_permission("read")
    state = _read(username)
    if not state or state["configuration"] != doc.name or state.get("configuration_modified") != str(doc.modified):
        return {"status": "Expired or unavailable", "connection_verified": False}
    # Return only aggregate progress, not partial master identities or credentials.
    capture = state.get("import_state") if state.get("mode") == "snapshot" else None
    progress = None
    if capture is not None:
        counts = {kind: 0 for kind in capture["kinds"]}
        for row in capture["rows"]:
            counts[row["kind"]] += 1
        progress = {"counts": counts, "total": len(capture["rows"]),
                    "completed_types": capture["index"], "types": len(capture["kinds"]),
                    "current_type": "" if capture["done"] else capture["kinds"][capture["index"]],
                    "pages": capture["pages"]}
    return {"status": state["status"],
            "progress": progress, "company_verified": bool(state.get("company_verified")),
            "expires_in": max(0, int(state["expires"] - time.time())),
            "connection_verified": state["status"] in ("Preview complete", "Snapshot complete", "Transaction check complete", "Master preflight complete", "Bank check complete"),
            "snapshot": importer.summary(state["import_state"]) if state["status"] == "Snapshot complete" else None,
            "master_result": state.get("master_result") if state["status"]=="Master preflight complete" else None,
            "transaction_result": state.get("transaction_result") if state["status"] == "Transaction check complete" else None,
            "bank_progress": {"completed":state.get("bank_index",0),"total":len(state.get("bank_entities",[]))} if state.get("mode")=="bank_check" else None,
            "error": state["error"],
            "preview": state.get("preview", []) if state["status"] == "Preview complete" else []}


def _bank_reusable(state):
    """Reuse a currently authorized reader for this exact saved snapshot.

    Do not activate an expired test or a blocked persistent registration.
    """
    from . import desktop_schedule, desktop_registration, statement_check_api
    cfg=frappe.get_doc(DOCTYPE,state["configuration"])
    options=[]
    if desktop_registration.available():
        name=desktop_registration._name(cfg.name)
        if frappe.db.exists(desktop_registration.DOCTYPE,name):
            row=frappe.get_doc(desktop_registration.DOCTYPE,name)
            if desktop_registration._effective(row):
                options.append((row.connector_user,row.company_file,time.time()+TTL,
                    {"persistent_registration":row.name,"registration_generation":row.generation}))
    row=desktop_schedule._row()
    if desktop_schedule._current(row) and row.configuration==cfg.name:
        options.append((row.connector_user,row.company_file,min(time.time()+TTL,float(row.expires_epoch)),{}))
    target=state["bank_check"]
    for user,path,expires,extra in options:
        try:
            path=preview.canonical_file(path)
            if state["expected_path"] and state["expected_path"]!=path:
                continue
            current=statement_check_api.desktop_target(target["draft"],target["revision"],target["snapshot"],target["account"],cfg,path)
            if current==target and expires>time.time():
                return user,expires,dict(extra,expected_path=path)
        except (ValueError,TypeError):
            continue
    return None


def _bank_reuse_auth(user,password,state):
    """Authenticate the reserved bank read with existing credentials."""
    from . import desktop_schedule, desktop_registration, statement_check_api
    if state.get("status")!="Waiting for Web Connector":
        return ["","nvu"]
    if state.get("persistent_registration"):
        row=desktop_registration._row(user)
        valid=desktop_registration.available() and desktop_registration.session_valid(state,user)
    else:
        row=desktop_schedule._row()
        valid=desktop_schedule.session_valid(state,user)
    if not valid or not row or not hmac.compare_digest(row.credential_hash or "",_digest(password)):
        return ["","nvu"]
    try:
        statement_check_api.validate_desktop_session(state)
    except Exception:
        state.update(status="Failed",error="Saved statement or connector authorization changed.")
        _write(user,state)
        return ["","nvu"]
    ticket=secrets.token_hex(32)
    state.update(status="Authenticated",ticket=ticket)
    _write(user,state)
    _cache().set_value(_key("ticket",ticket),user,expires_in_sec=max(1,int(state["expires"]-time.time())))
    return [ticket,""]


def _authenticate(params):
    user, password = params["strUserName"], params["strPassword"]
    if not _valid(user, 32) or not _valid(password, 48):
        return ["", "nvu"]
    with _lock():
        state = _read(user)
        if state and not licensing.configuration_available(state["configuration"],state["configuration_modified"]):
            return ["","nvu"]
        if state and state.get("mode")=="desktop_test_write":return ["","nvu"]
        if state and state.get("bank_reuse") and not state.get("bank_saved") and state.get("status")!="Failed":
            return _bank_reuse_auth(user,password,state)
        if not state or state.get("scheduled"):
            from . import desktop_schedule, desktop_registration
            result = desktop_registration.authenticate(user, password)
            if result is not None:
                return result
            result = desktop_schedule.authenticate(user, password)
            if result is not None:
                return result
            if not state:
                return ["", "nvu"]
        if not state or state["status"] != "Waiting for Web Connector" or not hmac.compare_digest(state["password_hash"], _digest(password)):
            return ["", "nvu"]
        ticket = secrets.token_hex(32)
        state.update(status="Authenticated", ticket=ticket, password_hash="")
        _write(user, state)
        _cache().set_value(_key("ticket", ticket), user, expires_in_sec=TTL)
        # Empty company path instructs QBWC to use the open company.
        # Only fixed CompanyQuery and bounded master read queries are sent.
        return [ticket, ""]


def _callback(operation, params):
    ticket = params.get("ticket", "")
    if not _valid(ticket, 64):
        return _invalid(operation)
    user = _cache().get_value(_key("ticket", ticket))
    if not _valid(user, 32):
        return _invalid(operation)
    with _lock():
        state = _read(user)
        if not state or state.get("mode")=="desktop_test_write" or not hmac.compare_digest(state["ticket"], ticket):
            return _invalid(operation)
        # The one shared read engine serves manual, scheduled and persistent
        # sessions. No raw QBXML reaches the connector without a durable grant.
        if operation=="sendRequestXML":
            if state.get("licence_query"):
                # A request was already handed to QBWC. Never resend it.
                state.update(status="Failed",error="Previous QuickBooks request requires reconciliation; do not repeat.")
                licensing.settle_pending(state,"unknown")
                _write(user,state)
                return ""
            if not licensing.configuration_available(state["configuration"],state["configuration_modified"]):
                state.update(status="Failed",error="Central Connect licence unavailable.")
                _write(user,state)
                return ""
            xml=_callback_locked(operation,params,user,state,ticket)
            if not xml:return xml
            try:
                licensing.authorize_query(state,ticket,xml)
                _write(user,state)
                return xml
            except Exception:
                frappe.db.rollback()
                state.update(status="Failed",error="Central query authorization unavailable. No new query sent.")
                _write(user,state)
                return ""
        if operation=="receiveResponseXML":
            if not licensing.pending_matches(state):
                state.update(status="Failed",error="Missing or mismatched central query authorization.")
                licensing.settle_pending(state,"unknown")
                _write(user,state)
                return -1
            if not licensing.configuration_available(state["configuration"],state["configuration_modified"]):
                # Settlement remains valid after expiry or revocation, but
                # don't apply unverified business data in read-only mode.
                licensing.settle_pending(state,"unknown")
                state.update(status="Failed",error="Licence changed during QuickBooks read; review required.")
                _write(user,state)
                return -1
            try:
                result=_callback_locked(operation,params,user,state,ticket)
            except Exception:
                frappe.db.rollback()
                licensing.settle_pending(state,"unknown")
                state.update(status="Failed",error="QuickBooks response requires reconciliation.")
                _write(user,state)
                return -1
            licensing.settle_pending(state,"used" if type(result) is int and result>0 else "unknown")
            _write(user,state)
            return result
        if operation in ("closeConnection","connectionError"):
            licensing.settle_pending(state,"unknown")
        return _callback_locked(operation,params,user,state,ticket)


def _callback_locked(operation,params,user,state,ticket):
    """Original bounded QBXML reader; caller holds the window lock."""
    if state.get("scheduled"):
        from . import desktop_schedule, desktop_registration
        desktop_schedule = desktop_registration if state.get("persistent_registration") else desktop_schedule
        if operation not in ("getLastError","closeConnection","connectionError") and not desktop_schedule.session_valid(state, user):
            state.update(status="Failed",error="Desktop registration or licence changed.")
            _write(user,state)
            return _invalid(operation)
    if operation == "getLastError":
        return state["error"] or "No diagnostic error."
    if operation == "closeConnection":
        if state["status"] not in ("Preview complete", "Snapshot complete", "Transaction check complete", "Master preflight complete", "Bank check complete", "Failed"):
            state.update(status="Failed", error="Session closed before company verification.")
        if state.get("scheduled"):
            desktop_schedule.finish(user, state)
        state["ticket"] = ""
        _write(user, state)
        _cache().delete_value(_key("ticket", ticket))
        return "Diagnostic closed"
    if operation == "connectionError":
        if state["status"] in ("Preview complete", "Snapshot complete", "Transaction check complete", "Master preflight complete", "Bank check complete"):
            return "done"
        state.update(status="Failed", error="QuickBooks could not open the connection.")
        _write(user, state)
        return "done"
    if operation == "sendRequestXML":
        # Verify the reported Windows path before every query.
        try:
            actual_path=preview.canonical_file(params["strCompanyFileName"])
            if state.get("mode")=="bank_check" and not state["expected_path"]:
                # Bind only if the reported path reproduces the saved snapshot scope.
                from . import statement_check_api
                candidate=dict(state,expected_path=actual_path)
                statement_check_api.validate_desktop_session(candidate)
                state["expected_path"]=actual_path
            correct_path = actual_path == state["expected_path"]
            current_modified = frappe.db.get_value(DOCTYPE, state["configuration"], "modified")
            correct_path = correct_path and str(current_modified) == state["configuration_modified"]
        except Exception:
            correct_path = False
        if not correct_path:
            state.update(status="Failed", error="Company file or configuration changed.")
            _write(user, state)
            return ""
    if operation == "sendRequestXML" and state["status"] == "Authenticated":
        ref = secrets.token_hex(16)
        try:
            xml = protocol.company_query(ref, params["qbXMLMajorVers"], params["qbXMLMinorVers"])
        except ValueError:
            state.update(status="Failed", error="Unsupported QuickBooks XML version.")
            _write(user, state)
            return ""
        state.update(status="Checking company", ref=ref)
        _write(user, state)
        return xml
    if operation == "receiveResponseXML" and state["status"] == "Checking company":
        try:
            matched = params["hresult"].strip().lower() in ("", "0", "0x00000000") and protocol.company_matches(
                params["response"], state["ref"], state["expected"])
        except (ValueError, UnicodeError):
            matched = False
        state.update(status=({"snapshot":"Ready for snapshot","transaction_check":"Ready for transaction check","master_check":"Ready for master check","bank_check":"Ready for bank check"}.get(state.get("mode"),"Ready for preview")) if matched else "Failed",
                     company_verified=matched,
                     error="" if matched else "Company name mismatch or unsuccessful CompanyQuery.")
        _write(user, state)
        return 10 if matched else -1
    if operation=="sendRequestXML" and state["status"] in ("Ready for master check","Ready for income check"):
        from . import master_preflight_api as checks
        try:xml=checks.send(state,params["qbXMLMajorVers"])
        except Exception:
            frappe.db.rollback()
            state.update(status="Failed",error="Master preflight unavailable or approval changed.")
            _write(user,state);return ""
        _write(user,state);return xml
    if operation=="receiveResponseXML" and state["status"] in ("Reading master check","Reading income check"):
        from . import master_preflight_api as checks
        try:progress=checks.receive(state,params)
        except Exception:
            frappe.db.rollback()
            state.pop("primary_xml",None);state.pop("primary_ref",None)
            state.update(status="Failed",error="Master preflight failed; no provider write sent.")
            _write(user,state);return -1
        _write(user,state);return progress
    if operation=="sendRequestXML" and state["status"]=="Ready for bank check":
        from . import statement_check_api as checks
        try:
            if not state["company_verified"] or not re.fullmatch(r"[0-9]{1,2}",params["qbXMLMajorVers"]) or int(params["qbXMLMajorVers"])<13:
                raise ValueError("Verified company and QBXML 13 required")
            target=checks.validate_desktop_session(state)
            entity=state["bank_entities"][state["bank_index"]]
            ref=secrets.token_hex(16)
            xml=protocol.bank_query(entity,ref,target["start"],target["end"])
        except Exception:
            state.update(status="Failed",error="Bank capture unavailable or draft changed.")
            _write(user,state);return ""
        state.update(status="Reading bank check",ref=ref)
        _write(user,state);return xml
    if operation=="receiveResponseXML" and state["status"]=="Reading bank check":
        from . import statement_check_api as checks
        try:
            if params["hresult"].strip().lower() not in ("","0","0x00000000"):
                raise ValueError("Provider error")
            target=checks.validate_desktop_session(state)
            entity=state["bank_entities"][state["bank_index"]]
            result=protocol.bank_response(params["response"],entity,state["ref"],target["account"],target["currency"],target["start"],target["end"])
            state["bank_rows"].extend(result["rows"])
            state["bank_excluded_currency"]+=result["excluded_currency"]
            state["bank_excluded_zero"]+=result["excluded_zero"]
            state["bank_index"]+=1
            state["status"]="Bank check complete" if state["bank_index"]==len(state["bank_entities"]) else "Ready for bank check"
        except Exception:
            state.update(status="Failed",error="Bank capture failed or response limit reached. No provider write sent.",bank_rows=[])
            _write(user,state);return -1
        _write(user,state);return 100 if state["status"]=="Bank check complete" else 10+80*state["bank_index"]//len(state["bank_entities"])
    if operation == "sendRequestXML" and state["status"] == "Ready for transaction check":
        from . import transaction_check_api as checks
        from . import transaction_lookup as lookup
        try:
            if not state["company_verified"] or not re.fullmatch(r"[0-9]{1,2}",params["qbXMLMajorVers"]) or int(params["qbXMLMajorVers"]) < 13:
                raise ValueError("Verified company and QBXML 13 required")
            selection=checks.validate_session(state)["target"]
            ref=secrets.token_hex(16)
            xml=lookup.query(selection,ref)
        except ValueError:
            state.update(status="Failed",error="Transaction check could not be prepared.")
            _write(user,state)
            return ""
        state.update(status="Reading transaction check",ref=ref)
        _write(user,state)
        return xml
    if operation == "receiveResponseXML" and state["status"] == "Reading transaction check":
        from . import transaction_check_api as checks
        from . import transaction_lookup as lookup
        try:
            if params["hresult"].strip().lower() not in ("","0","0x00000000"):
                raise ValueError("Provider error")
            selection=checks.validate_session(state)["target"]
            result=lookup.parse(selection,params["response"],state["ref"])
            checks.persist(state,result)
        except Exception:
            frappe.db.rollback()
            state.update(status="Failed",error="Transaction lookup failed; no write was sent.")
            _write(user,state)
            return -1
        state.update(status="Transaction check complete",transaction_result=result)
        _write(user,state)
        return 100
    if operation == "sendRequestXML" and state["status"] == "Ready for snapshot":
        try:
            if not state["company_verified"] or not re.fullmatch(r"[0-9]{1,2}", params["qbXMLMajorVers"]) or int(params["qbXMLMajorVers"]) < 13:
                raise ValueError("QBXML 13 required")
            ref = secrets.token_hex(16)
            xml = importer.request(state["import_state"], ref)
        except ValueError:
            state.update(status="Failed", error="Snapshot query could not be prepared.")
            _write(user, state)
            return ""
        state.update(status="Reading snapshot", ref=ref)
        _write(user, state)
        return xml
    if operation == "receiveResponseXML" and state["status"] == "Reading snapshot":
        try:
            if params["hresult"].strip().lower() not in ("", "0", "0x00000000"):
                raise ValueError("Provider error")
            result = importer.consume(state["import_state"], params["response"], state["ref"])
        except (ValueError, UnicodeError) as exc:
            state.update(status="Failed", error=importer.failure_detail(state["import_state"],params["hresult"],params["response"],state["ref"],exc))
            _write(user, state)
            return -1
        state["status"] = "Snapshot complete" if result["done"] else "Ready for snapshot"
        if result["done"] and state.get("scheduled"):
            try:
                desktop_schedule.complete(user, state)
            except Exception:
                frappe.db.rollback()
                state.update(status="Failed", error="Snapshot could not be saved; no provider writes sent.")
                _write(user, state)
                return -1
        _write(user, state)
        return 100 if result["done"] else min(95, 10 + 80 * result["index"] // len(result["kinds"]))
    if operation == "sendRequestXML" and state["status"] == "Ready for preview":
        if not state["company_verified"] or not re.fullmatch(r"[0-9]{1,2}", params["qbXMLMajorVers"]) or int(params["qbXMLMajorVers"]) < 13:
            state.update(status="Failed", error="Preview requires verified company and QBXML 13 or later.")
            _write(user, state)
            return ""
        ref = secrets.token_hex(16)
        kind = state["kinds"][len(state["preview"])]
        xml = preview.start(kind, ref)
        state.update(status="Reading master preview", ref=ref, current_kind=kind)
        _write(user, state)
        return xml
    if operation == "receiveResponseXML" and state["status"] == "Reading master preview":
        try:
            if params["hresult"].strip().lower() not in ("", "0", "0x00000000"):
                raise ValueError("Provider error")
            row = preview.summarize(params["response"], state["current_kind"], state["ref"])
            state["preview"].append(row)
        except (ValueError, UnicodeError):
            state.update(status="Failed", error=preview.failure_detail(state["current_kind"],params["hresult"],params["response"],state["ref"]))
            _write(user, state)
            return -1
        done = len(state["preview"]) == len(state["kinds"])
        state["status"] = "Preview complete" if done else "Ready for preview"
        _write(user, state)
        return 100 if done else 10 + 80 * len(state["preview"]) // len(state["kinds"])
    return _invalid(operation)


def _invalid(operation):
    return {"receiveResponseXML": -1, "connectionError": "done",
            "getLastError": "Expired or invalid diagnostic session.",
            "closeConnection": "Diagnostic closed"}.get(operation, "")


@frappe.whitelist(allow_guest=True, methods=["GET", "HEAD", "POST"])
def soap():
    # QBWC CheckCertURL uses a non-SOAP HTTP request during application
    # registration. A static HTTPS response allows certificate validation
    # even when no diagnostic session is open. Never read cache, credentials
    # or business records for this probe; all SOAP work remains POST-only.
    if frappe.request.method in ("GET", "HEAD"):
        return Response("QuickBooks Web Connector endpoint" if frappe.request.method == "GET" else "",
                        status=200, mimetype="text/plain",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
    try:
        if not _active():
            from . import desktop_schedule, desktop_registration
            if not desktop_schedule.available() and not desktop_registration.available():
                return Response("Diagnostic unavailable", status=403, mimetype="text/plain", headers={"Cache-Control": "no-store"})
        if not frappe.request.content_length or frappe.request.content_length > protocol.MAX_XML:
            raise ValueError("Invalid request size")
        ns, operation, params = protocol.parse_soap(frappe.request.get_data(cache=True))
        if operation in ("serverVersion", "clientVersion"):
            value = "1.0" if operation == "serverVersion" else ""
        elif operation == "authenticate":
            value = _authenticate(params)
        else:
            value = _callback(operation, params)
            if operation == "sendRequestXML":
                value = protocol.require_query_only(value)
        return Response(protocol.soap_response(ns, operation, value),
                        content_type=("application/soap+xml" if ns == protocol.SOAP12 else "text/xml") + "; charset=utf-8",
                        headers={"Cache-Control": "no-store"})
    except (ValueError, UnicodeError):
        return Response("Invalid diagnostic request", status=400, mimetype="text/plain")
    except Exception:
        # Do not log raw SOAP bodies, credentials or company contents.
        return Response("Diagnostic unavailable", status=503, mimetype="text/plain")
