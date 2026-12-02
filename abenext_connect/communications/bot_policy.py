"""Provider-neutral local WhatsApp menu and keyword rehearsal.

No AI calls, delivery, customer lookup, private data or automatic actions.
"""
import unicodedata

STOP=frozenset(("stop","unsubscribe","opt out","cancel subscription","band karo","بند کریں"))
HUMAN=frozenset(("agent","human","support","representative","0"))
MENU=frozenset(("hi","hello","menu","start","salam","assalam o alaikum","aoa"))
ACTIONS=("Reply","Human handover","Portal guidance")
DEFAULT={"name":"Customer Support","language":"English","welcome":"Welcome. How can we help?",
    "fallback":"Please choose an option from the menu.","handover":"A team member can help you.",
    "rules":[{"keyword":"documents","label":"Documents","action":"Portal guidance","reply":"Sign in to the customer portal to access approved documents."},
             {"keyword":"accounts","label":"Accounts support","action":"Human handover","reply":"Our accounts team can help you."}]}


def text(value,limit):
    if not isinstance(value,str):raise ValueError("Enter text")
    value=unicodedata.normalize("NFC",value.strip())
    if not value or len(value)>limit or any(unicodedata.category(ch).startswith("C") and ch not in "\n\t" for ch in value):
        raise ValueError("Invalid or oversized bot text")
    return value


def token(value):
    return " ".join(text(value,80).casefold().split())


def normalize(values):
    if not isinstance(values,dict) or set(values)!={"name","language","welcome","fallback","handover","rules"}:
        raise ValueError("Invalid bot settings")
    if values["language"] not in ("English","Urdu","Roman Urdu"):raise ValueError("Select bot language")
    rules=values["rules"]
    if not isinstance(rules,list) or not 1<=len(rules)<=6:raise ValueError("Configure 1–6 menu rules")
    result=[];seen=set()
    for rule in rules:
        if not isinstance(rule,dict) or set(rule)!={"keyword","label","action","reply"}:raise ValueError("Invalid rule")
        key=token(rule["keyword"])
        if key in STOP|HUMAN|MENU or key.isdecimal() or key in seen:raise ValueError("Keyword is reserved or duplicate")
        if rule["action"] not in ACTIONS:raise ValueError("Invalid bot action")
        seen.add(key)
        result.append({"keyword":key,"label":text(rule["label"],60),"action":rule["action"],"reply":text(rule["reply"],500)})
    return {"name":text(values["name"],100),"language":values["language"],"welcome":text(values["welcome"],500),
            "fallback":text(values["fallback"],500),"handover":text(values["handover"],500),"rules":result}


def preview(settings,message,opted_out=False,handed_over=False):
    config=normalize(settings)
    if type(opted_out) is not bool or type(handed_over) is not bool:raise ValueError("Invalid session state")
    key=" ".join(text(message,1000).casefold().split())
    def result(action,body="",opt_out=False,handoff=False):
        return {"action":action,"reply":body,"opted_out":opt_out,"handed_over":handoff,"dispatch_enabled":False,"mode":"Local preview"}
    if opted_out or key in STOP:return result("Opt out",opt_out=True)
    if handed_over:return result("Human handover",handoff=True)
    if key in HUMAN:return result("Human handover",config["handover"],handoff=True)
    menu="\n".join(f"{i}. {row['label']}" for i,row in enumerate(config["rules"],1))+"\n0. Human support"
    if key in MENU:return result("Menu",config["welcome"]+"\n"+menu)
    for i,row in enumerate(config["rules"],1):
        if key in (str(i),row["keyword"]):
            return result(row["action"],row["reply"],handoff=row["action"]=="Human handover")
    return result("Fallback",config["fallback"]+"\n"+menu)
