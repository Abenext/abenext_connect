(() => {
  "use strict";
  const app=document.getElementById("customer-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.customer_api.";
  const storageBase="/api/method/abenext_connect.files.storage_api.";
  const portalBase="/api/method/abenext_connect.portal_admin.";
  const jobBase="/api/method/abenext_connect.sync.scheduler.";
  let selectedCustomer=null;
  let busy=false, directoryStart=0, directoryTotal=0, requestStart=0,requestNext=null,monitorStart=0,monitorNext=null,auditStart=0,auditNext=null;
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const r=await window.ConnectUI.request(url,opts);if(!r.ok)throw Error("Request failed. Check record ownership, access and required fields.");
    const body=await r.json();if(!("message" in body))throw Error("Unexpected server response.");return body.message;
  }
  const value=id=>el(id).value;
  function options(id,rows,label,selected=""){
    el(id).replaceChildren(new Option("Select…",""),...rows.map(r=>{const o=new Option(label(r),r.name);o.dataset.listFields=JSON.stringify({...r,enabled:r.enabled===undefined?"":r.enabled?"Active":"Disabled",grant_status:r.enabled?"Granted":"Revoked"});return o;}));
    el(id).value=selected;
  }
  function controls(){
    for(const node of app.querySelectorAll("button,input,select"))node.disabled=busy;
    el("customer-prev").disabled=busy||directoryStart===0;
    el("customer-next").disabled=busy||directoryStart+Number(value("customer-page-size"))>=directoryTotal;
    el("customer-mobile-save").disabled=busy||!selectedCustomer?.enabled;
    el("storage-save").disabled=busy||!value("customer-select");
    el("company-bind").disabled=busy||!value("customer-select")||!value("company-config");
    for(const id of ["job-save","job-refresh","job-integration","job-frequency","job-requested"])el(id).disabled=busy||!value("company-select");
    el("member-add").disabled=busy||!value("company-select");
    el("member-revoke").disabled=busy||!value("member-select");
    el("grant-create").disabled=busy||!value("member-select")||!value("grant-draft");
    el("grant-revoke").disabled=busy||!value("grant-select");
    for(const id of ["portal-folder-save","portal-folder-load","portal-folder-select"])el(id).disabled=busy||!value("member-select");
    el("portal-folder-place").disabled=busy||!value("member-select")||!value("grant-select");
    for(const id of ["portal-onboard-load","portal-welcome-draft"])el(id).disabled=busy||!value("member-select");
    for(const id of ["portal-brand-load","portal-brand-save"])el(id).disabled=busy||!value("customer-select");
    for(const id of ["portal-request-load","portal-monitor-load","portal-monitor-filter"])el(id).disabled=busy||!value("member-select");
    el("portal-request-create").disabled=busy||!value("member-select")||!value("portal-folder-select");
    el("portal-audit-load").disabled=busy||!value("member-select");el("portal-audit-prev").disabled=busy||!value("member-select")||auditStart===0;el("portal-audit-next").disabled=busy||!value("member-select")||auditNext===null;
    for(const id of ["portal-report-load","portal-report-csv","portal-report-xlsx"])el(id).disabled=busy||!value("customer-select")||!value("company-select");
    for(const [id,off] of [["portal-request-prev",requestStart===0],["portal-request-next",requestNext===null],["portal-monitor-prev",monitorStart===0],["portal-monitor-next",monitorNext===null]])el(id).disabled=busy||!value("member-select")||off;
  }
  async function perform(fn){if(busy)return;busy=true;const finish=window.ConnectUI.begin();controls();try{await fn();}catch(e){window.ConnectUI.notify(e.message);el("customer-status").textContent=e.message;}finally{finish();busy=false;controls();}}
  function screen(mode){
    el("customer-directory").hidden=mode!=="list";
    el("customer-create-panel").hidden=mode!=="new";
    el("customer-details").hidden=mode!=="detail";
    el("customer-status").textContent="";
  }
  const customerListSettings=window.ConnectTableActions.listSettings("customers",["Customer name","Customer code","Status","Last modified","Customer ID"],[0,1,2],()=>app.querySelector(".customer-list-table"));
  el("customer-sort").before(customerListSettings.button);
  async function loadDirectory(){
    const data=await rpc("customer_list",{search:value("customer-search"),status:value("customer-filter"),code:value("customer-code-filter"),sort:value("customer-sort"),start:directoryStart,page_size:Number(value("customer-page-size"))});
    directoryTotal=data.total;
    if(directoryStart>=directoryTotal&&directoryStart>0){directoryStart=Math.max(0,Math.floor(Math.max(0,directoryTotal-1)/data.page_size)*data.page_size);return loadDirectory();}
    el("customer-count").textContent=directoryTotal+" customer"+(directoryTotal===1?"":"s");
    el("customer-list-empty").hidden=data.rows.length>0;
    el("customer-page-info").textContent=data.rows.length?(data.start+1)+"–"+(data.start+data.rows.length)+" of "+data.total:"0 customers";
    const body=el("customer-list-rows");body.replaceChildren();
    for(const row of data.rows){
      const tr=document.createElement("tr");
      const name=document.createElement("td"),link=document.createElement("button");
      link.className="customer-name-link";link.textContent=row.customer_name;link.addEventListener("click",()=>perform(()=>openCustomer(row)));name.append(link);
      const code=document.createElement("td");code.textContent=row.customer_code;
      const status=document.createElement("td"),pill=document.createElement("span");pill.className="customer-state "+(row.enabled?"is-active":"is-disabled");pill.textContent=row.enabled?"Active":"Disabled";status.append(pill);
      const action=document.createElement("td");action.className="connect-customer-actions";
      const open=document.createElement("button");open.type="button";open.textContent="Open";open.addEventListener("click",()=>perform(()=>openCustomer(row)));
      const remove=document.createElement("button");remove.type="button";remove.textContent="Delete";remove.className="connect-menu-danger";
      remove.addEventListener("click",()=>perform(async()=>{
        if(!await window.ConnectUI.confirm("Permanently delete "+row.customer_name+" ("+row.customer_code+")? Only unused customers without linked records can be deleted."))return;
        el("customer-status").textContent="Checking linked records…";
        const result=await rpc("delete_customer",{customer:row.name,expected_modified:row.modified,confirmation:"DELETE_UNUSED_CONNECT_CUSTOMER"},true);
        if(!result.deleted){el("customer-status").textContent=result.reason||"Customer cannot be deleted.";return;}
        await loadDirectory();el("customer-status").textContent="Customer deleted successfully.";window.ConnectUI.notify("Customer deleted successfully.","success");
      }));

      action.append(window.ConnectTableActions.create("Actions for "+row.customer_name,[open,remove]));
      const modified=document.createElement("td"),id=document.createElement("td");modified.textContent=row.modified||"";id.textContent=row.name;
      tr.append(name,code,status,modified,id,action);body.append(tr);
    }
    customerListSettings.apply();
  }
  async function openCustomer(row){
    selectedCustomer={...row};el("customer-detail-mobile").value=row.mobile_number||"";el("customer-mobile-status").textContent="";
    options("customer-select",[row],r=>r.customer_name,row.name);
    el("customer-detail-title").textContent=row.customer_name;
    el("customer-detail-code").textContent=row.customer_code+" · "+(row.enabled?"Active":"Disabled");
    screen("detail");
    el("portal-brand-title").value="";el("portal-brand-welcome").value="";el("portal-brand-accent").value="Abenext";el("portal-brand-status").textContent="";
    await refreshCompanies();await loadStorage();await loadBranding();
  }
  async function backToList(){selectedCustomer=null;screen("list");el("customer-select").replaceChildren();await loadDirectory();}
  el("customer-new").addEventListener("click",()=>{el("customer-name").value="";el("customer-code").value="";el("customer-mobile").value="";screen("new");el("customer-name").focus();});
  el("customer-cancel").addEventListener("click",()=>perform(backToList));
  el("customer-back").addEventListener("click",()=>perform(backToList));
  function search(){return perform(async()=>{directoryStart=0;await loadDirectory();});}
  let filterTimer=null;
  function autoSearch(){clearTimeout(filterTimer);filterTimer=setTimeout(()=>{if(busy){autoSearch();return;}if(!el("customer-directory").hidden)search();},300);}
  for(const id of ["customer-search","customer-code-filter"])el(id).addEventListener("input",autoSearch);
  el("customer-sort").addEventListener("change",search);
  el("customer-clear").addEventListener("click",()=>{clearTimeout(filterTimer);el("customer-search").value="";el("customer-code-filter").value="";el("customer-filter").value="All";el("customer-sort").value="name_asc";search();});
  el("customer-search-button").addEventListener("click",()=>{clearTimeout(filterTimer);search();});
  el("customer-search").addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();search();}});
  el("customer-filter").addEventListener("change",search);
  el("customer-page-size").addEventListener("change",search);
  el("customer-refresh").addEventListener("click",()=>perform(loadDirectory));
  el("customer-prev").addEventListener("click",()=>perform(async()=>{directoryStart=Math.max(0,directoryStart-Number(value("customer-page-size")));await loadDirectory();}));
  el("customer-next").addEventListener("click",()=>perform(async()=>{directoryStart+=Number(value("customer-page-size"));await loadDirectory();}));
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
    resetPortalActivity();
    el("portal-onboard-steps").replaceChildren();el("portal-welcome-copy").value="";el("portal-welcome-copy").hidden=true;el("portal-folder-category").value="";
    options("portal-folder-select",[],r=>r.folder_name);el("portal-folder-status").textContent="";el("portal-folder-name").value="";el("portal-folder-enabled").checked=true;el("portal-folder-upload").checked=false;
    options("grant-select",membership?await rpc("grants",{membership}):[],r=>r.draft.slice(0,12)+(r.enabled?" · Granted":" · Revoked"));
    options("grant-draft",[],r=>r.name);
    if(membership){
      try{await loadPortalFolders();}catch(e){el("portal-folder-status").textContent="Saved folders unavailable. Refresh before editing.";}
      try{options("grant-draft",await rpc("eligible_documents",{membership}),r=>r.original_name+" · "+r.document_type);}
      catch(e){el("customer-status").textContent="No eligible documents or membership is revoked.";}
    }
  }
  async function readiness(){
    const company_scope=value("company-select");
    el("readiness-rows").replaceChildren();el("module-readiness-rows").replaceChildren();el("readiness-evidence").textContent="Select a customer company.";
    if(!company_scope)return;
    const data=await rpc("readiness",{company_scope},false,"/api/method/abenext_connect.production_api.");
    const e=data.evidence;
    el("readiness-evidence").textContent=data.customer+" · "+data.company+" · "+data.provider+" · Not production ready. "+e.master_snapshots+" saved master snapshots, "+e.document_drafts+" drafts, "+e.approved_reviews+" approved reviews, "+e.enabled_memberships+" enabled memberships, "+e.enabled_document_grants+" enabled grants. ShareFile mapping "+(e.sharefile_mapping_saved?"saved (not live verified)":"not saved")+".";
    el("readiness-evidence").textContent+=" "+e.master_requests+" master proposals · "+e.master_mappings+" name mappings · "+e.sharefile_upload_plans+" blocked upload plans · "+e.sync_runs+" scheduled runs. Central grants: "+Object.values(data.features).filter(Boolean).length+"/"+Object.keys(data.features).length+". Infrastructure flags set: "+Object.entries(data.infrastructure_flags).filter(([k,v])=>v).map(([k])=>k).join(", ")+". Flags are not runtime verification.";
    const host=el("module-readiness-rows");
    for(const row of data.module_readiness||[]){const tr=document.createElement("tr");for(const v of [row.code+" · "+row.title,row.schema_ready?"Available":"Missing schema",row.evidence.map(item=>item.label+": "+(item.count===null?"Unavailable":item.count)).join(" · "),row.entitled?"Granted":"Blocked",row.runtime_verified?"Verified":"Not verified",row.next_check]){const td=document.createElement("td");td.textContent=v;tr.append(td);}host.append(tr);}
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
    if(!await window.ConnectUI.confirm("Save this customer storage policy? Disabling stops new private-storage intake, not downloads of existing originals."))return;
    await rpc("configure",{customer:value("customer-select"),max_documents:Number(value("storage-count")),max_mib:Number(value("storage-mib")),enabled:el("storage-enable").checked,confirmation:"CONFIRM_CUSTOMER_STORAGE_POLICY"},true,storageBase);
    await loadStorage();
  }));
  el("customer-select").addEventListener("change",()=>perform(async()=>{await refreshCompanies();await loadStorage();}));
  el("company-select").addEventListener("change",()=>perform(async()=>{await refreshMembers();await readiness();await loadJobs();}));
  el("member-select").addEventListener("change",()=>perform(refreshGrants));
  el("grant-draft").addEventListener("change",controls);el("grant-select").addEventListener("change",controls);el("company-config").addEventListener("change",controls);
  el("customer-mobile-save").addEventListener("click",()=>perform(async()=>{
    if(!selectedCustomer?.enabled)return;
    const result=await rpc("set_customer_mobile",{customer:selectedCustomer.name,mobile_number:value("customer-detail-mobile").trim(),expected_modified:selectedCustomer.modified,confirmation:"SAVE_CUSTOMER_MOBILE"},true);
    if(!result.saved)throw Error(result.reason||"Mobile save unconfirmed.");
    selectedCustomer={...selectedCustomer,mobile_number:result.mobile_number,modified:result.modified};
    el("customer-mobile-status").textContent="Mobile saved. Existing call approvals are not changed.";
  }));
  el("customer-create").addEventListener("click",()=>perform(async()=>{
    const row=await rpc("create_customer",{customer_name:value("customer-name"),customer_code:value("customer-code"),mobile_number:value("customer-mobile").trim()},true);
    el("customer-name").value="";el("customer-code").value="";el("customer-search").value="";el("customer-filter").value="All";directoryStart=0;await backToList();el("customer-status").textContent="Customer registered.";
  }));
  el("company-bind").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Confirm this customer owns the existing configuration and all its associated data. Binding is permanent."))return;
    const row=await rpc("bind_company",{customer:value("customer-select"),configuration:value("company-config"),company_name:value("company-name"),confirmation:"CONFIRM_EXISTING_COMPANY_OWNERSHIP"},true);
    await refreshCompanies(row.name);el("customer-status").textContent="Company bound.";
  }));
  el("member-add").addEventListener("click",()=>perform(async()=>{
    const row=await rpc("add_member",{company_scope:value("company-select"),member:value("member-user").trim()},true);
    await refreshMembers(row.name);await readiness();el("customer-status").textContent="Membership saved; portal still blocked.";
  }));
  el("member-revoke").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Revoke this membership and all document grants?"))return;
    const membership=value("member-select");await rpc("revoke_member",{membership},true);await refreshMembers(membership);await readiness();
  }));
  el("grant-create").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Confirm this exact original can be shared with this user."))return;
    await rpc("grant_document",{membership:value("member-select"),draft:value("grant-draft"),confirmation:"EXPLICIT_CUSTOMER_DOCUMENT_SHARE"},true);await refreshGrants();await readiness();el("customer-status").textContent="Grant saved; customer access remains blocked.";
  }));
  el("grant-revoke").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Revoke this document grant?"))return;
    await rpc("revoke_document",{grant:value("grant-select")},true);await refreshGrants();await readiness();
  }));
  async function loadPortalFolders(selected=""){
    const rows=await rpc("folders",{membership:value("member-select")},false,portalBase);
    options("portal-folder-select",rows,r=>r.folder_name+" · "+(r.portal_category||"General")+(r.enabled?"":" · Disabled"),selected);
    fillFolderEditor();
    el("portal-folder-status").textContent=rows.length+" folders for selected member.";
  }
  el("portal-folder-load").addEventListener("click",()=>perform(()=>loadPortalFolders()));
  el("portal-folder-save").addEventListener("click",()=>perform(async()=>{
    const row=await rpc("save_folder",{membership:value("member-select"),folder_name:value("portal-folder-name"),category:value("portal-folder-category"),allow_upload:el("portal-folder-upload").checked,enabled:el("portal-folder-enabled").checked},true,portalBase);
    await loadPortalFolders(row.name);
  }));
  el("portal-folder-place").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Move this existing document grant into the selected member folder?"))return;
    await rpc("place_grant",{grant:value("grant-select"),folder:value("portal-folder-select")},true,portalBase);
    el("portal-folder-status").textContent="Grant placement saved.";
  }));
  function resetPortalActivity(){
    requestStart=monitorStart=auditStart=0;requestNext=monitorNext=auditNext=null;
    el("portal-audit-rows").replaceChildren();el("portal-report-rows").replaceChildren();el("portal-audit-status").textContent="";el("portal-report-status").textContent="";el("portal-reminder-text").value="";el("portal-reminder").hidden=true;el("portal-request-due").value="";
    for(const id of ["portal-request-rows","portal-monitor-rows"])el(id).replaceChildren();
    el("portal-request-title").value="";
    el("portal-request-status").textContent="Select a member and load requests.";el("portal-monitor-status").textContent="Select a member and load submissions.";
    el("portal-monitor-filter").value="All";
  }
  function cell(tr,value){const td=document.createElement("td");td.textContent=value??"";tr.append(td);return td;}
  async function loadRequests(start=0){
    const host=el("portal-request-rows");host.replaceChildren();requestNext=null;requestStart=start;
    const membership=value("member-select");if(!membership)return;
    const data=await rpc("requests",{membership,start},false,portalBase);
    for(const row of data.items){
      const tr=document.createElement("tr");for(const v of [row.title,row.overdue?"Overdue":row.status,row.due_date||"—",row.requested_at,row.closed_at])cell(tr,v);
      const td=cell(tr,"");if(row.status==="Open")for(const state of ["Completed","Cancelled"]){
        const button=document.createElement("button");button.type="button";button.textContent=state==="Completed"?"Complete":"Cancel";
        button.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Mark this request "+state.toLowerCase()+"? This does not change any submission or screening state."))return;
          await rpc("close_request",{membership,request:row.name,status:state,confirmation:"CLOSE_PORTAL_DOCUMENT_REQUEST"},true,portalBase);await loadRequests(requestStart);
        }));td.append(button);
      }
      if(row.status==="Open"){
        const due=document.createElement("input");due.type="date";due.value=row.due_date||"";due.setAttribute("aria-label","Due date for "+row.title);td.append(due);
        const save=document.createElement("button");save.type="button";save.textContent="Save due date";save.addEventListener("click",()=>perform(async()=>{await rpc("set_due_date",{membership,request:row.name,due_date:due.value,confirmation:"UPDATE_PORTAL_REQUEST_DUE_DATE"},true,portalBase);await loadRequests(requestStart);}));td.append(save);
        for(const channel of ["Email","WhatsApp"]){const b=document.createElement("button");b.type="button";b.textContent=channel+" draft";b.addEventListener("click",()=>perform(async()=>{
          const data=await rpc("prepare_reminder",{membership,request:row.name,channel,confirmation:"PREPARE_PORTAL_REMINDER_ONLY"},true,portalBase);
          el("portal-reminder-text").value=(channel==="Email"?"Subject: "+data.subject+"\n\n":"")+data.body;el("portal-reminder").hidden=false;
        }));td.append(b);}
      }host.append(tr);
    }
    requestNext=data.next;el("portal-request-status").textContent=data.items.length?"Page "+(Math.floor(start/25)+1)+" · "+data.items.length+" requests":"No requests on this page.";
  }
  async function loadMonitor(start=0){
    const host=el("portal-monitor-rows");host.replaceChildren();monitorNext=null;monitorStart=start;
    const membership=value("member-select");if(!membership)return;
    const data=await rpc("monitor_submissions",{membership,start,status:value("portal-monitor-filter")},false,portalBase);
    for(const row of data.items){const tr=document.createElement("tr");for(const v of [row.filename,row.status,Math.ceil(row.size/1024)+" KiB",row.submitted_at,row.finished_at])cell(tr,v);host.append(tr);}
    monitorNext=data.next;el("portal-monitor-status").textContent=Object.entries(data.counts).map(([k,v])=>k+": "+v).join(" · ")+" | Page "+(Math.floor(start/25)+1);
  }
  function fillFolderEditor(){
    const option=el("portal-folder-select").selectedOptions[0];if(!option?.dataset.listFields){el("portal-folder-name").value="";el("portal-folder-category").value="";el("portal-folder-enabled").checked=true;el("portal-folder-upload").checked=false;return;}
    const row=JSON.parse(option.dataset.listFields);
    el("portal-folder-name").value=row.folder_name||"";el("portal-folder-category").value=row.portal_category||"General";
    el("portal-folder-enabled").checked=row.enabled==="Active";el("portal-folder-upload").checked=Number(row.allow_upload)===1;
  }
  el("portal-folder-select").addEventListener("change",()=>{fillFolderEditor();controls();});
  async function loadBranding(){
    const data=await rpc("branding_settings",{customer:value("customer-select")},false,portalBase);
    el("portal-brand-title").value=data.title;el("portal-brand-welcome").value=data.welcome;el("portal-brand-accent").value=data.accent;
  }
  el("portal-brand-load").addEventListener("click",()=>perform(loadBranding));
  el("portal-brand-save").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Save branding for this customer only?"))return;
    await rpc("save_branding",{customer:value("customer-select"),title:value("portal-brand-title"),welcome:value("portal-brand-welcome"),accent:value("portal-brand-accent"),confirmation:"SAVE_CUSTOMER_PORTAL_BRANDING"},true,portalBase);
    await loadBranding();el("portal-brand-status").textContent="Customer branding saved.";
  }));
  el("portal-onboard-load").addEventListener("click",()=>perform(async()=>{
    const host=el("portal-onboard-steps");host.replaceChildren();
    const data=await rpc("onboarding",{membership:value("member-select")},false,portalBase);
    for(const step of data.steps){const li=document.createElement("li");li.textContent=(step.ready?"Configured: ":"Pending: ")+step.label;host.append(li);}
  }));
  el("portal-welcome-draft").addEventListener("click",()=>perform(async()=>{
    const data=await rpc("welcome_invitation",{membership:value("member-select")},false,portalBase);
    el("portal-welcome-copy").value="Subject: "+data.subject+"\n\n"+data.body;el("portal-welcome-copy").hidden=false;
  }));
  el("portal-request-load").addEventListener("click",()=>perform(()=>loadRequests()));
  el("portal-request-prev").addEventListener("click",()=>perform(()=>loadRequests(Math.max(0,requestStart-25))));
  el("portal-request-next").addEventListener("click",()=>{if(requestNext!==null)perform(()=>loadRequests(requestNext));});
  el("portal-request-create").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Assign this document request to the selected member and folder?"))return;
    const result=await rpc("create_request",{membership:value("member-select"),folder:value("portal-folder-select"),title:value("portal-request-title"),due_date:value("portal-request-due"),confirmation:"ASSIGN_PORTAL_DOCUMENT_REQUEST"},true,portalBase);
    el("portal-request-title").value="";el("portal-request-due").value="";await loadRequests();el("portal-request-status").textContent=result.duplicate?"Request already exists · "+result.status:"Document request assigned.";
  }));
  el("portal-monitor-load").addEventListener("click",()=>perform(()=>loadMonitor()));
  el("portal-monitor-filter").addEventListener("change",()=>perform(()=>loadMonitor()));
  el("portal-monitor-prev").addEventListener("click",()=>perform(()=>loadMonitor(Math.max(0,monitorStart-25))));
  el("portal-monitor-next").addEventListener("click",()=>{if(monitorNext!==null)perform(()=>loadMonitor(monitorNext));});
  async function loadAudit(start=0){
    const host=el("portal-audit-rows");host.replaceChildren();auditStart=start;auditNext=null;
    const data=await rpc("audit",{membership:value("member-select"),start},false,portalBase);
    for(const row of data.items){const tr=document.createElement("tr");for(const v of [row.action,row.request.slice(0,12),row.detail,row.actor,row.at])cell(tr,v);host.append(tr);}
    auditNext=data.next;el("portal-audit-status").textContent="Page "+(Math.floor(start/25)+1)+" · "+data.items.length+" events";
  }
  el("portal-audit-load").addEventListener("click",()=>perform(()=>loadAudit()));
  el("portal-audit-prev").addEventListener("click",()=>perform(()=>loadAudit(Math.max(0,auditStart-25))));
  el("portal-audit-next").addEventListener("click",()=>{if(auditNext!==null)perform(()=>loadAudit(auditNext));});
  const reportArgs=()=>({customer:value("customer-select"),company_scope:value("company-select"),status:value("portal-monitor-filter")});
  el("portal-report-load").addEventListener("click",()=>perform(async()=>{
    const host=el("portal-report-rows");host.replaceChildren();
    const data=await rpc("submission_report",{...reportArgs(),format:"preview"},false,portalBase);
    for(const row of data.items){const tr=document.createElement("tr");for(const v of row)cell(tr,v);host.append(tr);}
    el("portal-report-status").textContent=data.customer+" · "+data.company+" · "+data.count+(data.limited?"+":"")+" records (first 25 shown)";
  }));
  for(const format of ["csv","xlsx"])el("portal-report-"+format).addEventListener("click",()=>perform(async()=>{
    const url=portalBase+"submission_report?"+new URLSearchParams({...reportArgs(),format});
    const response=await window.ConnectUI.request(url,{credentials:"same-origin",cache:"no-store",redirect:"error"});
    if(!response.ok||!(response.headers.get("Content-Disposition")||"").includes("attachment"))throw Error("Export unavailable. Check access or narrow status filter.");
    const blob=await response.blob();const href=URL.createObjectURL(blob);const a=document.createElement("a");a.href=href;a.download="portal-submissions."+format;a.click();setTimeout(()=>URL.revokeObjectURL(href),1000);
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
  perform(async()=>{options("company-config",await rpc("list_configurations",{},false,"/api/method/abenext_connect.finance.setup_api."),r=>r.business_name+" · "+r.company_hint);await loadDirectory();});
})();
