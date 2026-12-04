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
      dialog.addEventListener("close",()=>{pending=null;dialog.remove();if(previous?.isConnected&&!previous.disabled)previous.focus();if(!accepted&&active&&!active.sent)active.cancelled=true;resolve(accepted);},{once:true});
      try{dialog.showModal();cancel.focus();}catch(error){pending=null;dialog.remove();resolve(false);}
    });
  }
  let indicator=null, active=null, hideTimer=null;
  function paint(job){
    if(active!==job)return;
    const {box,steps,title,detail}=job;
    title.textContent=job.failed?"Request needs attention":job.cancelled?"Action cancelled":job.finished?(job.confirmed?"Completed":job.sent?"Request finished":"Action finished"):job.verb;
    detail.textContent=job.failed?"Review the error message.":job.cancelled?"No confirmed operation was started.":job.finished?(job.confirmed?"The application confirmed the result.":job.sent?"Check the operation result on this page.":"No server request was recorded."):job.inflight?"Waiting for server response…":job.received?"Processing returned data…":"Preparing action…";
    const states=[job.cancelled?"pending":"done",job.failed?"error":job.inflight?"running":job.received?"done":job.sent?"running":job.finished?"pending":"current",job.failed?"error":job.finished?(job.confirmed?"done":job.received?"current":"pending"):job.received&&!job.inflight?"running":"pending"];
    steps.forEach((step,i)=>{step.dataset.state=states[i];step.firstChild.textContent=states[i]==="done"?"✓":states[i]==="error"?"!":states[i]==="running"?"":String(i+1);});
    box.dataset.state=job.failed?"error":job.finished?"finished":"running";
    box.querySelector(".connect-process-dismiss").hidden=!job.finished;
  }
  function begin(){
    const trigger=document.activeElement?.closest?.("button");
    const label=(trigger?.textContent.trim()||trigger?.title||"").toLowerCase();
    const verb=/delete|remove|revoke/.test(label)?"Deleting…":/upload/.test(label)?"Uploading…":/download/.test(label)?"Downloading…":/save|create|add|assign/.test(label)?"Saving…":/connect|start|authorize/.test(label)?"Connecting…":/generate|prepare/.test(label)?"Preparing…":/refresh|check|load|search/.test(label)?"Loading…":/approve|submit/.test(label)?"Submitting…":"Processing…";
    if(trigger){trigger.dataset.loadingLabel=verb;trigger.setAttribute("aria-busy","true");trigger.classList.add("connect-ui-working");}
    clearTimeout(hideTimer);indicator?.remove();
    const box=make("div","connect-process-notice connect-process-timeline"),title=make("strong",null,verb),detail=make("small"),heading=make("div","connect-process-heading"),close=make("button","connect-process-dismiss","×");
    box.setAttribute("role","status");box.setAttribute("aria-live","polite");close.type="button";close.setAttribute("aria-label","Dismiss progress");close.hidden=true;close.addEventListener("click",()=>{box.remove();if(indicator===box)indicator=null;});
    heading.append(title,close);
    const list=make("ol","connect-process-steps"),steps=["Action started","Server request","Review operation result"].map(text=>{const li=make("li"),marker=make("span","connect-process-marker");marker.setAttribute("aria-hidden","true");li.append(marker,make("span",null,text));list.append(li);return li;});
    box.append(heading,detail,list);document.body.append(box);indicator=box;
    const job={box,title,detail,steps,verb,sent:0,received:0,inflight:0,failed:false,confirmed:false,cancelled:false,finished:false};
    active=job;paint(job);
    return ()=>{if(job.finished)return;job.finished=true;if(trigger){trigger.classList.remove("connect-ui-working");delete trigger.dataset.loadingLabel;trigger.removeAttribute("aria-busy");}paint(job);if(active===job){active=null;hideTimer=setTimeout(()=>{box.remove();if(indicator===box)indicator=null;},job.failed?12000:6500);}};
  }
  async function request(...args){
    const job=active;
    if(job){job.sent++;job.inflight++;paint(job);}
    try{const response=await fetch(...args);if(job){job.received++;if(!response.ok)job.failed=true;}return response;}
    catch(error){if(job)job.failed=true;throw error;}
    finally{if(job){job.inflight--;paint(job);}}
  }
  function notify(message,type="error"){
    if(!message)return;
    if(active){if(type==="error")active.failed=true;else if(type==="success")active.confirmed=true;paint(active);}
    document.querySelector(".connect-ui-toast")?.remove();clearTimeout(noticeTimer);
    const toast=make("div","connect-ui-toast");toast.dataset.type=type;toast.setAttribute("role",type==="error"?"alert":"status");
    const copy=make("div");copy.append(make("strong",null,type==="error"?"Request could not be completed":"Completed"),make("p",null,String(message)));
    const close=make("button","connect-toast-close","×");close.type="button";close.setAttribute("aria-label","Dismiss notification");close.addEventListener("click",()=>toast.remove());toast.append(copy,close);document.body.append(toast);if(type!=="error")noticeTimer=setTimeout(()=>toast.remove(),6500);
  }
  window.ConnectUI={confirm,begin,notify,request};
})();
