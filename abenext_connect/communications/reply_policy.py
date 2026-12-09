"""Local-only frozen reply candidate. Receipt time is not a provider timestamp."""
import re


def prepare(sender,body,note,consent):
    if consent is not True:
        raise ValueError("Confirm documented recipient consent")
    if not isinstance(sender,str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}",sender):
        raise ValueError("Invalid original recipient")
    if not isinstance(body,str) or not body.strip() or len(body)>1600 or any(ord(c)<32 and c not in "\r\n\t" or ord(c)==127 for c in body):
        raise ValueError("Enter bounded reply text")
    if not isinstance(note,str) or not 3<=len(note.strip())<=240 or any(ord(c)<32 or ord(c)==127 for c in note):
        raise ValueError("Enter documented consent evidence reference")
    return {"recipient":sender,"body":body,"consent_note":note.strip()}


def service_window(provider_epoch,now_epoch):
    # No assumption based on arrival time. A future adapter must verify
    # the actual provider message timestamp before any send.
    return (type(provider_epoch) is int and type(now_epoch) is int
            and 0<=now_epoch-provider_epoch<86400)


def delivery_state(status,provider_status,journal_state,current=True):
    """Display recorded evidence, never infer successful delivery from acceptance."""
    if not current:
        return "Review required"
    if provider_status in ("failed","undelivered","canceled") or status=="Provider failed":
        return "Failed"
    if journal_state=="Succeeded" and provider_status in ("delivered","read","sent"):
        return provider_status.title()
    if provider_status in ("accepted","queued","sending","scheduled","receiving","sent") and journal_state in ("Succeeded","Unknown outcome"):
        return "Delivery pending"
    if journal_state=="Pending" and status=="Prepared - blocked" and not provider_status:
        return "Draft"
    return "Review required"
