"""Pure projection of saved master identities, never a provider write."""
KINDS=("Account","Customer","Vendor","Item")


def project(rows,provider,counts,current,captured_at):
    if provider not in ("Desktop","Online") or not isinstance(rows,list) or len(rows)>2000:
        raise ValueError("Invalid saved capture")
    if not isinstance(counts,dict) or any(k not in KINDS for k in counts):
        raise ValueError("Invalid capture types")
    seen=set()
    out=[]
    totals={k:0 for k in counts}
    for row in rows:
        kind=row.get("kind")
        identity=row.get("id" if provider=="Online" else "list_id")
        name=row.get("name")
        if kind not in counts or not isinstance(identity,str) or not identity or len(identity)>90 or not isinstance(name,str) or not name or len(name)>256 or (kind,identity) in seen:
            raise ValueError("Invalid captured identity")
        seen.add((kind,identity))
        totals[kind]+=1
        active=row.get("active")
        out.append({"kind":kind,"name":name,"remote_id":identity,
            "type":row.get("account_type") or row.get("subtype") or row.get("item_type") or kind,
            "active":"Active" if active is True else "Inactive" if active is False else "Unknown",
            "captured_at":captured_at,"sync_status":"Captured; live not verified" if current else "Historical; refresh required"})
    if totals!=counts:
        raise ValueError("Capture counts differ")
    return out
