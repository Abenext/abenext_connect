"""Conservative local master suggestions, no model call or automatic write.

Use exact normalized name or explicit current provider ID. Similar names
are not proof of identity; ambiguous matches remain unresolved. Never use
an account name from a different company or an inactive master.
"""
import unicodedata

KINDS=("Customer","Vendor","Account","Item")


def normalized(value):
    if not isinstance(value,str) or len(value)>256:
        raise ValueError("Invalid mapping query")
    return " ".join(unicodedata.normalize("NFC",value).casefold().split())


def candidates(records,kind,query,provider):
    if kind not in KINDS or provider not in ("Desktop","Online"):
        raise ValueError("Invalid provider or master kind")
    needle=normalized(query)
    if not needle:
        return {"status":"Missing input","matches":[]}
    id_field="id" if provider=="Online" else "list_id"
    result=[]
    for row in records:
        if row.get("kind")!=kind or row.get("active") is not True:
            continue
        identity=row[id_field]
        if query.strip()==identity or normalized(row["name"])==needle:
            result.append({"id":identity,"name":row["name"],
                "type":row.get("type") if provider=="Online" else row.get("subtype"),
                "account_type":row.get("type") if provider=="Online" and kind=="Account" else row.get("account_type","")})
    result.sort(key=lambda r:(r["name"].casefold(),r["id"]))
    return {"status":"Unique exact candidate" if len(result)==1 else "Ambiguous" if result else "No exact candidate",
            "matches":result[:10],"match_count":len(result)}


def suggest(payload,records,provider):
    kind=payload["kind"]
    fields=payload["fields"];rows=payload["rows"]
    output=[]
    def add(location,master,value,source):
        result=candidates(records,master,value,provider)
        if result["status"]=="Unique exact candidate" and master=="Item" and kind in ("Sales Invoice","Vendor Bill"):
            supported="Service" if provider=="Online" else "ItemService"
            if result["matches"][0]["type"]!=supported:
                result["status"]="Unsupported item type for posting preparation"
        output.append({"location":location,"master_kind":master,"source":source,**result})
    if kind in ("Sales Invoice","Vendor Bill"):
        add("Party","Customer" if kind=="Sales Invoice" else "Vendor",fields["Party"],"Entered party")
        for i,row in enumerate(rows,1):
            value=row["QuickBooks Item/Account"]
            add("Row "+str(i),"Item",value or row["Description"],"Entered item" if value else "Description")
            if "QuickBooks Account" in row:
                add("Row "+str(i),"Account",row["QuickBooks Account"],"Entered account")
    elif kind in ("Bank Statement","Credit Card Statement","Loan Statement","Daily Sales Report","POS Sales Summary","Merchant Settlement Report"):
        for i,row in enumerate(rows,1):
            value=row["QuickBooks Account"]
            # No guess from merchant description, payment method or amount.
            add("Row "+str(i),"Account",value,"Entered account")
    return {"provider":provider,"suggestions":output,"review_required":True,
            "verified_live":False,"posting_enabled":False,"external_ai_used":False}
