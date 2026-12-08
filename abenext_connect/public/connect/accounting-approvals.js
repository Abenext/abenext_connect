(() => {
  "use strict";
  const app=document.getElementById("approval-app"); if(!app)return;
  const el=id=>document.getElementById(id), admin=app.dataset.admin==="1";
  const base="/api/method/abenext_connect.intelligence.approval_api.";
  let current=null, busy=false, blob=null, url=null;
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let path=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else path+="?"+new URLSearchParams(data);
    const r=await window.ConnectUI.request(path,opts); if(!r.ok)throw Error("Request failed. Check access, assignment and saved revision.");
    const out=await r.json(); if(!("message" in out))throw Error("Unexpected response."); return out.message;
  }
  function controls(){
    for(const id of ["approval-list","approval-refresh","assign-company","assign-user","assign-save","assign-revoke"])if(el(id))el(id).disabled=busy;
    el("decision-approve").disabled=busy||!current?.can_decide||!blob;
    el("decision-reject").disabled=busy||!current?.can_decide;
    if(admin)el("decision-withdraw").disabled=busy||current?.status!=="Pending Approval";
    el("approval-download").disabled=busy||!blob;
  }
  async function perform(fn){if(busy)return;busy=true;const finish=window.ConnectUI.begin();controls();try{await fn();}catch(e){window.ConnectUI.notify(e.message);el("queue-status").textContent=e.message;}finally{finish();busy=false;controls();}}
  function reset(){current=null;blob=null;if(url)URL.revokeObjectURL(url);url=null;el("approval-preview").replaceChildren();el("approval-detail").hidden=true;}
  async function refresh(selected=""){
    const rows=await rpc("queue");el("approval-list").replaceChildren(new Option("Select review",""),...rows.map(r=>{const o=new Option(r.submitted_at+" · "+r.status+" · "+r.configuration.slice(0,12),r.name);o.dataset.listFields=JSON.stringify(r);return o;}));
    el("approval-list").value=selected;el("queue-status").textContent=rows.length+" accessible reviews.";
    if(selected&&rows.some(r=>r.name===selected))await open(selected);else reset();
  }
  async function open(name){
    reset();if(!name)return;const data=await rpc("details",{name});current=data;
    el("decision-status").textContent=data.status;el("decision-context").textContent=data.review.kind+" · revision "+data.revision+" · Submitted by "+data.submitted_by+" · Reviewer "+data.reviewer;
    el("decision-note").value=data.decision_note||"";el("decision-message").textContent=data.decided_by?"Decision by "+data.decided_by+" · "+data.decided_at:"";
    el("approval-validation").textContent=data.validation.mode+". "+data.validation.warnings.join(" ");
    const qc=data.validation.qc_attestation;
    if(qc)el("approval-validation").textContent+=" · QC attested by "+qc.by+" · Revision "+qc.revision+" · Source, transaction rows, amounts and accounts checked.";
    const arithmetic=data.validation.invoice_arithmetic;
    if(arithmetic)el("approval-validation").textContent+=" · Invoice arithmetic: "+(arithmetic.balanced?"Balanced":"Mismatch")+" · Discount "+arithmetic.discount+" · Freight "+arithmetic.freight+" · Tax "+arithmetic.tax+" · Calculated total "+arithmetic.calculated_total;
    const live=data.validation.online_transaction_check;
    if(live)el("approval-validation").textContent+=" · Online evidence ("+live.checked_at+"): "+live.outcome+(live.details.length?" · "+live.details.map(r=>"Transaction "+r.id+" · "+(r.same_party?"same party":"different party")+" · "+(r.exact_candidate?"exact candidate":"review differences")+" · linked payment IDs: "+r.linked_payments.map(p=>p.type+" "+p.id).join(", ")).join("; "):"")+" · Review only; no posting.";
    el("frozen-fields").replaceChildren(...Object.entries(data.review.fields).map(([key,value])=>{const box=document.createElement("div"),title=document.createElement("strong"),p=document.createElement("p");title.textContent=key;p.textContent=value||"—";box.append(title,p);return box;}));
    const columns=Object.keys(data.review.rows[0]||{}),head=document.createElement("tr");
    for(const c of columns){const th=document.createElement("th");th.textContent=c;head.append(th);}
    el("frozen-head").replaceChildren(head);el("frozen-rows").replaceChildren(...data.review.rows.map(row=>{const tr=document.createElement("tr");for(const c of columns){const td=document.createElement("td");td.textContent=row[c]||"—";tr.append(td);}return tr;}));
    el("approval-posting-next").hidden=!(admin&&data.status==="Approved for review"&&data.validation.transaction_digest);
    el("approval-posting-next").textContent="";
    if(!el("approval-posting-next").hidden){const link=document.createElement("a");link.href=data.validation.provider==="Online"?"/connect-online":"/connect-desktop";link.textContent="Open approved posting workflow";el("approval-posting-next").append(link," · Separate owner authorization, live duplicate checks and provider preflight required.");}
    el("approval-detail").hidden=false;
    const response=await window.ConnectUI.request(base+"original?"+new URLSearchParams({name}),{credentials:"same-origin",cache:"no-store"});
    if(!response.ok)throw Error("Original could not be opened.");blob=await response.blob();url=URL.createObjectURL(blob);
    if(blob.type.includes("pdf")){const frame=document.createElement("iframe");frame.title="Original PDF";frame.setAttribute("sandbox","");frame.referrerPolicy="no-referrer";frame.src=url;el("approval-preview").append(frame);}
    else {const img=document.createElement("img");img.alt="Original document";img.src=url;el("approval-preview").append(img);}
  }
  el("approval-refresh").addEventListener("click",()=>perform(()=>refresh(current?.name||"")));
  el("approval-list").addEventListener("change",()=>perform(()=>open(el("approval-list").value)));
  el("approval-download").addEventListener("click",()=>{if(!blob)return;const link=document.createElement("a");link.href=url;link.download="Original"+(blob.type.includes("pdf")?".pdf":blob.type.includes("png")?".png":".jpg");document.body.append(link);link.click();link.remove();});
  async function decide(decision){if(!current?.can_decide)return;const note=el("decision-note").value.trim();if(!note)throw Error("Enter a review note.");if(!await window.ConnectUI.confirm(decision+" this frozen document? No QuickBooks posting."))return;await rpc("decide",{name:current.name,decision,note},true);await refresh(current.name);}
  el("decision-approve").addEventListener("click",()=>perform(()=>decide("Approved for review")));
  el("decision-reject").addEventListener("click",()=>perform(()=>decide("Rejected")));
  if(admin){
    async function assignment(){const configuration=el("assign-company").value;if(!configuration)return;const result=await rpc("assignment",{configuration});el("assign-user").value=result.reviewer;el("assign-status").textContent=result.enabled?"Enabled reviewer: "+result.reviewer:"No active assignment.";}
    el("assign-company").addEventListener("change",()=>perform(assignment));
    el("assign-save").addEventListener("click",()=>perform(async()=>{await rpc("assign",{configuration:el("assign-company").value,reviewer:el("assign-user").value.trim()},true);await assignment();}));
    el("assign-revoke").addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Revoke reviewer access for this company?"))return;await rpc("revoke",{configuration:el("assign-company").value},true);await assignment();}));
    el("decision-withdraw").addEventListener("click",()=>perform(async()=>{const note=el("decision-note").value.trim();if(!note)throw Error("Enter a withdrawal note.");if(!current||!await window.ConnectUI.confirm("Withdraw this pending review?"))return;await rpc("withdraw",{name:current.name,note},true);await refresh(current.name);}));
  }
  perform(async()=>{if(admin){const rows=await rpc("list_configurations",{},false,"/api/method/abenext_connect.finance.setup_api.");el("assign-company").replaceChildren(new Option("Select company",""),...rows.map(r=>new Option(r.business_name+" · "+r.company_hint,r.name)));}await refresh();});
})();
