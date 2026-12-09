(() => {
  "use strict";
  const recordCells=row=>window.ConnectTableActions.recordCells(row);
  const app=document.getElementById("master-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.finance.master_request_api.";
  const admin=app.dataset.admin==="1";
  const preflightBase="/api/method/abenext_connect.finance.master_preflight_api.",probeBase="/api/method/abenext_connect.finance.desktop_probe.";
  let busy=false;
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const r=await window.ConnectUI.request(url,opts);if(!r.ok)throw Error("Request failed. Verify current snapshot, assignment and proposed fields.");
    return (await r.json()).message;
  }
  async function perform(fn){if(busy)return;busy=true;const finish=window.ConnectUI.begin();for(const b of app.querySelectorAll("button,input,select,textarea"))b.disabled=true;try{await fn();}catch(e){window.ConnectUI.notify(e.message);el("master-status").textContent=e.message;}finally{finish();busy=false;for(const b of app.querySelectorAll("button,input,select,textarea"))b.disabled=false;}}
  const masterFields=["Master name","Provider","Type","Operation","Status","Configuration","Reviewer","Requested at","Decision note","Proposal ID"];
  const masterListSettings=window.ConnectTableActions.listSettings("master-proposals",masterFields,[0,1,2,3,4],()=>el("master-queue").querySelector("table"));
  el("master-sort").before(masterListSettings.button);
  async function queue(){
    const all=await rpc("queue"),box=el("master-queue"),rows=admin?all.filter(r=>r.configuration===el("md-company").value):all;box.replaceChildren();
    const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
    table.className="accounting-table connect-record-table";for(const label of [...masterFields,"Actions"]){const th=document.createElement("th");th.textContent=label;header.append(th);}head.append(header);table.append(head,body);
    const wrap=document.createElement("div");wrap.className="accounting-table-wrap";wrap.append(table);box.append(wrap);
    const empty=document.createElement("p");empty.textContent="No matching master proposals.";empty.className="connect-record-empty";box.append(empty);
    for(const row of rows){
      const item=document.createElement("div"),title=document.createElement("strong"),data=document.createElement("pre");
      title.textContent=row.provider+" · "+row.proposal.kind+" · "+row.proposal.operation+" · "+row.proposal.name+" · "+row.status;
      data.textContent=JSON.stringify({configuration:row.configuration,request:row.proposal,reviewer:row.reviewer,note:row.decision_note},null,2);
      const back=document.createElement("button");back.type="button";back.className="connect-master-detail-back";back.textContent="Back to list";back.addEventListener("click",()=>{detail.hidden=true;});
      item.append(title,back,data);
      if(admin&&row.provider==="Desktop"&&row.status==="Approved - blocked"){
        const output=document.createElement("pre");let session=null;
        const start=document.createElement("button"),check=document.createElement("button"),history=document.createElement("button"),clear=document.createElement("button");
        start.textContent="Generate read-only preflight QWC";check.textContent="Check preflight status";history.textContent="Operation history";clear.textContent="Clear displayed credentials";
        start.addEventListener("click",()=>perform(async()=>{
          if(!await window.ConnectUI.confirm("Open temporary read-only master preflight? No QuickBooks write."))return;
          const result=await rpc("start",{master_request:row.name},true,preflightBase);session=result.username;
          const url=URL.createObjectURL(new Blob([result.qwc],{type:"application/xml"})),link=document.createElement("a");
          link.href=url;link.download="Abenext-master-preflight.qwc";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
          output.textContent="One-time password: "+result.password+" · expires in "+result.expires_in+" seconds";
        }));
        check.addEventListener("click",()=>perform(async()=>{if(!session)throw Error("Start preflight first.");output.textContent=JSON.stringify(await rpc("status",{name:row.configuration,username:session},false,probeBase),null,2);}));
        history.addEventListener("click",()=>perform(async()=>{output.textContent=JSON.stringify(await rpc("history",{master_request:row.name},false,preflightBase),null,2);}));
        clear.addEventListener("click",()=>{output.textContent="";});
        item.append(start,check,history,clear,output);
      }
      if(admin&&row.provider==="Online"&&row.status==="Approved - blocked"){
        const output=document.createElement("pre"),check=document.createElement("button"),history=document.createElement("button");
        check.textContent="Run Online read-only preflight";history.textContent="Operation history";
        check.addEventListener("click",()=>perform(async()=>{
          if(!await window.ConnectUI.confirm("Read current QuickBooks Online master identities? No remote writes."))return;
          output.textContent=JSON.stringify(await rpc("prepare",{master_request:row.name,confirmation:"READ_ONLY_ONLINE_MASTER_PREFLIGHT"},true,"/api/method/abenext_connect.finance.online_master_preflight_api."),null,2);
        }));
        history.addEventListener("click",()=>perform(async()=>{output.textContent=JSON.stringify(await rpc("history",{master_request:row.name},false,preflightBase),null,2);}));
        item.append(check,history,output);
      }
      if(!admin&&row.status==="Pending Approval"){
        const note=document.createElement("textarea");note.placeholder="Review note";note.maxLength=1000;item.append(note);
        for(const decision of ["Approved - blocked","Rejected"]){const b=document.createElement("button");b.textContent=decision;b.addEventListener("click",()=>perform(async()=>{if(!note.value.trim())throw Error("Enter decision note.");await rpc("decide",{name:row.name,decision,note:note.value},true);await queue();}));item.append(b);}
      }
      const line=document.createElement("tr"),detail=document.createElement("tr"),cell=document.createElement("td");
      const values=[row.proposal.name,row.provider,row.proposal.kind,row.proposal.operation,row.status,row.configuration,row.reviewer,row.requested_at,row.decision_note,row.name];line.dataset.search=values.join(" ").toLocaleLowerCase();
      for(const value of values){const td=document.createElement("td");td.textContent=value;line.append(td);}
      const action=document.createElement("td"),open=document.createElement("button");open.type="button";open.textContent="Open";open.addEventListener("click",()=>{detail.hidden=!detail.hidden;});action.append(window.ConnectTableActions.create("Actions for "+row.proposal.name,[open]));line.append(action);
      detail.hidden=true;detail.dataset.detail="1";cell.colSpan=masterFields.length+1;cell.append(item);detail.append(cell);body.append(line,detail);
    }
    const filters=[["master-provider-filter",1,"All providers"],["master-type-filter",2,"All types"],["master-status-filter",4,"All statuses"]];
    const lines=Array.from(body.querySelectorAll("tr[data-search]")).map(line=>[line,line.nextElementSibling]);
    for(const [id,col,label] of filters){const field=el(id),previous=field.value,values=[...new Set(lines.map(([line])=>recordCells(line)[col].textContent))].sort();field.replaceChildren(new Option(label,""),...values.map(v=>new Option(v,v)));field.value=values.includes(previous)?previous:"";}
    function filter(){
      const needle=el("master-search").value.trim().toLocaleLowerCase(),sort=el("master-sort").value;let matches=0;
      const ordered=lines.slice();if(sort)ordered.sort((a,b)=>recordCells(a[0])[0].textContent.localeCompare(recordCells(b[0])[0].textContent,undefined,{numeric:true})*(sort==="desc"?-1:1));
      for(const [line,detail] of ordered){
        const show=line.dataset.search.includes(needle)&&filters.every(([id,col])=>!el(id).value||recordCells(line)[col].textContent===el(id).value);
        line.hidden=!show;if(!show)detail.hidden=true;if(show)matches++;body.append(line,detail);
      }
      empty.hidden=matches>0;
    }
    el("master-search").oninput=filter;for(const [id] of filters)el(id).onchange=filter;el("master-sort").onchange=filter;
    el("master-clear").onclick=()=>{el("master-search").value="";el("master-sort").value="";for(const [id] of filters)el(id).value="";filter();};filter();masterListSettings.apply();
    el("master-status").textContent=rows.length+" proposals · No financial writes.";
  }
  el("master-refresh").addEventListener("click",()=>perform(queue));
  if(admin){
    el("master-new").addEventListener("click",()=>perform(async()=>{const panel=el("master-create-panel");panel.hidden=!panel.hidden;el("master-new").textContent=panel.hidden?"+ New proposal":"Close proposal form";if(!panel.hidden){el("master-company").value=el("md-company").value;await loadSources();}}));
    const v=id=>el(id).value;
    async function loadSources(){
      el("master-source").replaceChildren(new Option("Select snapshot",""));
      if(!v("master-company"))return;
      const rows=await rpc("available",{configuration:v("master-company")});
      for(const r of rows)el("master-source").append(new Option(r.captured_at+" · "+r.row_count+" records",r.name));
    }
    el("master-company").addEventListener("change",()=>perform(loadSources));
    el("md-company").addEventListener("change",()=>{el("master-create-panel").hidden=true;el("master-new").textContent="+ New proposal";el("master-queue").replaceChildren();if(el("md-company").value)perform(queue);});
    app.addEventListener("connect-master-proposal",event=>perform(async()=>{
      const context=event.detail;
      if(context.configuration!==v("md-company"))throw Error("Open the selected company first.");
      const latest=await rpc("latest",{configuration:context.configuration},false,"/api/method/abenext_connect.finance.master_directory_api.");
      const row=latest.rows.find(r=>r.kind===context.kind&&r.remote_id===context.remote_id);
      if(!latest.action_ready||latest.snapshot!==context.snapshot||!row?.proposal_kind)throw Error("Refresh Master Data. Current supported identity required.");
      el("master-company").value=context.configuration;
      if(v("master-company")!==context.configuration)throw Error("Company unavailable.");
      await loadSources();
      if(!Array.from(el("master-source").options).some(o=>o.value===latest.snapshot))throw Error("Current proposal snapshot unavailable.");
      el("master-source").value=latest.snapshot;el("master-type").value=row.proposal_kind;el("master-operation").value="Mod";
      for(const id of ["master-email","master-phone","master-account","master-income","master-price"])el(id).value="";
      el("master-id").value=row.remote_id;el("master-name").value=row.name;
      el("master-create-panel").hidden=false;el("master-new").textContent="Close proposal form";
      el("master-create-panel").scrollIntoView({block:"start"});el("master-status").textContent="Review the proposed modification. Submit only after completing required fields.";
    }));
    el("master-submit").addEventListener("click",()=>perform(async()=>{
      if(v("master-company")!==v("md-company"))throw Error("Use the company selected in Master Data.");
      if(!await window.ConnectUI.confirm("Submit proposed master change for independent review? No provider write."))return;
      await rpc("submit",{configuration:v("master-company"),snapshot:v("master-source"),kind:v("master-type"),operation:v("master-operation"),name:v("master-name"),source_id:v("master-id"),email:v("master-email"),phone:v("master-phone"),account_type:v("master-account"),income_id:v("master-income"),sales_price:v("master-price")},true);
      await queue();
    }));
  }
  perform(async()=>{if(admin){const rows=await rpc("list_configurations",{},false,"/api/method/abenext_connect.finance.setup_api.");el("master-company").replaceChildren(new Option("Select company",""),...rows.map(r=>new Option(r.provider+" · "+r.business_name+" · "+r.company_hint,r.name)));}if(!admin||el("md-company").value)await queue();});
})();
