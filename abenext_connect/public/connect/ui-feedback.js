(() => {
  "use strict";
  // Explicit async confirmations: never override the native browser API.
  let pending=null, processing=0, noticeTimer=null;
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
      dialog.addEventListener("close",()=>{pending=null;dialog.remove();if(previous?.isConnected&&!previous.disabled)previous.focus();resolve(accepted);},{once:true});
      try{dialog.showModal();cancel.focus();}catch(error){pending=null;dialog.remove();resolve(false);}
    });
  }
  let indicator=null;
  function begin(){
    const trigger=document.activeElement?.closest?.('button');
    const label=(trigger?.textContent.trim()||trigger?.title||"").toLowerCase();
    const verb=/delete|remove|revoke/.test(label)?"Deleting…":/upload/.test(label)?"Uploading…":/download/.test(label)?"Downloading…":/save|create|add|assign/.test(label)?"Saving…":/connect|start|authorize/.test(label)?"Connecting…":/generate|prepare/.test(label)?"Preparing…":/refresh|check|load|search/.test(label)?"Loading…":/approve|submit/.test(label)?"Submitting…":"Processing…";
    if(trigger){trigger.dataset.loadingLabel=verb;trigger.setAttribute("aria-busy","true");trigger.classList.add("connect-ui-working");}
    processing++;
    if(!indicator){indicator=make("div","connect-process-notice");indicator.setAttribute("role","status");indicator.setAttribute("aria-live","polite");const spinner=make("span","connect-ui-spinner");spinner.setAttribute("aria-hidden","true");const copy=make("div");copy.append(make("strong",null,verb),make("small",null,"Please keep this page open."));indicator.append(spinner,copy);document.body.append(indicator);}
    let finished=false;return ()=>{if(finished)return;finished=true;if(trigger){trigger.classList.remove('connect-ui-working');delete trigger.dataset.loadingLabel;trigger.removeAttribute('aria-busy');}processing=Math.max(0,processing-1);if(!processing){indicator?.remove();indicator=null;}};
  }
  function notify(message,type="error"){
    if(!message)return;
    document.querySelector(".connect-ui-toast")?.remove();clearTimeout(noticeTimer);
    const toast=make("div","connect-ui-toast");toast.dataset.type=type;toast.setAttribute("role",type==="error"?"alert":"status");
    const copy=make("div");copy.append(make("strong",null,type==="error"?"Request could not be completed":"Completed"),make("p",null,String(message)));
    const close=make("button","connect-toast-close","×");close.type="button";close.setAttribute("aria-label","Dismiss notification");close.addEventListener("click",()=>toast.remove());toast.append(copy,close);document.body.append(toast);if(type!=="error")noticeTimer=setTimeout(()=>toast.remove(),6500);
  }
  window.ConnectUI={confirm,begin,notify};
})();
