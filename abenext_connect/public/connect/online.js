(() => {
  "use strict";
  const app=document.getElementById("online-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.finance.online_api.";
  const exportBase="/api/method/abenext_connect.finance.online_export_api.";
  let busy=false,current=null,capture=null,phase=-1,failed=-1;
  const timeline=window.ConnectServiceProgress.create(app,[
    ["Save credentials","Save Intuit application settings for the selected company."],
    ["Verify company connection","Authorize and verify the company through Intuit."],
    ["Read master records","Capture the selected master types page by page."],
    ["Save master snapshot","Complete capture and store verified identity data."]
  ]);
  function updateProgress(){
    const complete=!!(capture?.done&&capture?.snapshot),connected=!!current?.connected;
    const states=[current?.configured?"done":"pending",connected?"done":"pending",connected&&complete?"done":"pending",connected&&complete?"done":"pending"];
    if(phase>=0)states[phase]="running";else if(failed>=0)states[failed]="error";
    timeline(states,[null,connected?"Company authorization recorded ("+(current.environment||"environment unknown")+").":null,capture?capture.records+" identities collected"+(capture.done?"":"; continue import."):null,complete?"Snapshot returned by server.":null]);
  }
  const actionStages={"online-save":0,"online-connect":1,"online-start":2,"online-next":2};
  const cfg=()=>el("online-company").value;
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const r=await window.ConnectUI.request(url,opts);if(!r.ok)throw Error("Request failed. Check customer ownership, realm, configuration and Intuit access.");
    return (await r.json()).message;
  }
  function controls(){
    for(const node of app.querySelectorAll("input,button,select"))node.disabled=busy;
    el("online-save").disabled=busy||!cfg();el("online-connect").disabled=busy||!current?.configured;
    el("online-disconnect").disabled=busy||!current?.configured;
    for(const id of ["online-start","online-history"])el(id).disabled=busy||!current?.connected;
    for(const id of ["online-review-load","online-plan-history","online-review"])el(id).disabled=busy||!current?.connected;
    el("online-plan").disabled=busy||!current?.connected||!el("online-review").value;
    el("online-next").disabled=busy||!current?.connected||!capture||capture.done;
  }
  async function perform(fn){if(busy)return;busy=true;failed=-1;phase=actionStages[document.activeElement?.id]??-1;updateProgress();const finish=window.ConnectUI.begin();controls();try{await fn();}catch(e){failed=phase;window.ConnectUI.notify(e.message);el("online-status").textContent=e.message;}finally{phase=-1;updateProgress();finish();busy=false;controls();}}
  function show(data){
    current=data;capture=null;updateProgress();el("online-env").value=data.environment||"Sandbox";el("online-realm").value=data.realm_id||"";
    el("online-client").value=data.client_id||"";el("online-secret").value="";el("online-redirect").value=data.redirect_uri||"";
    el("online-status").textContent=data.status||"Select company";el("online-progress").textContent="";el("online-results").replaceChildren();el("online-review").replaceChildren(new Option("Select review",""));el("online-plan-results").replaceChildren();
  }
  function progress(data){capture=data;updateProgress();el("online-progress").textContent=data.records+" identities collected · "+(data.done?"Capture saved":data.current_kind);}
  el("online-company").addEventListener("change",()=>perform(async()=>{show({});if(cfg())show(await rpc("status",{configuration:cfg()}));}));
  el("online-save").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Authorize read-only application use of this exact QuickBooks company? Replace existing local credentials."))return;
    const secret=el("online-secret").value;el("online-secret").value="";
    show(await rpc("configure",{configuration:cfg(),environment:el("online-env").value,realm_id:el("online-realm").value,client_id:el("online-client").value,client_secret:secret,confirmation:"AUTHORIZED_ONLINE_READ"},true));
  }));
  el("online-connect").addEventListener("click",()=>perform(async()=>{
    const data=await rpc("connect",{configuration:cfg()},true),url=new URL(data.authorize_url);
    if(url.origin!=="https://appcenter.intuit.com"||url.pathname!=="/connect/oauth2")throw Error("Unexpected authorization URL.");
    window.location.assign(url.href);
  }));
  el("online-disconnect").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Disconnect locally? Existing snapshots remain."))return;
    await rpc("disconnect",{configuration:cfg()},true);show(await rpc("status",{configuration:cfg()}));
  }));
  el("online-start").addEventListener("click",()=>perform(async()=>progress(await rpc("begin_capture",{configuration:cfg()},true))));
  el("online-next").addEventListener("click",()=>perform(async()=>progress(await rpc("capture_page",{configuration:cfg(),capture:capture.capture},true))));
  el("online-history").addEventListener("click",()=>perform(async()=>{
    const rows=await rpc("snapshots",{configuration:cfg()}),box=el("online-results");box.replaceChildren();
    for(const row of rows){const p=document.createElement("p");p.textContent=row.captured_at+" · "+row.total+" identities · "+Object.entries(row.counts).map(([k,v])=>k+": "+v).join(" · ");box.append(p);}
  }));
  function showPlans(rows){const box=el("online-plan-results");box.replaceChildren();for(const row of rows){const p=document.createElement("p");p.textContent=row.entity+" · "+row.reference+" · "+row.currency+" "+row.total+" · "+(row.journal_state||row.state)+(row.remote_id?" · Remote ID: "+row.remote_id:"");if(row.journal_state==="Pending"&&current?.environment==="Production"){
      const ref=document.createElement("button");ref.textContent="Get owner approval reference";ref.addEventListener("click",()=>perform(async()=>{const result=await rpc("production_approval_reference",{plan:row.name},true,exportBase);el("online-status").textContent="Owner approval reference: "+result.approval_reference;}));p.append(" ",ref);
      const send=document.createElement("button");send.textContent="Post approved live transaction";send.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Post "+row.entity+" "+row.reference+" ("+row.currency+" "+row.total+") to the selected live QuickBooks company?"))return;await rpc("dispatch_production",{plan:row.name,confirmation:"AUTHORIZE_ONE_REAL_ACCOUNTING_POST"},true,exportBase);showPlans(await rpc("history",{configuration:cfg()},false,exportBase));}));p.append(" ",send);
    }box.append(p);}}
  el("online-review").addEventListener("change",controls);
  el("online-review-load").addEventListener("click",()=>perform(async()=>{
    const rows=await rpc("available",{configuration:cfg()},false,exportBase);
    el("online-review").replaceChildren(new Option("Select review",""),...rows.map(r=>new Option(r.draft.slice(0,16)+" · "+r.name.slice(0,12),r.name)));
  }));
  el("online-plan").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Prepare blocked posting candidate only? No financial writes."))return;
    showPlans([await rpc("prepare",{review:el("online-review").value,confirmation:"PREPARE_ONLINE_BLOCKED_ONLY"},true,exportBase)]);
  }));
  el("online-plan-history").addEventListener("click",()=>perform(async()=>showPlans(await rpc("history",{configuration:cfg()},false,exportBase))));
  const selected=new URLSearchParams(location.search).get("configuration");
  if(!selected||!/^[A-Za-z0-9_-]{1,140}$/.test(selected)){window.location.replace("/connect-quickbooks");return;}
  perform(async()=>{
    const row=await rpc("get_configuration",{name:selected},false,"/api/method/abenext_connect.finance.setup_api.");
    if(row.name!==selected||row.provider!=="Online")throw Error("Open the correct provider from QuickBooks configurations.");
    const data=await rpc("status",{configuration:selected});
    el("online-company").replaceChildren(new Option(row.business_name+" · "+row.company_hint,row.name,true,true));
    el("online-back").href="/connect-quickbooks?"+new URLSearchParams({configuration:row.name});
    show(data);
    el("online-workspace").hidden=false;
    
  });
})();
