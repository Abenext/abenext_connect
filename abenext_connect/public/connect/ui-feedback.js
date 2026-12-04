(() => {
  "use strict";
  // Explicit async confirmations: never override the native browser API.
  let pending=null;
  const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
  function confirm(message, options={}){
    if(pending)return Promise.resolve(false);
    const text=String(message), danger=options.danger??/^(permanently delete|delete |remove |revoke |withdraw |disconnect )/i.test(text);
    const dialog=make("dialog","connect-confirm-dialog");
    if(typeof dialog.showModal!=="function")return Promise.resolve(window.confirm(text));
    const title=make("h2","connect-confirm-title",options.title||(danger?"Confirm removal":/discard/i.test(text)?"Discard changes?":/scheduled.*snapshot/i.test(text)?"Authorize scheduled read":"Confirm action"));
    title.id="connect-confirm-title";
    const body=make("p","connect-confirm-body",text);body.id="connect-confirm-body";
    dialog.setAttribute("aria-labelledby",title.id);dialog.setAttribute("aria-describedby",body.id);
    const brand=make("div","connect-confirm-brand","Abenext Connect"),icon=make("span","connect-confirm-icon",danger?"!":"?");icon.setAttribute("aria-hidden","true");
    const actions=make("div","connect-confirm-actions"),cancel=make("button","connect-ui-secondary","Cancel"),accept=make("button",danger?"connect-ui-danger":"connect-ui-primary",options.label||(danger&&/delete|remove/i.test(text)?"Delete":/discard/i.test(text)?"Discard":/authorize/i.test(text)?"Authorize":"Confirm"));
    cancel.type=accept.type="button";cancel.autofocus=true;actions.append(cancel,accept);
    dialog.append(brand,icon,title,body,actions);document.body.append(dialog);
    const previous=document.activeElement;
    return new Promise(resolve=>{
      let accepted=false;
      pending=dialog;
      dialog.dataset.tone=danger?"danger":"normal";
      cancel.addEventListener("click",()=>dialog.close());
      accept.addEventListener("click",()=>{accepted=true;dialog.close();});
      dialog.addEventListener("cancel",event=>{event.preventDefault();dialog.close();});
      dialog.addEventListener("close",()=>{pending=null;dialog.remove();if(previous?.isConnected&&!previous.disabled)previous.focus();if(!accepted&&active&&!active.sent)active.cancelled=true;resolve(accepted);},{once:true});
      try{dialog.showModal();cancel.focus();}catch(error){pending=null;dialog.remove();resolve(false);}
    });
  }
  let active=null;
  function begin(){
    const trigger=document.activeElement?.closest?.("button");
    const label=(trigger?.textContent.trim()||trigger?.title||"").toLowerCase();
    const verb=/delete|remove|revoke/.test(label)?"Deleting…":/upload/.test(label)?"Uploading…":/download/.test(label)?"Downloading…":/save|create|add|assign/.test(label)?"Saving…":/connect|start|authorize/.test(label)?"Connecting…":/generate|prepare/.test(label)?"Preparing…":/refresh|check|load|search/.test(label)?"Loading…":/approve|submit/.test(label)?"Submitting…":"Processing…";
    const job={trigger,sent:0,cancelled:false,finished:false};
    active=job;
    if(trigger){trigger.dataset.loadingLabel=verb;trigger.setAttribute("aria-busy","true");trigger.classList.add("connect-ui-working");}
    return ()=>{if(job.finished)return;job.finished=true;if(trigger){trigger.classList.remove("connect-ui-working");delete trigger.dataset.loadingLabel;trigger.removeAttribute("aria-busy");}if(active===job)active=null;};
  }
  async function request(...args){
    if(active)active.sent++;
    return fetch(...args);
  }
  function notify(message,type="error"){
    if(!message)return;
    // Results stay inside the current form, never in a floating overlay.
    document.querySelector(".connect-inline-feedback")?.remove();
    const trigger=active?.trigger;
    const root=document.querySelector("main.layout > section,main.client-shell > section:not([hidden])");
    const anchor=trigger?.isConnected?trigger.closest(".connect-section-body,article,.doc-toolbar,section"):null;
    const host=anchor&&!anchor.closest("[hidden]")?anchor:root;
    if(!host)return;
    const notice=make("div","connect-inline-feedback");
    notice.dataset.type=type;
    notice.setAttribute("role",type==="error"?"alert":"status");
    const copy=make("span",null,String(message)),close=make("button","connect-inline-dismiss","×");
    close.type="button";close.setAttribute("aria-label","Dismiss message");close.addEventListener("click",()=>notice.remove());
    notice.append(copy,close);
    host.append(notice);
  }
  window.ConnectUI={confirm,begin,notify,request};
})();
