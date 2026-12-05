(() => {
  "use strict";
  const app=document.getElementById("sf-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.files.sharefile_api.";
  const sync="/api/method/abenext_connect.files.sharefile_sync_api.";
  const auto="/api/method/abenext_connect.files.scheduled_export.";
  const imports="/api/method/abenext_connect.files.sharefile_import_api.";
  let busy=false,current=null;
  const authorizationSuccess="ShareFile authorization successful.";
  const authorizationNext=authorizationSuccess+" Please verify a folder to continue.";
  const oauthErrors={
    signature:"ShareFile callback verification failed. Check the saved Client Secret and reconnect.",
    account:"ShareFile returned a different account. Confirm the saved subdomain and select the matching account.",
    exchange:"ShareFile token exchange failed. Verify the Client ID and Client Secret, then reconnect.",
    token:"ShareFile returned an unexpected token response. Contact your administrator before retrying."
  };
  const callbackUrl=new URL(window.location.href);
  const errorCode=callbackUrl.searchParams.get("oauth_error");
  const oauthError=Object.prototype.hasOwnProperty.call(oauthErrors,errorCode)?oauthErrors[errorCode]:"";
  if(callbackUrl.searchParams.has("oauth_error")){
    callbackUrl.searchParams.delete("oauth_error");
    window.history.replaceState(null,"",callbackUrl.pathname+callbackUrl.search+callbackUrl.hash);
  }
  let listed=false,imported=false,phase=-1,failed=-1;
  const timeline=window.ConnectServiceProgress.create(app,[
    ["Save credentials","Save the ShareFile application settings."],
    ["Connect ShareFile","Authorize access through ShareFile."],
    ["Verify folder","Verify the exact customer folder."],
    ["Read files","List files in the verified folder."],
    ["Import document","Save an authorized original locally."]
  ]);
  function progress(){
    const states=[current?.has_secret?"done":"pending",current?.connected?"done":"pending",current?.connected&&current?.folder_id?"done":"pending",listed?"done":"pending",imported?"done":"pending"];
    if(phase>=0)states[phase]="running";
    else if(failed>=0)states[failed]="error";
    timeline(states,[null,current?.connected?authorizationSuccess:null,current?.connected&&current?.folder_id?current.folder_name||"Folder verified":null,null,imported?"Private import returned by server.":null]);
  }
  const actionStages={"sf-save":0,"sf-connect":1,"sf-map":2,"sf-preview":3,"sf-import":4,"sf-history":4};

  // Only display known safe import errors; never expose raw provider responses,
  // server tracebacks, tokens, or storage redirect URLs.
  const importErrors={
    "ShareFile download diagnostic is not enabled by the server operator.":"Document import is disabled on the server. Ask your administrator to enable the approved ShareFile download configuration.",
    "Only ordinary ShareFile files are supported":"Select a document, not a folder or other ShareFile item.",
    "Only PDF, PNG and JPEG files supported":"Select a PDF, PNG or JPEG document.",
    "File exceeds 5 MiB diagnostic limit":"The selected document exceeds the 5 MiB import limit or is empty.",
    "Invalid ShareFile item ID":"Select a valid ShareFile document from Read files.",
    "File identity mismatch":"The selected item could not be verified. Refresh Read files.",
    "Unavailable or quarantined file":"The selected file is unavailable or quarantined.",
    "File is outside the mapped folder":"The selected document is outside the verified folder.",
    "Choose a current file from the mapped folder preview":"Refresh Read files and choose a current document in the verified folder.",
    "Operator must approve ShareFile storage hosts":"The server administrator must approve the exact ShareFile storage hosts.",
    "ShareFile download failed; verify approved storage host and file access":"Download failed. Ask your administrator to check approved storage hosts and file access.",
    "Connect the current configuration first":"Reconnect ShareFile before importing.",
    "ShareFile mapping changed.":"The folder mapping changed. Verify the folder again.",
    "Remote file changed during download":"The remote file changed. Refresh Read files and retry.",
    "ShareFile request failed or response was invalid":"ShareFile could not verify the selected file. Check its permissions and retry."
  };
  async function importFailure(response){
    try{
      const body=await response.json(),messages=[];
      if(typeof body.message==="string")messages.push(body.message);
      if(typeof body._server_messages==="string"){
        const entries=JSON.parse(body._server_messages);
        if(Array.isArray(entries))for(const entry of entries){
          try{const value=typeof entry==="string"?JSON.parse(entry):entry;if(typeof value?.message==="string")messages.push(value.message);}catch(e){}
        }
      }
      for(const message of messages){
        if(Object.prototype.hasOwnProperty.call(importErrors,message))return importErrors[message];
      }
    }catch(e){}
    return "Document import failed. Check the server import configuration, file type, size and folder access.";
  }
  function selectionIssue(row){
    const type=String(row.type||"").toLowerCase().split(".").pop();
    if(type==="folder")return "Folder — verify this folder before selecting its documents.";
    if(type!=="file"&&type!=="unknown"&&type!=="")return "Unsupported ShareFile item";
    if(!/\.(pdf|png|jpe?g)$/i.test(row.name||""))return "Only PDF, PNG and JPEG";
    if(typeof row.size==="number"&&(row.size<=0||row.size>5*1024*1024))return "Empty file or exceeds 5 MiB";
    return "";
  }
  let previewRows=new Map();
  function selectedIssue(){
    const id=el("sf-import-id").value.trim(),row=previewRows.get(id);
    return row?selectionIssue(row):"";
  }
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const response=await window.ConnectUI.request(url,opts);if(!response.ok)throw Error(endpoint===imports&&method==="import_file"?await importFailure(response):"Request failed. Check authorization, configuration and folder access.");
    const body=await response.json();if(!("message" in body))throw Error("Unexpected response.");return body.message;
  }
  function controls(){
    for(const id of ["sf-company","sf-account","sf-client","sf-secret","sf-consent","sf-folder","sf-import-id"])el(id).disabled=busy;
    const selected=Boolean(el("sf-company").value);
    el("sf-save").disabled=busy||!selected||!el("sf-consent").checked||!el("sf-account").value||!el("sf-client").value||!el("sf-secret").value;
    el("sf-connect").disabled=busy||!current?.has_secret;
    el("sf-disconnect").disabled=busy||!current?.has_secret;
    el("sf-map").disabled=busy||!current?.connected||!el("sf-folder").value;
    el("sf-preview").disabled=busy||!current?.connected||!current?.folder_id;
    el("sf-import").disabled=busy||!current?.connected||!current?.folder_id||!el("sf-import-id").value.trim()||!!selectedIssue();
    el("sf-history").disabled=busy||!current?.connected||!current?.folder_id;
    const blocked=busy||!current?.connected||!current?.folder_id;
    for(const id of ["sf-upload-refresh","sf-upload-draft","sf-upload-history","sf-sync-direction","sf-sync-frequency","sf-sync-requested","sf-sync-load","sf-sync-save"])el(id).disabled=blocked;
    el("sf-upload-prepare").disabled=blocked||!el("sf-upload-draft").value;
  }
  async function perform(fn){if(busy)return;busy=true;failed=-1;phase=actionStages[document.activeElement?.id]??-1;progress();const finish=window.ConnectUI.begin();controls();try{await fn();}catch(e){failed=phase;window.ConnectUI.notify(e.message);el("sf-status").textContent=e.message;}finally{phase=-1;progress();finish();busy=false;controls();}}
  function show(data){
    current=data;listed=false;imported=false;previewRows.clear();progress();
    const option=el("sf-company").selectedOptions[0];
    if(option?.value&&data.configuration===option.value&&option.dataset.listFields){
      try{
        const fields=JSON.parse(option.dataset.listFields);
        fields.subdomain=data.subdomain||"";
        fields.connection_status=data.connected?"Authorized":!data.has_secret?"Not configured":data.status==="Business configuration changed; reconnect"?"Reconnect required":"Authorization required";
        fields.folder_name=data.connected?data.folder_name||"":"";
        fields.sharefile_modified=data.modified||"";
        option.dataset.listFields=JSON.stringify(fields);
      }catch(e){}
    }el("sf-account").value=data.subdomain||"";el("sf-client").value=data.client_id||"";
    el("sf-secret").value="";el("sf-consent").checked=false;el("sf-callback").value=data.redirect_uri||"";
    el("sf-folder").value=data.folder_id||"";el("sf-mapping").textContent=data.folder_name?"Mapped: "+data.folder_name+" · "+data.folder_id:"No verified folder";
    el("sf-status").textContent=data.connected&&data.status==="Authorized; map a folder"?authorizationNext:data.status||"Select business";el("sf-results").replaceChildren();el("sf-import-results").replaceChildren();el("sf-import-id").value="";el("sf-upload-draft").replaceChildren(new Option("Select original",""));el("sf-upload-results").replaceChildren();el("sf-sync-status").textContent="Not activated.";el("sf-sync-requested").checked=false;el("sf-sync-frequency").value="Manual";el("sf-sync-direction").value="Two-way";
  }
  async function load(){const configuration=el("sf-company").value;show(configuration?await rpc("status",{configuration}):{});if(current?.connected&&current?.folder_id){try{showImports(await rpc("history",{configuration},false,imports));}catch(e){el("sf-import-results").textContent="Import history unavailable; refresh history to check.";}}}
  el("sf-company").addEventListener("change",()=>perform(load));
  for(const id of ["sf-account","sf-client","sf-secret","sf-consent","sf-folder","sf-import-id"])el(id).addEventListener("input",controls);
  el("sf-save").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Replace ShareFile configuration and existing local tokens?"))return;
    const secret=el("sf-secret").value;el("sf-secret").value="";
    show(await rpc("configure",{configuration:el("sf-company").value,subdomain:el("sf-account").value,client_id:el("sf-client").value,client_secret:secret,confirmation:"SHAREFILE_READ_TEST"},true));
  }));
  el("sf-connect").addEventListener("click",()=>perform(async()=>{
    const data=await rpc("connect",{configuration:el("sf-company").value},true);
    const url=new URL(data.authorize_url);if(url.origin!=="https://secure.sharefile.com"||url.pathname!=="/oauth/authorize")throw Error("Unexpected authorization URL.");
    try{sessionStorage.setItem("abenext-sharefile-oauth-company",el("sf-company").value);}catch(e){}
    window.location.assign(url.href);
  }));
  el("sf-disconnect").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Remove local ShareFile access tokens? External files remain unchanged."))return;
    await rpc("disconnect",{configuration:el("sf-company").value},true);await load();
  }));
  el("sf-map").addEventListener("click",()=>perform(async()=>show(await rpc("map_folder",{configuration:el("sf-company").value,folder_id:el("sf-folder").value.trim()},true))));
  el("sf-preview").addEventListener("click",()=>perform(async()=>{
    const data=await rpc("preview_folder",{configuration:el("sf-company").value},true);
    previewRows=new Map(data.items.map(row=>[row.id,row]));
    el("sf-import-id").value="";
    const wrap=document.createElement("div"),table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
    wrap.className="accounting-table-wrap";table.className="accounting-table connect-record-table";
    for(const title of ["Name","Type","Action"]){const th=document.createElement("th");th.textContent=title;header.append(th);}head.append(header);table.append(head,body);
    for(const row of data.items){
      const tr=document.createElement("tr");
      for(const value of [row.name,row.type]){const td=document.createElement("td");td.textContent=value;tr.append(td);}
      const action=document.createElement("td"),b=document.createElement("button");b.type="button";
      const issue=selectionIssue(row),isFolder=String(row.type||"").toLowerCase().split(".").pop()==="folder";
      if(isFolder){
        b.textContent="Choose folder";
        b.title="Enter this folder ID for separate verification";
        b.addEventListener("click",()=>{if(!busy){el("sf-folder").value=row.id;el("sf-import-id").value="";el("sf-status").textContent="Folder selected. Click Verify folder before reading its documents.";controls();window.ConnectServiceProgress.reveal(app,"sf-folder");el("sf-folder").focus();}});
        action.append(b);
      }else if(issue){
        const reason=document.createElement("span");reason.textContent=issue;action.append(reason);
      }else{
        b.textContent="Select file";
        b.addEventListener("click",()=>{if(!busy){el("sf-import-id").value=row.id;el("sf-status").textContent="Selected document: "+row.name;for(const line of body.children)line.classList.remove("is-selected");tr.classList.add("is-selected");controls();window.ConnectServiceProgress.reveal(app,"sf-import-id");el("sf-import-id").focus();}});
        action.append(b);
      }
      tr.append(action);body.append(tr);
    }
    wrap.append(table);
    const p=document.createElement("p");p.textContent=data.items.length+" files and folders listed"+(data.more?"; additional items may exist.":".");
    el("sf-results").replaceChildren(p,wrap);listed=true;progress();
  }));
  function showImports(rows){
    const box=el("sf-import-results");box.replaceChildren();imported=rows.length>0;progress();
    if(!rows.length){box.textContent="No imports in current mapping.";return;}
    for(const row of rows){const p=document.createElement("p"),a=document.createElement("a");p.textContent=row.filename+" · "+row.status+" · "+row.size+" bytes · ";a.href="/connect-document-review";a.textContent="Open accounting workspace";p.append(a);box.append(p);}
  }
  el("sf-import").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Import this authorized trusted file into private local test storage? No remote changes."))return;
    const issue=selectedIssue();if(issue)throw Error(issue);
    const row=await rpc("import_file",{configuration:el("sf-company").value,remote_id:el("sf-import-id").value.trim(),confirmation:"AUTHORIZED_SHAREFILE_IMPORT"},true,imports);showImports([row]);
    window.ConnectUI.notify("ShareFile document imported successfully.","success");
  }));
  el("sf-history").addEventListener("click",()=>perform(async()=>showImports(await rpc("history",{configuration:el("sf-company").value},false,imports))));
  const cfg=()=>el("sf-company").value;
  function showUploads(rows){
    const box=el("sf-upload-results");box.replaceChildren();
    if(!rows.length){box.textContent="No prepared uploads.";return;}
    for(const row of rows){const p=document.createElement("p");p.textContent=row.filename+" · "+row.journal_state+" · "+row.size+" bytes"+(row.auto_state?" · "+row.auto_state:"")+(row.remote_id?" · Remote ID: "+row.remote_id:"");
      if(row.journal_state==="Pending"&&(!row.auto_state||row.auto_state==="Cancelled")){const b=document.createElement("button");b.textContent="Schedule one test upload";b.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Schedule one approved test-folder upload under current export policy? Activation remains gated."))return;await rpc("request",{plan:row.name,confirmation:"SCHEDULE_ONE_APPROVED_TEST_UPLOAD"},true,auto);showUploads(await rpc("upload_history",{configuration:cfg()},false,sync));}));p.append(" ",b);}
      if(row.journal_state==="Pending"&&(!row.auto_state||row.auto_state==="Cancelled")){
        const ref=document.createElement("button");ref.textContent="Get owner approval reference";ref.addEventListener("click",()=>perform(async()=>{const result=await rpc("production_approval_reference",{plan:row.name},true,sync);el("sf-status").textContent="Owner approval reference: "+result.approval_reference;}));p.append(" ",ref);
        const upload=document.createElement("button");upload.textContent="Upload approved live file";upload.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Upload "+row.filename+" to the selected live folder without overwrite?"))return;await rpc("dispatch_production_upload",{plan:row.name,confirmation:"AUTHORIZE_ONE_REAL_SHAREFILE_UPLOAD"},true,sync);showUploads(await rpc("upload_history",{configuration:cfg()},false,sync));}));p.append(" ",upload);
      }
      if(row.auto_state==="Requested"){const b=document.createElement("button");b.textContent="Cancel schedule";b.addEventListener("click",()=>perform(async()=>{await rpc("cancel",{plan:row.name},true,auto);showUploads(await rpc("upload_history",{configuration:cfg()},false,sync));}));p.append(" ",b);}box.append(p);}
  }
  el("sf-upload-draft").addEventListener("change",controls);
  el("sf-upload-refresh").addEventListener("click",()=>perform(async()=>{
    const rows=await rpc("approved_originals",{configuration:cfg()},false,sync);
    el("sf-upload-draft").replaceChildren(new Option("Select original",""),...rows.map(r=>new Option(r.original_name,r.name)));
  }));
  el("sf-upload-prepare").addEventListener("click",()=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Prepare this approved original for future upload? No remote write."))return;
    showUploads([await rpc("prepare_upload",{configuration:cfg(),draft:el("sf-upload-draft").value,confirmation:"PREPARE_SHAREFILE_UPLOAD_ONLY"},true,sync)]);
  }));
  el("sf-upload-history").addEventListener("click",()=>perform(async()=>showUploads(await rpc("upload_history",{configuration:cfg()},false,sync))));
  function showSettings(data){
    el("sf-sync-direction").value=data.direction;el("sf-sync-frequency").value=data.frequency;el("sf-sync-requested").checked=data.requested;
    el("sf-sync-status").textContent=data.status+". "+data.blockers.join(" ");
  }
  el("sf-sync-load").addEventListener("click",()=>perform(async()=>showSettings(await rpc("sync_settings",{configuration:cfg()},false,sync))));
  el("sf-sync-save").addEventListener("click",()=>perform(async()=>showSettings(await rpc("save_sync_settings",{configuration:cfg(),direction:el("sf-sync-direction").value,frequency:el("sf-sync-frequency").value,requested:el("sf-sync-requested").checked},true,sync))));
  perform(async()=>{
    const rows=await rpc("list_businesses");
    el("sf-company").replaceChildren(new Option("Select business",""),...rows.map(r=>{
      const option=new Option(r.business_name+" · "+r.company_hint,r.name);
      option.dataset.listFields=JSON.stringify({business_name:r.business_name,company_hint:r.company_hint,provider:r.provider,subdomain:r.subdomain,connection_status:r.connection_status,folder_name:r.folder_name,sharefile_modified:r.sharefile_modified});
      return option;
    }));
    let selected="";
    try{selected=sessionStorage.getItem("abenext-sharefile-oauth-company")||"";sessionStorage.removeItem("abenext-sharefile-oauth-company");}catch(e){}
    if(rows.some(r=>r.name===selected)){el("sf-company").value=selected;await load();}
    if(oauthError){failed=1;el("sf-status").textContent=oauthError;window.ConnectUI.notify(oauthError);}
    else if(selected&&current?.configuration===selected&&current?.connected&&current.status==="Authorized; map a folder"){
      window.ConnectUI.notify(authorizationNext,"success");
    }
  });
})();
