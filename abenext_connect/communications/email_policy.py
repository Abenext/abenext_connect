"""Only bounded plain text from a selected received Frappe Communication."""
def evidence(record,account):
    if (record.get("email_account")!=account or record.get("sent_or_received")!="Received"
            or record.get("communication_medium")!="Email" or record.get("communication_type")!="Communication"):
        raise ValueError("Communication is not received mail in the mapped account")
    values={"message_id":record.get("message_id"),"sender":record.get("sender"),
            "subject":record.get("subject") or "","body":record.get("text_content")}
    for key,maximum in (("message_id",240),("sender",140),("subject",500),("body",16000)):
        value=values[key]
        if not isinstance(value,str) or len(value)>maximum or (key!="subject" and not value.strip()) or any(ord(c)<32 and c not in "\r\n\t" or ord(c)==127 for c in value):
            raise ValueError("Unsupported or missing plain text email evidence")
    return values


def candidate(record,account):
    """Return bounded display metadata only for eligible received plain text."""
    values=evidence(record,account)
    identity=record.get("name")
    if not isinstance(identity,str) or not 1<=len(identity)<=140:
        raise ValueError("Invalid Communication ID")
    return {"name":identity,"sender":values["sender"],"subject":values["subject"],
            "received_at":str(record.get("creation") or "")[:40]}
