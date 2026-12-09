(() => {
  "use strict";
  const recordCells=row=>window.ConnectTableActions.recordCells(row);
  const app=document.getElementById("client-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.portal_api.";
  let busy=false,folder=null,companyNext=null,docNext=null,submissionNext=null,submissionStart=0;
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
    el("client-folder-chart").replaceChildren();el("client-status-chart").replaceChildren();el("client-category-chart").replaceChildren();
    app.dataset.accent="Abenext";el("client-hero-title").textContent="Documents & accounting";el("client-hero-welcome").textContent="Access documents shared with your assigned company.";
    el("client-dashboard-shared").textContent="—";el("client-dashboard-folders").textContent="—";
    el("client-dashboard-recent").replaceChildren();el("client-dashboard-submissions").replaceChildren();
    el("client-dashboard-note").textContent="";el("client-request-list").replaceChildren();el("client-activity-list").replaceChildren();el("client-activity-note").textContent="";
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
    docNext=null;submissionNext=null;submissionStart=0;el("client-more").hidden=true;el("client-submission-more").hidden=true;el("client-submission-back").hidden=true;
    el("client-batch-summary").hidden=true;el("client-batch-results").replaceChildren();el("client-batch-count").textContent="";
  }
  async function loadActivity(){
    const data=await rpc("activity",{membership:membership()});
    const render=(id,items,empty)=>{const host=el(id);host.replaceChildren();for(const row of items){const line=textNode("p",row.title+" · "+row.folder_name+" · "+(row.kind?row.kind+" · ":"")+(row.overdue?"Overdue":row.status)+(row.due_date?" · Due "+row.due_date:"")+" · "+row.at);if(folderButtons.has(row.folder)){const b=textNode("button",row.can_upload?"Open upload folder":"Open folder");b.type="button";b.addEventListener("click",()=>{if(!busy)folderButtons.get(row.folder)?.click();});line.append(document.createTextNode(" "),b);}host.append(line);}if(!items.length)host.append(textNode("p",empty));};
    render("client-request-list",data.requests,"No open document requests.");render("client-activity-list",data.activity,"No recent activity.");
    el("client-activity-note").textContent="Current configuration · latest record states, not a full audit log."+(data.limited?" More records may exist.":"");
  }
  function drawBars(id,rows,total){
    const host=el(id);host.replaceChildren();
    if(!rows.length){host.append(textNode("p","No records in this overview."));return;}
    for(const row of rows){
      const wrap=document.createElement("div");wrap.className="client-chart-row";
      const label=textNode("span",row.name+" · "+row.count),bar=document.createElement("progress");bar.max=Math.max(1,total);bar.value=row.count;bar.setAttribute("aria-label",row.name+" "+row.count+" of "+total);
      wrap.append(label,bar);host.append(wrap);
    }
  }
  async function loadDashboard(){
    clearDashboard();if(!membership())return;
    const data=await rpc("dashboard",{membership:membership()});
    el("client-dashboard-name").textContent=data.customer+" · "+data.company;
    el("client-dashboard-shared").textContent=data.shared;el("client-dashboard-folders").textContent=data.folders;
    const brand=data.branding||{};el("client-hero-title").textContent=brand.title||"Documents & accounting";el("client-hero-welcome").textContent=brand.welcome||"Access documents shared with your assigned company.";
    app.dataset.accent=["Abenext","Blue","Teal","Slate"].includes(brand.accent)?brand.accent:"Abenext";
    const categories=new Map();for(const row of data.folder_stats||[]){categories.set(row.category,(categories.get(row.category)||0)+row.count);const b=folderButtons.get(row.folder);if(b)b.textContent=row.name+" · "+row.category+" ("+row.count+(data.limited? " in overview":"")+")";}
    drawBars("client-folder-chart",data.folder_stats||[],data.shared);drawBars("client-category-chart",Array.from(categories,([name,count])=>({name,count})),data.shared);
    drawBars("client-status-chart",Object.entries(data.status_counts||{}).map(([name,count])=>({name,count})),data.shared);
    el("client-dashboard-note").textContent="Authorized overview · up to 100 grant and folder records, 25 recent intake records."+(data.limited?" More records may exist.":"");
    for(const row of data.recent){const line=textNode("p",row.filename+" · "+row.folder_name+" · "+row.status);if(row.grant){const a=downloadLink(row.grant);a.setAttribute("aria-label","Download "+row.filename);a.addEventListener("click",e=>{if(busy)e.preventDefault();});if(previewTypes.has(row.media_type))line.append(document.createTextNode(" "),previewButton(row));line.append(document.createTextNode(" "),a);}el("client-dashboard-recent").append(line);}
    for(const row of data.submissions){const line=textNode("p",row.filename+" · "+row.folder_name+" · "+row.status+" · "+row.submitted_at);if(folderButtons.has(row.folder)){const b=textNode("button","Open folder");b.type="button";b.setAttribute("aria-label","Open folder "+row.folder_name);b.addEventListener("click",()=>{if(!busy)folderButtons.get(row.folder)?.click();});line.append(document.createTextNode(" "),b);}el("client-dashboard-submissions").append(line);}
    if(!data.recent.length)el("client-dashboard-recent").append(textNode("p","No authorized shared documents in this overview."));
    if(!data.submissions.length)el("client-dashboard-submissions").append(textNode("p","No recent submissions."));
    await loadActivity();el("client-dashboard").hidden=false;
  }
  el("client-refresh-dashboard").addEventListener("click",()=>perform(loadDashboard));
  async function loadFolders(){
    clearDashboard();folder=null;folderButtons.clear();resetFolderInputs();el("client-folder-title").textContent="Documents";el("client-folders").replaceChildren();el("client-documents").replaceChildren();documentRows=[];el("client-doc-match").textContent="";el("client-submissions").replaceChildren();el("client-intake").hidden=true;el("client-receipts").hidden=true;el("client-more").hidden=true;el("client-count").textContent="0";el("client-approved").textContent="0";
    if(!membership())return;
    const rows=await rpc("folders",{membership:membership()});
    for(const row of rows){const b=document.createElement("button");b.type="button";b.textContent=row.folder_name+" · "+(row.category||"General");b.addEventListener("click",()=>perform(async()=>{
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
    const data=await rpc("submission_history",{membership:membership(),folder:folder.name,start});
    submissionStart=start;
    for(const row of data.items){
      const tr=document.createElement("tr");
      for(const value of [row.filename,bytes(row.size),row.status,row.submitted_at])tr.append(textNode("td",value));
      el("client-submissions").append(tr);
    }
    el("client-submission-note").textContent=data.items.length?"Page "+(Math.floor(start/25)+1)+" · "+data.items.length+" submissions":"No submissions on this page.";
    submissionNext=data.next;el("client-submission-more").hidden=submissionNext===null;el("client-submission-back").hidden=start===0;
  }
  el("client-company").addEventListener("change",()=>perform(loadFolders));
  el("client-company-more").addEventListener("click",()=>perform(()=>loadCompanies(companyNext)));
  el("client-more").addEventListener("click",()=>perform(()=>loadDocuments(docNext)));
  el("client-submission-more").addEventListener("click",()=>{if(submissionNext!==null)perform(()=>loadSubmissions(submissionNext));});
  el("client-submission-back").addEventListener("click",()=>perform(()=>loadSubmissions(Math.max(0,submissionStart-25))));
  el("client-submission-refresh").addEventListener("click",()=>perform(()=>loadSubmissions()));
  const uploadDialog=el("client-upload-progress"),uploadMeter=el("client-upload-meter"),uploadLabel=el("client-upload-stage");
  uploadDialog.addEventListener("cancel",event=>event.preventDefault());
  let currentUpload=null;
  function uploadStage(message,percent){uploadLabel.textContent=message;if(percent===undefined)uploadMeter.removeAttribute("value");else uploadMeter.value=percent;if(currentUpload){currentUpload.stage.textContent=message;if(percent===undefined)currentUpload.meter.removeAttribute("value");else currentUpload.meter.value=percent;}}
  function sendUpload(payload){
    return new Promise((resolve,reject)=>{
      const xhr=new XMLHttpRequest();xhr.open("POST",base+"upload",true);xhr.timeout=180000;
      xhr.setRequestHeader("Accept","application/json");xhr.setRequestHeader("Content-Type","application/json");xhr.setRequestHeader("X-Frappe-CSRF-Token",app.dataset.csrf);
      xhr.upload.addEventListener("progress",event=>{if(event.lengthComputable){const percent=Math.min(100,Math.floor(event.loaded*100/event.total));uploadStage(percent===100?"Transfer complete. Server processing…":"Uploading… "+percent+"%",percent);}else uploadStage("Uploading…");});
      xhr.upload.addEventListener("load",()=>uploadStage("Transfer complete (100%). Server processing…",100));
      xhr.addEventListener("load",()=>{if(xhr.status<200||xhr.status>=300){const denied=xhr.status===401||xhr.status===403;const failure=Error(denied?"Upload permission denied.":"Upload could not be confirmed. Check submissions before retrying.");failure.denied=denied;reject(failure);return;}try{const body=JSON.parse(xhr.responseText);if(!body.message||typeof body.message.status!=="string")throw Error();resolve(body.message);}catch(error){reject(Error("Upload response could not be confirmed. Check submissions before retrying."));}});
      for(const name of ["error","timeout","abort"])xhr.addEventListener(name,()=>reject(Error("Upload outcome is unknown. Check submissions before retrying.")));
      xhr.send(JSON.stringify(payload));
    });
  }
  function batchRow(file){
    const row=document.createElement("div");row.className="client-batch-row";
    const name=textNode("strong",file.name),stage=textNode("span","Waiting"),meter=document.createElement("progress");
    meter.max=100;meter.value=0;meter.setAttribute("aria-label","Transfer progress for "+file.name);
    row.append(name,stage,meter);el("client-upload-files").append(row);return {stage,meter};
  }
  function readFile(file){
    return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",",2)[1]);reader.onerror=()=>reject(Error("Unable to read selected file."));reader.onabort=()=>reject(Error("File reading interrupted."));reader.readAsDataURL(file);});
  }
  el("client-upload").addEventListener("click",()=>perform(async()=>{
    if(!folder?.allow_upload)return;
    const selected=Array.from(el("client-file").files);
    if(!selected.length||selected.length>5||!el("client-consent").checked){
      window.ConnectUI.notify("Choose 1–5 authorized documents and confirm consent.");return;
    }
    const scope={membership:membership(),folder:folder.name};
    const counts={submitted:0,duplicate:0,failed:0,review:0,unknown:0,skipped:0};
    const results=[];
    const record=(index,kind,message,percent)=>{
      counts[kind]++;results.push(selected[index].name+" — "+message);
      currentUpload=rows[index];uploadStage(message,percent);currentUpload=null;
    };
    el("client-upload-files").replaceChildren();
    el("client-batch-summary").hidden=true;el("client-batch-results").replaceChildren();
    const rows=selected.map(batchRow);
    let stop=false;
    uploadStage("Preparing documents…");
    if(typeof uploadDialog.showModal==="function")uploadDialog.showModal();else uploadDialog.setAttribute("open","");
    try{
      for(const [index,file] of selected.entries()){
        el("client-upload-title").textContent="Document "+(index+1)+" of "+selected.length;
        currentUpload=rows[index];
        if(stop){record(index,"skipped","Not sent — previous request needs review.",0);continue;}
        if(!file.size||file.size>5*1024*1024||!/\.(pdf|png|jpe?g)$/i.test(file.name)){
          record(index,"failed","Not sent — unsupported or invalid file size.",0);continue;
        }
        uploadStage("Preparing document…");
        let encoded;
        try{encoded=await readFile(file);}catch(error){record(index,"failed",error.message,0);continue;}
        uploadStage("Uploading…",0);
        let result;
        try{result=await sendUpload({...scope,filename:file.name,content_base64:encoded,confirmation:"AUTHORIZED_CUSTOMER_DOCUMENT"});}
        catch(error){record(index,error.denied?"failed":"unknown",error.message,undefined);stop=true;continue;}
        if(result.duplicate===true)record(index,"duplicate","Already submitted — "+result.status,100);
        else if(result.duplicate===false&&(result.status==="Queued"||result.status==="Received"))record(index,"submitted",result.status+" — screening may still be pending.",100);
        else record(index,"review","Server status: "+result.status+" — check history.",100);
      }
      el("client-file").value="";el("client-consent").checked=false;
      const summary="Submitted: "+counts.submitted+" · Duplicates: "+counts.duplicate+" · Failed: "+counts.failed+" · Review: "+counts.review+" · Unconfirmed: "+counts.unknown+" · Not sent: "+counts.skipped;
      el("client-batch-count").textContent=summary;
      for(const result of results)el("client-batch-results").append(textNode("li",result));
      el("client-batch-summary").hidden=false;
      uploadStage("Refreshing submission history…");
      try{await loadSubmissions();await loadDashboard();}
      catch(error){el("client-status").textContent="Batch finished. History refresh failed; reload before retrying.";window.ConnectUI.notify("History refresh failed. Check submissions before retrying.");return;}
      el("client-status").textContent=summary;
    }finally{currentUpload=null;if(typeof uploadDialog.close==="function"&&uploadDialog.open)uploadDialog.close();else uploadDialog.removeAttribute("open");}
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
