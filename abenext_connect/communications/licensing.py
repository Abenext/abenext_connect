"""Scoped communications grants; no local counters or automatic provider replay."""
import secrets
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard, usage
from abenext_connect.intelligence.approval_policy import fingerprint


def require(owner,company,*features):
    for feature in features:guard.require_scope(feature,owner.name,company.name)


def receive(owner,company,ch,cfg,purpose,payload,invoke,operation_id=None,*,duplicate=False):
    require(owner,company,"connect.whatsapp","connect.chat")
    args=dict(customer=owner.name,company_scope=company.name,
        feature="connect.whatsapp",action="receive",
        operation_id=operation_id or secrets.token_hex(32),
        payload={"purpose":purpose,"channel":ch.name,"revision":int(ch.revision),
                 "configuration":cfg.name,"configuration_revision":str(cfg.modified),
                 "evidence":payload})
    if duplicate and usage.completed_used(**args):
        return None
    return usage.execute(**args,invoke=invoke)


def signed_batch(owner,company,ch,cfg,generation,events,invoke):
    # Called only after signature, account, channel and generation validation.
    # Sorting the event digests makes exact replay independent of batch order.
    evidence=sorted({fingerprint(event) for event in events})
    operation=c.rules.key("whatsapp-receive-v2",ch.name,str(cfg.modified),int(ch.revision),generation,*evidence)
    return receive(owner,company,ch,cfg,"signed-inbound",
        {"generation":generation,"events":evidence},invoke,operation_id=operation,duplicate=True)
