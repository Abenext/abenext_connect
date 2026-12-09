(() => {
  "use strict";
  const app=document.getElementById("sf-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.files.sharefile_api.";
  const sync="/api/method/abenext_connect.files.sharefile_sync_api.";
  const imports="/api/method/abenext_connect.files.sharefile_import_api.";
  const auto="/api/method/abenext_connect.files.scheduled_export.";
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
  let listed=false,phase=-1,failed=-1;
  const timeline=window.ConnectServiceProgress.create(app,[
    ["Save credentials","Save the ShareFile application settings."],
    ["Connect ShareFile","Authorize access through ShareFile."],
    ["Verify folder","Verify the exact customer folder."],
    ["Read files","View and download files in the verified folder."]
  ]);
  function progress(){
    const states=[current?.has_secret?"done":"pending",current?.connected?"done":"pending",current?.connected&&current?.folder_id?"done":"pending",listed?"done":"pending"];
    if(phase>=0)states[phase]="running";
    else if(failed>=0)states[failed]="error";
    timeline(states,[null,current?.connected?authorizationSuccess:null,current?.connected&&current?.folder_id?current.folder_name||"Folder verified":null,null]);
  }
  const actionStages={"sf-save":0,"sf-connect":1,"sf-map":2,"sf-preview":3};

  // Only display known safe import errors; never expose raw provider responses,
  // server tracebacks, tokens, or storage redirect URLs.
  const fileErrors={
    "ShareFile download diagnostic is not enabled by the server operator.":"Import is disabled until the administrator enables approved ShareFile downloads.",
    "Sync scope changed. Preview again.":"The customer or folder mapping changed. Run Sync Now again.",
    "Current customer/company mapping and authorized ShareFile folder required.":"Assign this company to its customer and verify the ShareFile folder first.",
    "Remote name conflict; review required":"A same-name remote file requires manual review.",
    "Invalid folder selection path":"Return to the top-level folders and choose a valid folder.",
    "Select a folder from the current folder listing":"Refresh the folder list before selecting.",
    "Folder selection changed":"The folder hierarchy changed. Refresh folders.",
    "Folder changed during import":"The folder changed. Refresh files and retry.",
    "Version identity conflict.":"Version conflict. Existing original was retained; review import history.",
    "Version identity conflict; prior local copy retained.":"Remote version identity changed. The prior local copy was retained.",
    "Document is in the recycle bin. Restore it first.":"This original already exists in the Documents recycle bin. Restore it first.",
    "ShareFile browser download is disabled by the server operator.":"View and download are disabled on this server. The administrator must enable approved ShareFile downloads.",
    "Folder is outside the verified folder":"This folder is outside the verified folder.",
    "Invalid folder navigation":"Invalid folder path. Return to the verified folder.",
    "Filename and document signature do not match":"The file content does not match its extension.",
    "Only ordinary ShareFile files are supported":"Select a document, not a folder or other ShareFile item.",
    "Only PDF, PNG and JPEG files supported":"Select a PDF, PNG or JPEG document.",
    "File exceeds 5 MiB diagnostic limit":"The selected document exceeds the 5 MiB download limit or is empty.",
    "Invalid ShareFile item ID":"Select a valid ShareFile document from Read files.",
    "File identity mismatch":"The selected item could not be verified. Refresh Read files.",
    "Unavailable or quarantined file":"The selected file is unavailable or quarantined.",
    "File is outside the mapped folder":"The selected document is outside the verified folder.",
    "Choose a current file from the mapped folder preview":"Refresh Read files and choose a current document in the verified folder.",
    "Operator must approve ShareFile storage hosts":"The server administrator must approve the exact ShareFile storage hosts.",
    "ShareFile download failed; verify approved storage host and file access":"Download failed. Ask your administrator to check approved storage hosts and file access.",
    "Connect the current configuration first":"Reconnect ShareFile before viewing or downloading.",
    "ShareFile mapping changed.":"The folder mapping changed. Verify the folder again.",
    "Remote file changed during download":"The remote file changed. Refresh Read files and retry.",
    "ShareFile request failed or response was invalid":"ShareFile could not verify the selected file. Check its permissions and retry."
  };
  async function fileFailure(response){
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
        if(Object.prototype.hasOwnProperty.call(fileErrors,message))return fileErrors[message];
      }
    }catch(e){}
    return "ShareFile file action failed. Check the verified folder, server download settings and file access.";
  }
  let folderPath=[], previewUrl=null, mappingPath=[], mappingData=null, syncPreview=null;
  const itemType=row=>String(row.type||"").toLowerCase().split(".").pop();
  function clearPreview(){
    if(previewUrl){URL.revokeObjectURL(previewUrl);previewUrl=null;}
    el("sf-document-preview")?.replaceChildren();
    if(el("sf-document-preview"))el("sf-document-preview").hidden=true;
  }
  function canDownload(row){
    return itemType(row)==="file"&&(typeof row.size!=="number"||(row.size>0&&row.size<=5*1024*1024));
  }
  function canView(row){return canDownload(row)&&/\.(pdf|png|jpe?g)$/i.test(row.name||"");}
  function documentLink(name,configuration,label="Open document"){
    const link=document.createElement("a");link.href="/connect-document-review#"+new URLSearchParams({document:name,configuration}).toString();link.textContent=label;return link;
  }
  function transferStage(title,detail,done=false,error=false){
    const panel=el("sf-transfer-panel"),bar=el("sf-transfer-progress");panel.hidden=false;
    el("sf-transfer-title").textContent=title;el("sf-transfer-detail").textContent=detail;
    if(done)bar.value=1;else bar.removeAttribute("value");bar.hidden=error;
    panel.dataset.state=error?"error":done?"complete":"running";
  }
  async function withTransfer(title,fn){
    transferStage(title,"Verifying company, folder and file; server transfer in progress…");
    try{const result=await fn();transferStage(title,"Server operation completed.",true);return result;}
    catch(error){transferStage(title,error.message,false,true);throw error;}
  }
  function canImport(row){return canDownload(row)&&/\.(pdf|png|jpe?g|xlsx?|csv)$/i.test(row.name||"");}
  async function importDocument(row){
    if(!await window.ConnectUI.confirm("Import "+row.name+" into this company’s Documents for screened local OCR? No remote file will change."))return;
    const data=await withTransfer("Importing "+row.name,()=>rpc("import_file",{configuration:el("sf-company").value,remote_id:row.id,folder_path:folderPath.slice(),confirmation:"AUTHORIZED_SHAREFILE_IMPORT"},true,imports));
    const result=el("sf-import-status");result.replaceChildren();
    const text=document.createElement("span");text.textContent=(data.created?"Imported":"Existing document retained")+" · "+data.filename+" · OCR: "+data.ocr_status+". ";
    result.append(text,documentLink(data.draft,el("sf-company").value));
    window.ConnectUI.notify(data.created?"Document imported.":"Document already exists; no duplicate created.","success");
  }
  function makeButton(label,fn){
    const b=document.createElement("button");b.type="button";b.textContent=label;
    b.addEventListener("click",()=>perform(fn));return b;
  }
  async function fileAction(row,mode){
    const data=await withTransfer((mode==="download"?"Downloading ":"Opening ")+row.name,()=>rpc("browser_file",{configuration:el("sf-company").value,remote_id:row.id,folder_path:folderPath.slice(),mode},true));
    const bytes=Uint8Array.from(atob(data.content),c=>c.charCodeAt(0));
    if(mode==="download"){
      const url=URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}));
      const link=document.createElement("a");link.href=url;link.download=data.filename;link.hidden=true;
      document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
      transferStage("Download ready",data.filename+" · handed to browser.",true);
      window.ConnectUI.notify("Download sent to your browser.","success");return;
    }
    if(!["application/pdf","image/png","image/jpeg"].includes(data.mime))throw Error("This file type cannot be previewed.");
    clearPreview();
    previewUrl=URL.createObjectURL(new Blob([bytes],{type:data.mime}));
    const host=el("sf-document-preview"),head=document.createElement("div"),title=document.createElement("strong");
    head.className="connect-sf-preview-heading";title.textContent=data.filename;
    const close=document.createElement("button");close.type="button";close.textContent="Close preview";close.addEventListener("click",clearPreview);
    head.append(title,close);
    const viewer=document.createElement(data.mime==="application/pdf"?"iframe":"img");
    viewer.className="connect-sf-preview-content";viewer.src=previewUrl;
    if(viewer.tagName==="IFRAME"){viewer.title=data.filename;viewer.referrerPolicy="no-referrer";}
    else viewer.alt=data.filename;
    host.append(head,viewer);host.hidden=false;transferStage("Preview ready",data.filename,true);host.scrollIntoView({block:"nearest",behavior:"smooth"});
  }
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const response=await window.ConnectUI.request(url,opts);if(!response.ok)throw Error((method==="browser_file"||method==="preview_folder"||method==="import_file"||method==="mapping_folders"||method==="sync_preview"||method==="prepare_upload")?await fileFailure(response):"Request failed. Check authorization, configuration and folder access.");
    const body=await response.json();if(!("message" in body))throw Error("Unexpected response.");return body.message;
  }
  function controls(){
    for(const id of ["sf-company","sf-account","sf-client","sf-secret","sf-consent","sf-folder"])el(id).disabled=busy;
    const selected=Boolean(el("sf-company").value);
    el("sf-save").disabled=busy||!selected||!el("sf-consent").checked||!el("sf-account").value||!el("sf-client").value||!el("sf-secret").value;
    el("sf-connect").disabled=busy||!current?.has_secret;
    el("sf-disconnect").disabled=busy||!current?.has_secret;
    el("sf-map").disabled=busy||!current?.connected||!el("sf-folder").value;
    el("sf-folder-picker").disabled=busy||!current?.connected;
    el("sf-folder-search").disabled=busy;
    el("sf-folder-up").disabled=busy||!mappingPath.length;
    el("sf-folder-choose").disabled=busy||!mappingData?.trail.length;
    el("sf-folder-close").disabled=busy;
    el("sf-preview").disabled=busy||!current?.connected||!current?.folder_id;
    const blocked=busy||!current?.connected||!current?.folder_id;
    for(const id of ["sf-upload-refresh","sf-upload-draft","sf-upload-history","sf-sync-direction","sf-sync-frequency","sf-sync-requested","sf-sync-load","sf-sync-save"])el(id).disabled=blocked;
    el("sf-upload-prepare").disabled=blocked||!el("sf-upload-draft").value;
    el("sf-sync-now").disabled=blocked;
    el("sf-import-history").disabled=blocked;
    el("sf-sync-direction-manual").disabled=blocked;
    for(const button of el("sf-sync-preview-results").querySelectorAll("button"))button.disabled=busy||button.dataset.blocked==="1";
    el("sf-sync-batch").disabled=blocked||!syncPreview?.import_enabled||!syncPreview.incoming.some(row=>row.actionable);
  }
  async function perform(fn){if(busy)return;busy=true;failed=-1;phase=actionStages[document.activeElement?.id]??-1;progress();const finish=window.ConnectUI.begin();controls();try{await fn();}catch(e){failed=phase;window.ConnectUI.notify(e.message);el("sf-status").textContent=e.message;}finally{phase=-1;progress();finish();busy=false;controls();}}
  function show(data){
    current=data;listed=false;folderPath=[];el("sf-transfer-panel").hidden=true;el("sf-import-history-results").replaceChildren();syncPreview=null;el("sf-sync-preview-results").replaceChildren();el("sf-sync-run-status").textContent="";mappingPath=[];mappingData=null;el("sf-folder-browser").hidden=true;el("sf-folder-list").replaceChildren();el("sf-folder-search").value="";clearPreview();el("sf-import-status").replaceChildren();progress();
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
    el("sf-secret").value="";
    el("sf-secret").placeholder=data.has_secret?"••••••••"+(data.secret_suffix||""):"Enter client secret";
    el("sf-consent").checked=false;el("sf-callback").value=data.redirect_uri||"";
    el("sf-folder-selection").textContent="";el("sf-folder").value=data.folder_id||"";el("sf-mapping").textContent=data.folder_name?"Mapped: "+data.folder_name+" · "+data.folder_id:"No verified folder";
    el("sf-status").textContent=data.connected&&data.status==="Authorized; map a folder"?authorizationNext:data.status||"Select business";el("sf-results").replaceChildren();el("sf-upload-draft").replaceChildren(new Option("Select original",""));el("sf-upload-results").replaceChildren();el("sf-sync-status").textContent="Not activated.";el("sf-sync-requested").checked=false;el("sf-sync-frequency").value="Manual";el("sf-sync-direction").value="Two-way";
  }
  async function load(){const configuration=el("sf-company").value;show(configuration?await rpc("status",{configuration}):{});if(current?.connected&&current?.folder_id){try{showSettings(await rpc("sync_settings",{configuration},false,sync));}catch(e){el("sf-sync-status").textContent="Saved sync settings unavailable. Refresh before saving.";}}}
  el("sf-company").addEventListener("change",()=>perform(load));
  for(const id of ["sf-account","sf-client","sf-secret","sf-consent","sf-folder"])el(id).addEventListener("input",controls);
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
  async function loadMappingFolders(path){
    const data=await rpc("mapping_folders",{configuration:el("sf-company").value,folder_path:path},true);
    mappingPath=path.slice();mappingData=data;
    el("sf-folder-browser").hidden=false;
    el("sf-folder-search").value="";
    el("sf-folder-trail").textContent=["Top-level folders",...data.trail.map(row=>row.name)].join(" / ");
    renderMappingFolders();
  }
  function renderMappingFolders(){
    const host=el("sf-folder-list");host.replaceChildren();
    if(!mappingData)return;
    const query=el("sf-folder-search").value.trim().toLocaleLowerCase();
    const rows=mappingData.folders.filter(row=>row.name.toLocaleLowerCase().includes(query)).sort((a,b)=>a.name.localeCompare(b.name));
    for(const row of rows){
      const line=document.createElement("div");line.className="doc-actions";
      const button=makeButton(row.name,()=>loadMappingFolders([...mappingPath,row.id]));
      button.className="connect-record-name";line.append(itemIcon({type:"Folder",name:row.name}),button);
      const use=makeButton("Select",async()=>{el("sf-folder").value=row.id;el("sf-folder-browser").hidden=true;el("sf-folder-selection").textContent="Selected: "+row.name+" · Verify folder to save.";});
      line.append(use);host.append(line);
    }
    if(!rows.length){const empty=document.createElement("p");empty.textContent="No folders found.";host.append(empty);}
    el("sf-folder-list-status").textContent=rows.length+" folder(s)"+(mappingData.more?" · first 100 items only; use exact folder ID if not listed":"");
  }
  el("sf-folder-picker").addEventListener("click",()=>perform(()=>loadMappingFolders([])));
  el("sf-folder-search").addEventListener("input",renderMappingFolders);
  el("sf-folder-up").addEventListener("click",()=>perform(()=>loadMappingFolders(mappingPath.slice(0,-1))));
  el("sf-folder-choose").addEventListener("click",()=>{
    const selected=mappingData?.trail.at(-1);if(!selected||busy)return;
    el("sf-folder").value=selected.id;el("sf-folder-selection").textContent="Selected: "+selected.name+" · Verify folder to save.";el("sf-folder-browser").hidden=true;controls();
  });
  el("sf-folder-close").addEventListener("click",()=>{el("sf-folder-browser").hidden=true;});
  el("sf-map").addEventListener("click",()=>perform(async()=>{
    const company=el("sf-company").selectedOptions[0]?.textContent||"selected company";
    const folder=el("sf-folder").value.trim();
    if(!await window.ConnectUI.confirm("Verify and assign this exact ShareFile folder to "+company+"? Existing sync scope will change if the folder differs."))return;
    show(await rpc("map_folder",{configuration:el("sf-company").value,folder_id:folder},true));
    el("sf-folder-selection").textContent="";
  }));
  function itemIcon(row){
    const folder=itemType(row)==="folder";
    const ext=String(row.name||"").split(".").pop().toLowerCase();
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 32 32");svg.setAttribute("aria-hidden","true");svg.classList.add("connect-sf-item-icon");
    function shape(d,fill){const p=document.createElementNS(svg.namespaceURI,"path");p.setAttribute("d",d);p.setAttribute("fill",fill);svg.append(p);}
    if(folder){
      shape("M2 6Q2 3 5 3H13L17 7H27Q30 7 30 10V26H2Z","#b88c29");
      shape("M5 10H29Q31 10 30 13L27 27H3Q1 27 2 24Z","#ffe080");
    }else{
      const color=ext==="pdf"?"#cc3550":/^(xlsx?|csv)$/.test(ext)?"#20854e":/^(docx?)$/.test(ext)?"#2864b5":/^(png|jpe?g|gif|webp)$/.test(ext)?"#8561bd":"#728096";
      shape("M6 2H20L28 10V29H6Z",color);shape("M20 2V10H28Z","#ffffff88");
      const t=document.createElementNS(svg.namespaceURI,"text");t.setAttribute("x","17");t.setAttribute("y","22");t.setAttribute("text-anchor","middle");t.setAttribute("font-size","7");t.setAttribute("font-weight","700");t.setAttribute("fill","#fff");t.textContent=ext.slice(0,4).toUpperCase();svg.append(t);
    }
    return svg;
  }
  function sizeText(value){
    if(typeof value!=="number"||value<0)return "—";
    if(!value)return "0 B";
    const unit=Math.min(4,Math.floor(Math.log(value)/Math.log(1024)));
    return Number((value/Math.pow(1024,unit)).toFixed(unit?1:0))+" "+["B","KB","MB","GB","TB"][unit];
  }
  function modifiedText(value){
    if(!value)return "—";
    const date=new Date(value);
    return Number.isNaN(date.valueOf())?"—":new Intl.DateTimeFormat("en-GB",{day:"2-digit",month:"2-digit",year:"numeric"}).format(date);
  }
  async function browse(path){
    const data=await rpc("preview_folder",{configuration:el("sf-company").value,folder_path:path},true);
    folderPath=path.slice();clearPreview();
    const shell=document.createElement("div");shell.className="connect-sf-explorer";
    // The verified root is already named in the workflow. Only show navigation
    // when browsing a child, without duplicating the folder title.
    if(path.length){
      const breadcrumb=document.createElement("div");breadcrumb.className="connect-sf-folder-trail";breadcrumb.setAttribute("role","navigation");breadcrumb.setAttribute("aria-label","Folder path");
      for(const [index,entry] of data.trail.entries()){
        if(index){const sep=document.createElement("span");sep.textContent="›";breadcrumb.append(sep);}
        if(index===data.trail.length-1){
          const current=document.createElement("span");current.textContent=entry.name;current.setAttribute("aria-current","location");breadcrumb.append(current);
        }else breadcrumb.append(makeButton(entry.name,()=>browse(path.slice(0,index))));
      }
      shell.append(breadcrumb);
    }
    const toolbar=document.createElement("div");toolbar.className="connect-sf-explorer-toolbar";
    const label=document.createElement("strong");label.textContent="Items";label.className="connect-sf-items-label";
    const search=document.createElement("input");search.type="search";search.placeholder="Search this folder";search.setAttribute("aria-label","Search this folder");
    const count=document.createElement("span");count.className="connect-sf-item-count";count.setAttribute("role","status");
    toolbar.append(label,search,count);
    const wrap=document.createElement("div"),table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
    wrap.className="accounting-table-wrap";table.className="accounting-table connect-record-table connect-sf-items";
    let sortKey="name",sortDir=1;
    const sortButtons=new Map();
    for(const [key,label] of [["name","Name"],["size","Size"],["last_modified","Last modified"],["creator","Creator"],["actions","Actions"]]){
      const th=document.createElement("th");th.scope="col";th.className="connect-sf-col-"+key;
      if(key==="actions"){th.textContent=label;}else{
        const sort=document.createElement("button");sort.type="button";sort.className="connect-sf-sort";sort.textContent=label;sort.addEventListener("click",()=>{if(sortKey===key)sortDir*=-1;else{sortKey=key;sortDir=key==="last_modified"?-1:1;}render();});sortButtons.set(key,{sort,th,label});th.append(sort);
      }
      header.append(th);
    }
    head.append(header);table.append(head,body);wrap.append(table);
    const empty=document.createElement("p");empty.className="connect-sf-empty";empty.textContent="No items found.";
    function render(){
      const query=search.value.trim().toLocaleLowerCase();
      const rows=data.items.filter(row=>[row.name,row.creator,row.modified_by].some(v=>String(v||"").toLocaleLowerCase().includes(query)));
      rows.sort((a,b)=>{
        const af=itemType(a)==="folder",bf=itemType(b)==="folder";if(af!==bf)return af?-1:1;
        if(sortKey==="size")return ((a.size??-1)-(b.size??-1))*sortDir;
        return String(a[sortKey]||"").localeCompare(String(b[sortKey]||""),undefined,{numeric:true,sensitivity:"base"})*sortDir;
      });
      for(const [key,entry] of sortButtons){entry.sort.textContent=entry.label+(sortKey===key?(sortDir===1?" ▲":" ▼"):"");entry.th.setAttribute("aria-sort",sortKey===key?(sortDir===1?"ascending":"descending"):"none");}
      body.replaceChildren();
      for(const row of rows){
        const tr=document.createElement("tr"),name=document.createElement("td"),size=document.createElement("td"),modified=document.createElement("td"),creator=document.createElement("td"),action=document.createElement("td");
        const folder=itemType(row)==="folder";
        const nameWrap=document.createElement("div");nameWrap.className="connect-sf-item-name";nameWrap.append(itemIcon(row));
        if(folder||canView(row)){
          const open=makeButton(row.name,folder?()=>browse([...path,row.id]):()=>fileAction(row,"view"));open.className="connect-record-name";nameWrap.append(open);
        }else{const text=document.createElement("span");text.textContent=row.name;nameWrap.append(text);}
        name.append(nameWrap);size.textContent=sizeText(row.size);
        modified.textContent=modifiedText(row.last_modified);
        if(row.modified_by){const by=document.createElement("small");by.textContent=row.modified_by;modified.append(by);}
        creator.textContent=row.creator||"—";
        action.className="connect-table-action-cell";
        if(folder){
          const open=makeButton("Open",()=>browse([...path,row.id]));action.append(window.ConnectTableActions?.create("Open folder "+row.name,[open])||open);
        }else if(canDownload(row)){
          const view=makeButton("View",()=>fileAction(row,"view")),download=makeButton("Download",()=>fileAction(row,"download"));
          view.disabled=!canView(row);const actions=[view,download];
          if(canImport(row))actions.push(makeButton("Import to Documents",()=>importDocument(row)));
          const group=window.ConnectTableActions?.create(row.name,actions);
          if(group)action.append(group);else action.append(...actions);
        }else{const msg=document.createElement("small");msg.textContent=itemType(row)==="file"?"Empty or over 5 MiB":"Unsupported item";action.append(msg);}
        tr.append(name,size,modified,creator,action);body.append(tr);
      }
      count.textContent=rows.length+" item"+(rows.length===1?"":"s")+(data.more?" · more items may exist":"");
      empty.hidden=rows.length>0;
    }
    search.addEventListener("input",render);
    shell.append(toolbar,wrap,empty);
    el("sf-results").replaceChildren(shell);render();listed=true;progress();
    window.ConnectServiceProgress.reveal(app,"sf-results");
  }
  el("sf-preview").addEventListener("click",()=>perform(()=>browse(folderPath.slice())));
  window.addEventListener("pagehide",clearPreview);
  const cfg=()=>el("sf-company").value;
  el("sf-transfer-dismiss").addEventListener("click",()=>{if(!busy)el("sf-transfer-panel").hidden=true;});
  el("sf-import-history").addEventListener("click",()=>perform(async()=>{
    const rows=await rpc("history",{configuration:cfg()},false,imports);
    const host=el("sf-import-history-results");host.replaceChildren();
    if(!rows.length){host.textContent="No imports in this mapped folder.";return;}
    const wrap=document.createElement("div");wrap.className="accounting-table-wrap";
    const table=document.createElement("table");table.className="accounting-table";
    const header=table.createTHead().insertRow();
    for(const title of ["File","Imported","Version status","OCR","Review","Actions"]){const th=document.createElement("th");th.textContent=title;header.append(th);}
    const body=table.createTBody();
    for(const row of rows){
      const tr=body.insertRow();
      for(const value of [row.filename,row.imported_at,row.status,row.ocr_status,row.review_status])tr.insertCell().textContent=value;
      const actions=tr.insertCell();
      if(row.available){
        actions.append(documentLink(row.draft,cfg()));
        if(row.review_status==="Approved for review"){
          const link=document.createElement("a");link.href="/connect-customers";link.textContent="Manage portal grants";link.target="_blank";link.rel="noopener";
          actions.append(document.createTextNode(" · "),link);
        }
      }else actions.textContent="Original unavailable";
    }
    wrap.append(table);host.append(wrap);
  }));
  function showUploads(rows){
    const box=el("sf-upload-results");box.replaceChildren();
    if(!rows.length){box.textContent="No prepared uploads.";return;}
    for(const row of rows){const p=document.createElement("p");p.textContent=row.filename+" · "+row.journal_state+" · "+row.size+" bytes"+(row.auto_state?" · "+row.auto_state:"")+(row.remote_id?" · Remote ID: "+row.remote_id:"");
      if(row.journal_state==="Pending"&&(!row.auto_state||row.auto_state==="Cancelled")){const b=document.createElement("button");b.textContent="Schedule one test upload";b.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Schedule one approved test-folder upload under current export policy? Activation remains gated."))return;await rpc("request",{plan:row.name,confirmation:"SCHEDULE_ONE_APPROVED_TEST_UPLOAD"},true,auto);showUploads(await rpc("upload_history",{configuration:cfg()},false,sync));}));p.append(" ",b);}
      if(row.journal_state==="Pending"&&(!row.auto_state||row.auto_state==="Cancelled")){
        const ref=document.createElement("button");ref.textContent="Get owner approval reference";ref.addEventListener("click",()=>perform(async()=>{const result=await rpc("production_approval_reference",{plan:row.name},true,sync);el("sf-status").textContent="Owner approval reference: "+result.approval_reference;}));p.append(" ",ref);
        const upload=document.createElement("button");upload.textContent="Upload approved live file";upload.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Upload "+row.filename+" to the selected live folder without overwrite?"))return;await withTransfer("Uploading "+row.filename,()=>rpc("dispatch_production_upload",{plan:row.name,confirmation:"AUTHORIZE_ONE_REAL_SHAREFILE_UPLOAD"},true,sync));showUploads(await rpc("upload_history",{configuration:cfg()},false,sync));}));p.append(" ",upload);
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
  async function importSyncRow(data,row){
    if(syncPreview!==data||!data.import_enabled)throw Error("Refresh synchronization preview first.");
    return withTransfer("Importing "+row.name,()=>rpc("import_file",{configuration:cfg(),remote_id:row.id,folder_path:[],manual_scope:data.scope,confirmation:"AUTHORIZED_SHAREFILE_IMPORT"},true,imports));
  }
  el("sf-sync-batch").addEventListener("click",()=>perform(async()=>{
    const data=syncPreview;
    if(!data?.import_enabled)return;
    const rows=data.incoming.filter(row=>row.actionable).slice(0,5);
    if(!rows.length)return;
    if(!await window.ConnectUI.confirm("Import these "+rows.length+" new candidate(s) into the selected company's Documents for screened OCR? No remote changes. "+rows.map(row=>row.name).join(" · ")))return;
    let completed=0;
    const status=el("sf-sync-run-status");
    try{
      for(const row of rows){
        status.textContent=(completed+1)+"/"+rows.length+" · Importing "+row.name;
        const result=await importSyncRow(data,row);
        row.status=result.created?"Imported · OCR: "+result.ocr_status:"Existing document retained";
        row.actionable=false;row.recheck=true;completed++;
      }
      await refreshSyncPreview();
      status.textContent=completed+"/"+rows.length+" imports processed. New originals enter configured OCR. No remote files changed.";
    }catch(error){
      syncPreview=null;el("sf-sync-preview-results").replaceChildren();
      status.textContent=completed+"/"+rows.length+" completed; stopped. "+error.message+" Run Sync Now before retrying.";
      window.ConnectUI.notify(status.textContent);
    }
  }));
  async function refreshSyncPreview(){
    syncPreview=null;el("sf-sync-preview-results").replaceChildren();
    el("sf-sync-run-status").textContent="Checking current mapped folder and approved documents…";
    const data=await rpc("sync_preview",{configuration:cfg(),direction:el("sf-sync-direction-manual").value},true,sync);
    syncPreview=data;
    const host=el("sf-sync-preview-results");
    el("sf-sync-run-status").textContent=data.folder+" · "+data.checked_at+(data.more?" · first 100 remote items only":"")+". No remote files changed.";
    for(const [title,rows,kind] of [["ShareFile → Documents",data.incoming,"import"],["Documents → ShareFile",data.outgoing,"export"]]){
      if(kind==="import"&&data.direction==="Export only"||kind==="export"&&data.direction==="Import only")continue;
      const heading=document.createElement("h3");heading.textContent=title;host.append(heading);
      if(!rows.length){const empty=document.createElement("p");empty.textContent="No candidates in this preview.";host.append(empty);continue;}
      const wrap=document.createElement("div");wrap.className="accounting-table-wrap";
      const table=document.createElement("table");table.className="accounting-table";
      const head=table.createTHead().insertRow();
      for(const label of ["File","Size","Status","Action"]){const cell=document.createElement("th");cell.textContent=label;head.append(cell);}
      const body=table.createTBody();
      for(const row of rows){
        const tr=body.insertRow();
        for(const value of [row.name,sizeText(row.size),row.status])tr.insertCell().textContent=value;
        const action=tr.insertCell();
        if(row.actionable||kind==="import"&&row.recheck){
          const recheck=kind==="import"&&!row.actionable&&row.recheck;
          const button=makeButton(kind==="import"?(recheck?"Recheck":"Import"):"Prepare export",async()=>{
            if(syncPreview!==data||!await window.ConnectUI.confirm((kind==="import"?(recheck?"Verify this imported version against current remote content: ":"Import into Documents for screened OCR: "):"Prepare approved export (no remote write): ")+row.name+"?"))return;
            const status=el("sf-sync-run-status");
            status.textContent=(kind==="import"?"Importing ":"Preparing ")+row.name+"…";
            try{
              const result=kind==="import"
                ?await importSyncRow(data,row)
                :await rpc("prepare_upload",{configuration:cfg(),draft:row.id,manual_scope:data.scope,confirmation:"PREPARE_SHAREFILE_UPLOAD_ONLY"},true,sync);
              if(kind==="export")showUploads([result]);
              row.status=kind==="import"?(result.created?"Imported · OCR: "+result.ocr_status:recheck?"Content verified · existing document retained":"Existing document retained"):"Export prepared · authorization required";
              row.actionable=false;tr.cells[2].textContent=row.status;action.replaceChildren();
              status.textContent=row.name+" · "+row.status+". No remote file changed.";
              window.ConnectUI.notify(row.status,"success");
            }catch(error){status.textContent=row.name+" · "+error.message;tr.cells[2].textContent="Review required · "+error.message;action.replaceChildren();row.actionable=false;throw error;}
          });
          button.dataset.blocked=kind==="import"&&!data.import_enabled?"1":"0";
          button.disabled=button.dataset.blocked==="1";
          action.append(button);
          if(button.disabled)action.append(" Download not enabled");
        }
      }
      wrap.append(table);host.append(wrap);
    }
  }
  el("sf-sync-now").addEventListener("click",()=>perform(async()=>{
    try{await refreshSyncPreview();}catch(error){el("sf-sync-run-status").textContent=error.message;throw error;}
  }));
  el("sf-sync-direction-manual").addEventListener("change",()=>{
    syncPreview=null;el("sf-sync-preview-results").replaceChildren();el("sf-sync-run-status").textContent="Run Sync Now to refresh the selected direction.";
  });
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
