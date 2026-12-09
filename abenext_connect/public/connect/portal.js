(() => {
  "use strict";
  const recordCells=row=>window.ConnectTableActions.recordCells(row);
  const app=document.getElementById("client-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.portal_api.";
  let busy=false,folder=null,companyNext=null,docNext=null,submissionNext=null;
  const folderButtons=new Map();
  const previewTypes=new Set(["application/pdf","image/png","image/jpeg"]);
  let previewURL=null;
  const membership=()=>el("client-company").value;
  async function rpc(method,data={},post=false){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=base+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const r=await window.ConnectUI.request(url,opts);
    if(!r.ok)throw Error(r.status===403?"Customer portal access is not active or permission was revoked.":"Request failed. Contact your administrator.");
    const body=await r.json();if(!("message" in body))throw Error("Invalid response.");return body.message;
  }
  function controls(){for(const node of app.querySelectorAll("button,input,select"))node.disabled=busy;el("client-refresh-dashboard").disabled=busy||!membership();}
  async function perform(fn){if(busy)return;busy=true;const finish=window.ConnectUI.begin();controls();try{await fn();}catch(e){window.ConnectUI.notify(e.message);el("client-status").textContent=e.message;el("client-content").hidden=true;clearDashboard();el("client-documents").replaceChildren();documentRows=[];el("client-doc-match").textContent="";el("client-submissions").replaceChildren();}finally{finish();busy=false;controls();}}
  async function loadCompanies(start=0){
    const data=await rpc("companies",{start});
    if(start===0)el("client-company").replaceChildren(new Option("Select company",""));
    for(const row of data.items)el("client-company").append(new Option(row.customer+" · "+row.company,row.membership));
    companyNext=data.next;el("client-company-more").hidden=companyNext===null;
    el("client-content").hidden=false;el("client-status").textContent="Select an assigned company.";
  }
  function clearDashboard(){
    el("client-dashboard").hidden=true;el("client-dashboard-name").textContent="";
    el("client-dashboard-shared").textContent="—";el("client-dashboard-folders").textContent="—";
    el("client-dashboard-recent").replaceChildren();el("client-dashboard-submissions").replaceChildren();
    el("client-dashboard-note").textContent="";
  }
  function textNode(tag,text){const node=document.createElement(tag);node.textContent=text;return node;}
  function downloadLink(grant){const a=document.createElement("a");a.href=base+"download?"+new URLSearchParams({grant});a.textContent="Download";a.rel="noreferrer";return a;}
  function clearPreview(){
    el("client-preview-content").replaceChildren();el("client-preview-download").removeAttribute("href");el("client-preview-title").textContent="Document preview";
    if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null;}
  }
  const previewDialog=el("client-preview");
  previewDialog.addEventListener("close",clearPreview);
  el("client-preview-close").addEventListener("click",()=>previewDialog.close());
  window.addEventListener("pagehide",()=>{if(previewDialog.open)previewDialog.close();clearPreview();});
  async function openPreview(row){
    if(!previewTypes.has(row.media_type))return;
    if(typeof previewDialog.showModal!=="function"){downloadLink(row.grant).click();return;}
    clearPreview();
    const link=downloadLink(row.grant);
    const response=await window.ConnectUI.request(link.href,{credentials:"same-origin",cache:"no-store",redirect:"error"});
    if(!response.ok)throw Error("Document preview is unavailable or access was revoked.");
    const type=(response.headers.get("Content-Type")||"").split(";")[0].trim().toLowerCase();
    if(!previewTypes.has(type)||type!==row.media_type)throw Error("Unsupported preview format. Use Download.");
    const blob=await response.blob();
    if(!blob.size||blob.size>5*1024*1024)throw Error("Document exceeds the preview limit.");
    previewURL=URL.createObjectURL(blob);
    const node=document.createElement(type==="application/pdf"?"iframe":"img");
    if(type==="application/pdf"){node.setAttribute("sandbox","");node.title="PDF document preview";node.referrerPolicy="no-referrer";}else{node.alt=row.filename;}
    node.src=previewURL;el("client-preview-content").append(node);
    el("client-preview-title").textContent=row.filename;el("client-preview-download").href=link.href;
    try{previewDialog.showModal();}catch(error){clearPreview();throw error;}
  }
  function previewButton(row){const b=textNode("button","View");b.type="button";b.setAttribute("aria-label","Preview "+row.filename);b.addEventListener("click",()=>perform(()=>openPreview(row)));return b;}
  function resetFolderInputs(){
    if(previewDialog.open)previewDialog.close();clearPreview();
    el("client-file").value="";el("client-consent").checked=false;
    for(const id of ["client-doc-search","client-doc-type","client-doc-status","client-doc-sort"])el(id).value="";
    docNext=null;submissionNext=null;el("client-more").hidden=true;el("client-submission-more").hidden=true;
  }
  async function loadDashboard(){
    clearDashboard();if(!membership())return;
    const data=await rpc("dashboard",{membership:membership()});
    el("client-dashboard-name").textContent=data.customer+" · "+data.company;
    el("client-dashboard-shared").textContent=data.shared;el("client-dashboard-folders").textContent=data.folders;
    el("client-dashboard-note").textContent="Authorized overview · up to 100 grant and folder records, 25 recent intake records."+(data.limited?" More records may exist.":"");
    for(const row of data.recent){const line=textNode("p",row.filename+" · "+row.folder_name+" · "+row.status);if(row.grant){const a=downloadLink(row.grant);a.setAttribute("aria-label","Download "+row.filename);a.addEventListener("click",e=>{if(busy)e.preventDefault();});if(previewTypes.has(row.media_type))line.append(document.createTextNode(" "),previewButton(row));line.append(document.createTextNode(" "),a);}el("client-dashboard-recent").append(line);}
    for(const row of data.submissions){const line=textNode("p",row.filename+" · "+row.folder_name+" · "+row.status+" · "+row.submitted_at);if(folderButtons.has(row.folder)){const b=textNode("button","Open folder");b.type="button";b.setAttribute("aria-label","Open folder "+row.folder_name);b.addEventListener("click",()=>{if(!busy)folderButtons.get(row.folder)?.click();});line.append(document.createTextNode(" "),b);}el("client-dashboard-submissions").append(line);}
    if(!data.recent.length)el("client-dashboard-recent").append(textNode("p","No authorized shared documents in this overview."));
    if(!data.submissions.length)el("client-dashboard-submissions").append(textNode("p","No recent submissions."));
    el("client-dashboard").hidden=false;
  }
  el("client-refresh-dashboard").addEventListener("click",()=>perform(loadDashboard));
  async function loadFolders(){
    clearDashboard();folder=null;folderButtons.clear();resetFolderInputs();el("client-folder-title").textContent="Documents";el("client-folders").replaceChildren();el("client-documents").replaceChildren();documentRows=[];el("client-doc-match").textContent="";el("client-submissions").replaceChildren();el("client-intake").hidden=true;el("client-receipts").hidden=true;el("client-more").hidden=true;el("client-count").textContent="0";el("client-approved").textContent="0";
    if(!membership())return;
    const rows=await rpc("folders",{membership:membership()});
    for(const row of rows){const b=document.createElement("button");b.type="button";b.textContent=row.folder_name;b.addEventListener("click",()=>perform(async()=>{
      for(const node of el("client-folders").children)node.removeAttribute("aria-current");
      b.setAttribute("aria-current","true");resetFolderInputs();folder=row;el("client-folder-title").textContent=row.folder_name;await loadDocuments();await loadSubmissions();
    }));folderButtons.set(row.name,b);el("client-folders").append(b);}
    await loadDashboard();el("client-status").textContent="Select a folder.";
  }
  function bytes(n){return n>=1048576?(n/1048576).toFixed(2)+" MiB":Math.ceil(n/1024)+" KiB";}
  const portalListSettings=window.ConnectTableActions.listSettings("shared-documents",["Document","Type","Size","Accounting status"],[0,1,2,3],()=>el("client-documents").closest("table"));
  el("client-doc-sort").before(portalListSettings.button);
  async function loadDocuments(start=0){
    if(!folder)return;
    const data=await rpc("documents",{membership:membership(),folder:folder.name,start});
    const rows=data.items.map(row=>{const tr=document.createElement("tr");for(const val of [row.filename,row.document_type,bytes(row.size),row.status]){const td=document.createElement("td");td.textContent=val;tr.append(td);}const td=document.createElement("td"),a=downloadLink(row.grant);const download=document.createElement("button");download.type="button";download.textContent="Download";download.addEventListener("click",()=>{if(!busy)a.click();});td.append(window.ConnectTableActions.create("Actions for "+row.filename,previewTypes.has(row.media_type)?[previewButton(row),download]:[download]));tr.append(td);return tr;});
    el("client-documents").replaceChildren(...rows); documentFilters();portalListSettings.apply();el("client-count").textContent=data.items.length;el("client-approved").textContent=data.items.filter(r=>r.status==="Approved for review").length;
    docNext=data.next;el("client-more").hidden=docNext===null;el("client-intake").hidden=!folder.allow_upload;
    el("client-status").textContent=data.items.length?"Shared documents loaded.":"No shared documents on this page.";
  }
  async function loadSubmissions(start=0){
    el("client-submissions").replaceChildren();el("client-receipts").hidden=!folder?.name;
    if(!folder?.name)return;
    if(start===0){for(const row of await rpc("intake_status",{membership:membership(),folder:folder.name})){if(row.status==="Received")continue;const p=document.createElement("p");p.textContent=row.filename+" · "+row.status+" · "+row.submitted_at;el("client-submissions").append(p);}}
    const data=await rpc("submissions",{membership:membership(),folder:folder.name,start});
    for(const row of data.items){const p=document.createElement("p");p.textContent=row.filename+" · "+bytes(row.size)+" · "+row.status+" · "+row.submitted_at;el("client-submissions").append(p);}
    submissionNext=data.next;el("client-submission-more").hidden=submissionNext===null;
  }
  el("client-company").addEventListener("change",()=>perform(loadFolders));
  el("client-company-more").addEventListener("click",()=>perform(()=>loadCompanies(companyNext)));
  el("client-more").addEventListener("click",()=>perform(()=>loadDocuments(docNext)));
  el("client-submission-more").addEventListener("click",()=>perform(()=>loadSubmissions(submissionNext)));
  const uploadDialog=el("client-upload-progress"),uploadMeter=el("client-upload-meter"),uploadLabel=el("client-upload-stage");
  uploadDialog.addEventListener("cancel",event=>event.preventDefault());
  function uploadStage(message,percent){uploadLabel.textContent=message;if(percent===undefined)uploadMeter.removeAttribute("value");else uploadMeter.value=percent;}
  function sendUpload(payload){
    return new Promise((resolve,reject)=>{
      const xhr=new XMLHttpRequest();xhr.open("POST",base+"upload",true);xhr.timeout=180000;
      xhr.setRequestHeader("Accept","application/json");xhr.setRequestHeader("Content-Type","application/json");xhr.setRequestHeader("X-Frappe-CSRF-Token",app.dataset.csrf);
      xhr.upload.addEventListener("progress",event=>{if(event.lengthComputable){const percent=Math.min(100,Math.floor(event.loaded*100/event.total));uploadStage(percent===100?"Transfer complete. Server processing…":"Uploading… "+percent+"%",percent);}else uploadStage("Uploading…");});
      xhr.upload.addEventListener("load",()=>uploadStage("Transfer complete (100%). Server processing…",100));
      xhr.addEventListener("load",()=>{if(xhr.status<200||xhr.status>=300){reject(Error(xhr.status===403?"Upload permission denied.":"Upload could not be confirmed. Check submissions before retrying."));return;}try{const body=JSON.parse(xhr.responseText);if(!body.message||typeof body.message.status!=="string")throw Error();resolve(body.message);}catch(error){reject(Error("Upload response could not be confirmed. Check submissions before retrying."));}});
      for(const name of ["error","timeout","abort"])xhr.addEventListener(name,()=>reject(Error("Upload outcome is unknown. Check submissions before retrying.")));
      xhr.send(JSON.stringify(payload));
    });
  }
  el("client-upload").addEventListener("click",()=>perform(async()=>{
    if(!folder?.allow_upload)return;
    const file=el("client-file").files[0];
    if(!file||file.size>5*1024*1024||!el("client-consent").checked)throw Error("Choose an authorized file up to 5 MiB.");
    uploadStage("Preparing document…");
    if(typeof uploadDialog.showModal==="function")uploadDialog.showModal();else uploadDialog.setAttribute("open","");
    try{
      const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",",2)[1]);reader.onerror=()=>reject(Error("Unable to read selected file."));reader.onabort=()=>reject(Error("File reading interrupted."));reader.readAsDataURL(file);});
      uploadStage("Uploading…",0);
      const result=await sendUpload({membership:membership(),folder:folder.name,filename:file.name,content_base64:encoded,confirmation:"AUTHORIZED_CUSTOMER_DOCUMENT"});
      el("client-file").value="";el("client-consent").checked=false;
      uploadStage("Refreshing submissions…");
      try{await loadSubmissions();await loadDashboard();}catch(error){throw Error("Server returned "+result.status+". Refresh failed; reload the portal before submitting again.");}
      el("client-status").textContent=result.status;window.ConnectUI.notify("Submission status: "+result.status,"success");
    }finally{if(typeof uploadDialog.close==="function")uploadDialog.close();else uploadDialog.removeAttribute("open");}
  }));
  perform(async()=>{const access=await rpc("access_status");if(!access.available){el("client-status").textContent=access.message;return;}await loadCompanies();});

  let documentRows=[];
  function filterDocuments(){
    const needle=el("client-doc-search").value.trim().toLocaleLowerCase(),type=el("client-doc-type").value,status=el("client-doc-status").value,sort=el("client-doc-sort").value;
    const ordered=documentRows.filter(row=>row.parentNode===el("client-documents"));if(sort)ordered.sort((a,b)=>recordCells(a)[0].textContent.localeCompare(recordCells(b)[0].textContent,undefined,{numeric:true})*(sort==="desc"?-1:1));
    let count=0;for(const row of ordered){const show=recordCells(row)[0].textContent.toLocaleLowerCase().includes(needle)&&(!type||recordCells(row)[1].textContent===type)&&(!status||recordCells(row)[3].textContent===status);row.hidden=!show;if(show)count++;el("client-documents").append(row);}
    el("client-doc-match").textContent=count+" of "+documentRows.length+" on this page";
  }
  function documentFilters(){
    documentRows=Array.from(el("client-documents").rows).filter(row=>recordCells(row).length>=5);
    for(const [id,col,label] of [["client-doc-type",1,"All types"],["client-doc-status",3,"All statuses"]]){const field=el(id),previous=field.value,values=[...new Set(documentRows.map(row=>recordCells(row)[col].textContent))].filter(Boolean).sort();field.replaceChildren(new Option(label,""),...values.map(v=>new Option(v,v)));field.value=values.includes(previous)?previous:"";}
    filterDocuments();
  }
  el("client-doc-search").addEventListener("input",filterDocuments);
  for(const id of ["client-doc-type","client-doc-status","client-doc-sort"])el(id).addEventListener("change",filterDocuments);
  el("client-doc-clear").addEventListener("click",()=>{for(const id of ["client-doc-search","client-doc-type","client-doc-status","client-doc-sort"])el(id).value="";filterDocuments();});
})();
