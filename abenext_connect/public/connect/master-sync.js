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
  async function perform(fn){if(busy)return;busy=true;const finish=window.ConnectUI.begin();for(const node of app.querySelectorAll("input,select,button"))node.disabled=true;try{await fn();el("sync-status").textContent="Completed locally. No provider writes.";}catch(e){window.ConnectUI.notify(e.message);el("sync-status").textContent=e.message;}finally{finish();busy=false;for(const node of app.querySelectorAll("input,select,button"))node.disabled=false;}}
  async function refresh(keep=""){
    rows=v("sync-company")?await rpc("records",{configuration:v("sync-company")}):[];
    el("sync-mapping").replaceChildren(new Option("Select linked master",""),...rows.map(r=>{const o=new Option(r.kind+" · "+r.local_name+" · "+r.remote_id,r.name);o.dataset.listFields=JSON.stringify(r);return o;}));
    el("sync-mapping").value=keep;el("sync-name").value=selected()?.local_name||"";show(selected()||{});
  }
  function args(){const row=selected();if(!row||!v("sync-snapshot"))throw Error("Select mapping and latest capture.");return {mapping:row.name,expected_revision:row.revision,snapshot:v("sync-snapshot")};}
  el("sync-company").addEventListener("change",()=>perform(async()=>{
    el("sync-snapshot").replaceChildren(new Option("Select latest capture",""));rows=[];await refresh();
    if(!v("sync-company"))return;
    for(const r of await rpc("available",{configuration:v("sync-company")},false,"/api/method/abenext_connect.finance.master_request_api."))el("sync-snapshot").append(new Option(r.captured_at+" · "+r.row_count+" records",r.name));
  }));
  el("sync-mapping").addEventListener("change",()=>{el("sync-name").value=selected()?.local_name||"";show(selected()||{});});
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
  perform(async()=>{const data=await rpc("list_configurations",{},false,"/api/method/abenext_connect.finance.setup_api.");el("sync-company").replaceChildren(new Option("Select company",""),...data.map(r=>new Option(r.provider+" · "+r.business_name+" · "+r.company_hint,r.name)));});
})();
