(() => {
  "use strict";
  const app=document.getElementById("customer-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.customer_api.";
  const storageBase="/api/method/abenext_connect.files.storage_api.";
  const portalBase="/api/method/abenext_connect.portal_admin.";
  const jobBase="/api/method/abenext_connect.sync.scheduler.";
  let busy=false;
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const r=await fetch(url,opts);if(!r.ok)throw Error("Request failed. Check record ownership, access and required fields.");
    const body=await r.json();if(!("message" in body))throw Error("Unexpected server response.");return body.message;
  }
  const value=id=>el(id).value;
  function options(id,rows,label,selected=""){
    el(id).replaceChildren(new Option("Select…",""),...rows.map(r=>new Option(label(r),r.name)));
    el(id).value=selected;
  }
  function controls(){
    for(const node of app.querySelectorAll("button,input,select"))node.disabled=busy;
    el("storage-save").disabled=busy||!value("customer-select");
    el("company-bind").disabled=busy||!value("customer-select")||!value("company-config");
    for(const id of ["job-save","job-refresh","job-integration","job-frequency","job-requested"])el(id).disabled=busy||!value("company-select");
    el("member-add").disabled=busy||!value("company-select");
    el("member-revoke").disabled=busy||!value("member-select");
    el("grant-create").disabled=busy||!value("member-select")||!value("grant-draft");
    el("grant-revoke").disabled=busy||!value("grant-select");
    for(const id of ["portal-folder-save","portal-folder-load","portal-folder-select"])el(id).disabled=busy||!value("member-select");
    el("portal-folder-place").disabled=busy||!value("member-select")||!value("grant-select");
  }
  async function perform(fn){if(busy)return;busy=true;controls();try{await fn();}catch(e){el("customer-status").textContent=e.message;}finally{busy=false;controls();}}
  async function refreshCustomers(selected=""){options("customer-select",await rpc("customers"),r=>r.customer_name+" · "+r.customer_code,selected);await refreshCompanies();await loadStorage();}
  async function refreshCompanies(selected=""){
    const customer=value("customer-select");
    options("company-select",customer?await rpc("companies",{customer}):[],r=>r.company_name,selected);
    await refreshMembers();await readiness();await loadJobs();
  }
  async function refreshMembers(selected=""){
    const company_scope=value("company-select");
    options("member-select",company_scope?await rpc("members",{company_scope}):[],r=>r.member+(r.enabled?"":" · Revoked"),selected);
    await refreshGrants();
  }
  async function refreshGrants(){
    const membership=value("member-select");
    options("portal-folder-select",[],r=>r.folder_name);el("portal-folder-status").textContent="";el("portal-folder-name").value="";el("portal-folder-enabled").checked=true;el("portal-folder-upload").checked=false;
    options("grant-select",membership?await rpc("grants",{membership}):[],r=>r.draft.slice(0,12)+(r.enabled?" · Granted":" · Revoked"));
    options("grant-draft",[],r=>r.name);
    if(membership){
      try{options("grant-draft",await rpc("eligible_documents",{membership}),r=>r.original_name+" · "+r.document_type);}
      catch(e){el("customer-status").textContent="No eligible documents or membership is revoked.";}
    }
  }
  async function readiness(){
    const company_scope=value("company-select");
    el("readiness-rows").replaceChildren();el("readiness-evidence").textContent="Select a customer company.";
    if(!company_scope)return;
    const data=await rpc("readiness",{company_scope},false,"/api/method/abenext_connect.production_api.");
    const e=data.evidence;
    el("readiness-evidence").textContent=data.customer+" · "+data.company+" · "+data.provider+" · Not production ready. "+e.master_snapshots+" saved master snapshots, "+e.document_drafts+" drafts, "+e.approved_reviews+" approved reviews, "+e.enabled_memberships+" enabled memberships, "+e.enabled_document_grants+" enabled grants. ShareFile mapping "+(e.sharefile_mapping_saved?"saved (not live verified)":"not saved")+".";
    el("readiness-evidence").textContent+=" "+e.master_requests+" master proposals · "+e.master_mappings+" name mappings · "+e.sharefile_upload_plans+" blocked upload plans · "+e.sync_runs+" scheduled runs. Central grants: "+Object.values(data.features).filter(Boolean).length+"/"+Object.keys(data.features).length+". Infrastructure flags set: "+Object.entries(data.infrastructure_flags).filter(([k,v])=>v).map(([k])=>k).join(", ")+". Flags are not runtime verification.";
    el("readiness-rows").replaceChildren(...data.milestones.map(row=>{const tr=document.createElement("tr");for(const text of [row.phase,row.label,row.status,row.detail]){const td=document.createElement("td");td.textContent=text;tr.append(td);}return tr;}));
  }
  async function loadStorage(){
    const customer=value("customer-select");
    el("storage-status").textContent="";
    if(!customer){el("storage-enable").checked=false;return;}
    const data=await rpc("status",{customer},false,storageBase);
    el("storage-count").value=data.max_documents;el("storage-mib").value=data.max_mib;el("storage-enable").checked=data.enabled;
    el("storage-status").textContent=data.documents+" / "+data.max_documents+" documents · "+(data.bytes/1048576).toFixed(2)+" / "+data.max_mib+" MiB · "+(data.operator_verified?"Infrastructure verification flag set":"Backup/restore verification required")+(data.enabled?" · Intake policy enabled":" · Intake policy disabled");
  }
  el("storage-save").addEventListener("click",()=>perform(async()=>{
    if(!window.confirm("Save this customer storage policy? Disabling stops new private-storage intake, not downloads of existing originals."))return;
    await rpc("configure",{customer:value("customer-select"),max_documents:Number(value("storage-count")),max_mib:Number(value("storage-mib")),enabled:el("storage-enable").checked,confirmation:"CONFIRM_CUSTOMER_STORAGE_POLICY"},true,storageBase);
    await loadStorage();
  }));
  el("customer-select").addEventListener("change",()=>perform(async()=>{await refreshCompanies();await loadStorage();}));
  el("company-select").addEventListener("change",()=>perform(async()=>{await refreshMembers();await readiness();await loadJobs();}));
  el("member-select").addEventListener("change",()=>perform(refreshGrants));
  el("grant-draft").addEventListener("change",controls);el("grant-select").addEventListener("change",controls);el("company-config").addEventListener("change",controls);
  el("customer-create").addEventListener("click",()=>perform(async()=>{
    const row=await rpc("create_customer",{customer_name:value("customer-name"),customer_code:value("customer-code")},true);
    el("customer-name").value="";el("customer-code").value="";await refreshCustomers(row.name);el("customer-status").textContent="Customer registered.";
  }));
  el("company-bind").addEventListener("click",()=>perform(async()=>{
    if(!window.confirm("Confirm this customer owns the existing configuration and all its associated data. Binding is permanent."))return;
    const row=await rpc("bind_company",{customer:value("customer-select"),configuration:value("company-config"),company_name:value("company-name"),confirmation:"CONFIRM_EXISTING_COMPANY_OWNERSHIP"},true);
    await refreshCompanies(row.name);el("customer-status").textContent="Company bound.";
  }));
  el("member-add").addEventListener("click",()=>perform(async()=>{
    const row=await rpc("add_member",{company_scope:value("company-select"),member:value("member-user").trim()},true);
    await refreshMembers(row.name);await readiness();el("customer-status").textContent="Membership saved; portal still blocked.";
  }));
  el("member-revoke").addEventListener("click",()=>perform(async()=>{
    if(!window.confirm("Revoke this membership and all document grants?"))return;
    const membership=value("member-select");await rpc("revoke_member",{membership},true);await refreshMembers(membership);await readiness();
  }));
  el("grant-create").addEventListener("click",()=>perform(async()=>{
    if(!window.confirm("Confirm this exact original can be shared with this user."))return;
    await rpc("grant_document",{membership:value("member-select"),draft:value("grant-draft"),confirmation:"EXPLICIT_CUSTOMER_DOCUMENT_SHARE"},true);await refreshGrants();await readiness();el("customer-status").textContent="Grant saved; customer access remains blocked.";
  }));
  el("grant-revoke").addEventListener("click",()=>perform(async()=>{
    if(!window.confirm("Revoke this document grant?"))return;
    await rpc("revoke_document",{grant:value("grant-select")},true);await refreshGrants();await readiness();
  }));
  async function loadPortalFolders(selected=""){
    const rows=await rpc("folders",{membership:value("member-select")},false,portalBase);
    options("portal-folder-select",rows,r=>r.folder_name+(r.enabled?"":" · Disabled"),selected);
    el("portal-folder-status").textContent=rows.length+" folders for selected member.";
  }
  el("portal-folder-load").addEventListener("click",()=>perform(()=>loadPortalFolders()));
  el("portal-folder-save").addEventListener("click",()=>perform(async()=>{
    const row=await rpc("save_folder",{membership:value("member-select"),folder_name:value("portal-folder-name"),allow_upload:el("portal-folder-upload").checked,enabled:el("portal-folder-enabled").checked},true,portalBase);
    await loadPortalFolders(row.name);
  }));
  el("portal-folder-place").addEventListener("click",()=>perform(async()=>{
    if(!window.confirm("Move this existing document grant into the selected member folder?"))return;
    await rpc("place_grant",{grant:value("grant-select"),folder:value("portal-folder-select")},true,portalBase);
    el("portal-folder-status").textContent="Grant placement saved.";
  }));
  async function loadJobs(){
    const company_scope=value("company-select");
    el("job-state").textContent="";el("job-history").replaceChildren();el("job-frequency").value="Manual";el("job-requested").checked=false;
    if(!company_scope)return;
    const rows=await rpc("schedules",{company_scope},false,jobBase),row=rows.find(r=>r.integration===value("job-integration"));
    if(row){el("job-frequency").value=row.frequency;el("job-requested").checked=row.requested;el("job-state").textContent=row.state+" · "+(row.effective_enabled?"Effective schedule":"Not active");}
    else el("job-state").textContent="Not configured";
    for(const item of await rpc("history",{company_scope},false,jobBase)){const node=document.createElement("p");node.textContent=item.integration+" · "+item.state+" · "+item.reason;el("job-history").append(node);}
  }
  el("job-integration").addEventListener("change",()=>perform(loadJobs));
  el("job-refresh").addEventListener("click",()=>perform(loadJobs));
  el("job-save").addEventListener("click",()=>perform(async()=>{
    await rpc("configure",{company_scope:value("company-select"),integration:value("job-integration"),frequency:value("job-frequency"),requested:el("job-requested").checked},true,jobBase);
    await loadJobs();
  }));
  perform(async()=>{options("company-config",await rpc("list_configurations",{},false,"/api/method/abenext_connect.finance.setup_api."),r=>r.business_name+" · "+r.company_hint);await refreshCustomers();});
})();
