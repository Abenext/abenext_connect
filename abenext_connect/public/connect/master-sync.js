(() => {
  "use strict";
  const app=document.getElementById("sync-app");if(!app)return;
  const el=id=>document.getElementById(id),v=id=>el(id).value,base="/api/method/abenext_connect.finance.master_sync_api.";
  let busy=false,rows=[];
  const selected=()=>rows.find(r=>r.name===v("sync-mapping"));
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const r=await window.ConnectUI.request(url,opts);if(!r.ok)throw Error("Request failed. Check latest capture, identity, direction and revision.");
    return (await r.json()).message;
  }
  function show(data){el("sync-result").textContent=JSON.stringify(data,null,2);}
  function showRecord(){
    const row=selected();el("sync-record-detail").hidden=!row;
    el("sync-record-title").textContent=row?row.local_name+" · "+row.kind:"Linked master details";
    el("sync-name").value=row?.local_name||"";show(row||{});
  }
  function updateLocation(){
    const url=new URL(location.href);if(v("sync-company"))url.searchParams.set("configuration",v("sync-company"));else url.searchParams.delete("configuration");
    url.hash="";history.replaceState(null,"",url.pathname+url.search);
  }
  async function perform(fn){if(busy)return;busy=true;const finish=window.ConnectUI.begin();for(const node of app.querySelectorAll("input,select,button"))node.disabled=true;try{await fn();el("sync-status").textContent="Completed locally. No provider writes.";}catch(e){window.ConnectUI.notify(e.message);el("sync-status").textContent=e.message;}finally{finish();busy=false;for(const node of app.querySelectorAll("input,select,button"))node.disabled=false;}}
  async function refresh(keep=""){
    rows=v("sync-company")?await rpc("records",{configuration:v("sync-company")}):[];
    el("sync-mapping").replaceChildren(new Option("Select linked master",""),...rows.map(r=>{const o=new Option(r.kind+" · "+r.local_name+" · "+r.remote_id,r.name);o.dataset.listFields=JSON.stringify(r);return o;}));
    el("sync-mapping").value=keep;showRecord();
  }
  function args(){const row=selected();if(!row||!v("sync-snapshot"))throw Error("Select mapping and latest capture.");return {mapping:row.name,expected_revision:row.revision,snapshot:v("sync-snapshot")};}
  async function loadCompany(){
    el("sync-snapshot").replaceChildren(new Option("Select latest capture",""));rows=[];el("sync-link-fields").hidden=true;el("sync-capture-note").textContent="Select a company.";await refresh();
    if(!v("sync-company"))return;
    const captures=await rpc("available",{configuration:v("sync-company")},false,"/api/method/abenext_connect.finance.master_request_api.");
    for(const r of captures)el("sync-snapshot").append(new Option(r.captured_at+" · "+r.row_count+" records",r.name));
    el("sync-capture-note").textContent=captures.length?captures.length+" eligible saved captures. Select the latest applicable capture for comparisons.":"No eligible capture. Verify company registration and capture a current snapshot.";
    if(captures.length===1)el("sync-snapshot").value=captures[0].name;
  }
  el("sync-company").addEventListener("change",()=>perform(async()=>{updateLocation();el("sync-id").value="";await loadCompany();}));
  el("sync-mapping").addEventListener("change",showRecord);
  el("sync-record-back").addEventListener("click",()=>{el("sync-mapping").value="";showRecord();});
  el("sync-refresh").addEventListener("click",()=>perform(()=>refresh(v("sync-mapping"))));
  el("sync-link").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Create local mirror of this exact captured master identity?"))return;
    const row=await rpc("link_record",{configuration:v("sync-company"),snapshot:v("sync-snapshot"),kind:v("sync-kind"),remote_id:v("sync-id"),direction:v("sync-direction"),confirmation:"LINK_EXACT_MASTER_NAME"},true);
    await refresh(row.name);
  }));
  el("sync-edit").addEventListener("click",()=>perform(async()=>{const row=await rpc("edit_local",{...args(),local_name:v("sync-name")},true);await refresh(row.name);}));
  el("sync-compare").addEventListener("click",()=>perform(async()=>show(await rpc("compare",args(),true))));
  for(const [id,confirmation] of [["sync-adopt","ADOPT_REMOTE_NAME"],["sync-conflict","RESOLVE_CONFLICT_USE_REMOTE"]])el(id).addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Replace the local mirror name with the captured QuickBooks name? No remote write."))return;
    const row=await rpc("adopt_remote",{...args(),confirmation},true);await refresh(row.name);
  }));
  el("sync-history").addEventListener("click",()=>perform(async()=>{if(!selected())throw Error("Select mapping.");show(await rpc("history",{mapping:selected().name}));}));
  perform(async()=>{
    const data=await rpc("list_configurations",{},false,"/api/method/abenext_connect.finance.setup_api.");
    el("sync-company").replaceChildren(new Option("Select company",""),...data.map(r=>{const o=new Option(r.business_name+" — "+r.provider+" — "+r.company_hint,r.name);o.dataset.listFields=JSON.stringify(r);return o;}));
    const cfg=new URLSearchParams(location.search).get("configuration"),context=new URLSearchParams(location.hash.slice(1));
    if(!data.some(r=>r.name===cfg))return;
    el("sync-company").value=cfg;el("sync-company").connectShowDetail?.(cfg);await loadCompany();
    if(context.get("configuration")!==cfg)return;
    const latest=await rpc("latest",{configuration:cfg},false,"/api/method/abenext_connect.finance.master_directory_api.");
    const row=latest.rows.find(r=>r.kind===context.get("kind")&&r.remote_id===context.get("remote_id"));
    if(!latest.action_ready||latest.snapshot!==context.get("snapshot")||row?.active!=="Active"||!Array.from(el("sync-snapshot").options).some(o=>o.value===latest.snapshot))throw Error("Capture changed or identity unavailable. Return to Master Data and refresh.");
    el("sync-snapshot").value=latest.snapshot;el("sync-kind").value=row.kind;el("sync-id").value=row.remote_id;
    const linked=rows.find(r=>r.kind===row.kind&&r.remote_id===row.remote_id);
    if(linked){el("sync-mapping").value=linked.name;showRecord();}
    else el("sync-link-fields").hidden=false;
    history.replaceState(null,"",location.pathname+location.search);
  });
})();
