"""Bounded FAQ retrieval and proposed central AI task preview only.

No external model, credentials, customer lookup or transport. All input
to preview must be fictional or approved public business information.
"""
import re
import unicodedata
from . import bot_policy as bot

def normalize(entries):
    if not isinstance(entries,list) or len(entries)>20:raise ValueError("Maximum 20 FAQ entries")
    result=[];seen=set()
    for row in entries:
        if not isinstance(row,dict) or set(row)!={"question","answer"}:raise ValueError("Question and answer required")
        question=bot.text(row["question"],160);answer=bot.text(row["answer"],500)
        key=" ".join(question.casefold().split())
        if key in seen:raise ValueError("Duplicate question")
        seen.add(key);result.append({"question":question,"answer":answer})
    return result

def words(value):
    return set(re.findall(r"[^\W_]+",unicodedata.normalize("NFC",value).casefold(),re.UNICODE))

def preview(settings,entries,message,opted_out=False,handed_over=False):
    result=bot.preview(settings,message,opted_out,handed_over)
    if result["action"]!="Fallback":return {**result,"ai_invoked":False}
    knowledge=normalize(entries);query=words(message)
    scores=[]
    for index,row in enumerate(knowledge):
        keys=words(row["question"])
        score=len(query&keys)/max(1,len(query|keys))
        if score>=0.6:scores.append((score,index,row))
    scores.sort(key=lambda item:(-item[0],item[1]))
    if scores and (len(scores)==1 or scores[0][0]>scores[1][0]):
        return {"action":"FAQ draft","reply":scores[0][2]["answer"],"ai_invoked":False,
            "dispatch_enabled":False,"requires_human_review":True,"mode":"Local knowledge match"}
    return {"action":"Central AI handoff required","reply":settings["handover"],"ai_invoked":False,
        "dispatch_enabled":False,"requires_human_review":True,"mode":"Central contract unavailable"}

def validate_proposed_output(value,allowed_ids):
    """Proposed future output contract; not an approved Server wire schema."""
    if not isinstance(value,dict) or set(value)!={"action","reply","faq_ids"} or value["action"] not in ("draft","handover"):raise ValueError("Unsupported AI output")
    ids=value["faq_ids"]
    if not isinstance(ids,list) or len(ids)>3 or any(type(x) is not int or x not in allowed_ids for x in ids) or len(set(ids))!=len(ids):raise ValueError("Unrecognized evidence")
    if value["action"]=="draft" and not ids:raise ValueError("Grounded evidence required")
    return {"action":value["action"],"reply":bot.text(value["reply"],500),"faq_ids":ids,"requires_human_review":True}
