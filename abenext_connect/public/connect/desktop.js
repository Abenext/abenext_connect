(() => {
  "use strict";
  const app=document.getElementById("desktop-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.finance.desktop_registration.";
  const writeBase="/api/method/abenext_connect.finance.desktop_write_api.",checkBase="/api/method/abenext_connect.finance.transaction_check_api.";
  const sessionBase="/api/method/abenext_connect.finance.desktop_write_session.";
  let busy=false,current=null,phase=-1,failed=-1;
  const timeline=window.ConnectServiceProgress.create(app,[
    ["Generate registration","Save the company file and create QWC credentials."],
    ["Activate persistent access","Requires separately approved infrastructure and authorization."],
    ["Read company records","QuickBooks Web Connector must complete a verified read."]
  ]);
  function updateProgress(){
    const valid=!!current?.current,enabled=valid&&!!current?.effective_enabled;
    const states=[valid?"done":"pending",enabled?"done":"pending",enabled&&current.status==="Snapshot saved"&&current.last_snapshot?"done":enabled&&current.status==="Reading"?"running":enabled&&current.status==="Read failed or closed"?"error":"pending"];
    if(phase>=0)states[phase]="running";else if(failed>=0)states[failed]="error";
    timeline(states,[null,valid&&!enabled?"Registration saved; activation blocked or paused.":null,current?.status||null]);
  }
  const actionStages={"desktop-register":0,"desktop-download":0};
  const cfg=()=>el("desktop-company").value;
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const r=await window.ConnectUI.request(url,opts);if(!r.ok)throw Error("Request failed. Check customer ownership, company path and saved frequency.");
    return (await r.json()).message;
  }
  function controls(){
    for(const node of app.querySelectorAll("input,button,select"))node.disabled=busy;
    el("desktop-register").disabled=busy||!cfg();
    el("desktop-download").disabled=busy||!current?.current;
    el("desktop-revoke").disabled=busy||!current?.configured;
    el("desktop-write-refresh").disabled=busy||!cfg();
    el("desktop-write-reserve").disabled=busy||!cfg()||!current?.current||!el("desktop-write-review").value;
  }
  async function perform(fn){if(busy)return;busy=true;failed=-1;phase=actionStages[document.activeElement?.id]??-1;updateProgress();const finish=window.ConnectUI.begin();controls();try{await fn();}catch(e){failed=phase;window.ConnectUI.notify(e.message);el("desktop-status").textContent=e.message;}finally{phase=-1;updateProgress();finish();busy=false;controls();}}
  function clear(){el("desktop-credentials").hidden=true;el("desktop-password").value="";el("desktop-user").value="";}
  function show(data){
    current=data;updateProgress();clear();el("desktop-file").value=data.company_file||"";
    el("desktop-file").readOnly=!!data.configured;el("desktop-requested").checked=!!data.requested;
    el("desktop-frequency").textContent="Saved frequency: "+(data.frequency||"Select company");
    el("desktop-status").textContent=(data.status||"Select company")+(data.configured?(data.effective_enabled?" · Active":" · Not active"):"");
    el("desktop-history").textContent=data.last_snapshot?"Last saved snapshot: "+data.last_snapshot:"No saved registration snapshot.";
  }
  function download(qwc){
    const blob=new Blob([qwc],{type:"application/xml"}),url=URL.createObjectURL(blob),a=document.createElement("a");
    a.href=url;a.download="Abenext-Connect-"+cfg().slice(0,12)+".qwc";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function loadPlans(){
    el("desktop-write-review").replaceChildren(new Option("Select approved review",""));
    el("desktop-write-list").replaceChildren();el("desktop-write-status").textContent="";
    if(!cfg())return;
    const rows=await rpc("available",{configuration:cfg()},false,checkBase);
    for(const row of rows)el("desktop-write-review").add(new Option(row.kind+" · "+row.reference,row.name));
    const result=await rpc("history",{configuration:cfg()},false,writeBase);
    el("desktop-write-status").textContent=result.reason;
    for(const row of result.plans){const p=document.createElement("p");p.textContent=row.reference+" · "+row.operation+" · "+row.journal_state+" · "+row.prepared_at;if(row.journal_state==="Pending"){
      const ref=document.createElement("button");ref.textContent="Get owner approval reference";ref.addEventListener("click",()=>perform(async()=>{const result=await rpc("production_approval_reference",{plan:row.name},true,sessionBase);el("desktop-write-status").textContent="Owner approval reference: "+result.approval_reference;}));p.append(" ",ref);
      const start=document.createElement("button");start.textContent="Prepare live posting QWC";start.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Authorize one actual "+row.operation+" "+row.reference+" in the selected Desktop company?"))return;const data=await rpc("prepare_production",{plan:row.name,confirmation:"AUTHORIZE_ONE_REAL_DESKTOP_POST"},true,sessionBase);el("desktop-user").value=data.username;el("desktop-password").value=data.password;el("desktop-credentials").hidden=false;window.ConnectServiceProgress.reveal(app,"desktop-credentials");download(data.qwc);el("desktop-write-status").textContent="Live posting window opened for "+Math.floor(data.expires_in/60)+" minutes. Run this QWC in the approved company; posting is not yet confirmed.";}));p.append(" ",start);
    }el("desktop-write-list").append(p);}
  }
  el("desktop-company").addEventListener("change",()=>perform(async()=>{show({});if(cfg())show(await rpc("status",{configuration:cfg()}));await loadPlans();}));
  el("desktop-write-review").addEventListener("change",controls);
  el("desktop-write-refresh").addEventListener("click",()=>perform(loadPlans));
  el("desktop-write-reserve").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Reserve one posting plan only? No QuickBooks transaction will be sent."))return;
    await rpc("reserve",{configuration:cfg(),review:el("desktop-write-review").value,confirmation:"RESERVE_DESKTOP_CREATE_ONLY"},true,writeBase);
    await loadPlans();
  }));
  el("desktop-register").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Generate or rotate credentials for the query-only connector? QuickBooks must grant read/write permission for Web Connector FileID registration. Connect read sessions remain query-only. Prior password will stop working."))return;
    const data=await rpc("register",{configuration:cfg(),company_file:el("desktop-file").value,requested:el("desktop-requested").checked,confirmation:"REGISTER_PERSISTENT_READ_ONLY"},true);
    show(data);el("desktop-user").value=data.username;el("desktop-password").value=data.password;el("desktop-credentials").hidden=false;window.ConnectServiceProgress.reveal(app,"desktop-credentials");download(data.qwc);
  }));
  el("desktop-download").addEventListener("click",()=>perform(async()=>download((await rpc("download_qwc",{configuration:cfg()},true)).qwc)));
  el("desktop-revoke").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Revoke this registration and its current password?"))return;
    await rpc("revoke",{configuration:cfg()},true);show(await rpc("status",{configuration:cfg()}));
  }));
  el("desktop-hide").addEventListener("click",clear);
  window.addEventListener("pagehide",clear);
  const selected=new URLSearchParams(location.search).get("configuration");
  if(!selected||!/^[A-Za-z0-9_-]{1,140}$/.test(selected)){window.location.replace("/connect-quickbooks");return;}
  perform(async()=>{
    const row=await rpc("get_configuration",{name:selected},false,"/api/method/abenext_connect.finance.setup_api.");
    if(row.name!==selected||row.provider!=="Desktop")throw Error("Open the correct provider from QuickBooks configurations.");
    const data=await rpc("status",{configuration:selected});
    el("desktop-company").replaceChildren(new Option(row.business_name+" · "+row.company_hint,row.name,true,true));
    el("desktop-back").href="/connect-quickbooks?"+new URLSearchParams({configuration:row.name});
    show(data);
    if(!data.company_file){try{const saved=await rpc("load",{configuration:selected},false,"/api/method/abenext_connect.finance.desktop_preferences.");el("desktop-file").value=saved.company_file||"";}catch(e){el("desktop-status").textContent+=" · Saved file path unavailable.";}}
    el("desktop-workspace").hidden=false;
    await loadPlans();
  });
})();
