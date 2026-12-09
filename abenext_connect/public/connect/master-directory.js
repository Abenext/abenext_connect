(() => {
  "use strict";
  const root=document.getElementById("master-directory");if(!root)return;
  const el=id=>document.getElementById(id),company=el("md-company"),pageSize=25;
  let rows=[],counts={},kind="Account",page=0,loading=false,generation=0,capture="",ready=false;
  async function rpc(method,data,base){
    const response=await window.ConnectUI.request(base+method+"?"+new URLSearchParams(data),{credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}});
    if(!response.ok)throw Error("Saved master data unavailable. Check permissions and company setup.");
    return (await response.json()).message;
  }
  function render(){
    for(const b of el("md-tabs").querySelectorAll("button")){b.setAttribute("aria-pressed",String(b.dataset.kind===kind));b.classList.toggle("cta",b.dataset.kind===kind);b.querySelector("span").textContent=" ("+(Object.hasOwn(counts,b.dataset.kind)?counts[b.dataset.kind]:"—")+")";}
    const needle=el("md-search").value.trim().toLocaleLowerCase(),active=el("md-active").value;
    const filtered=rows.filter(r=>r.kind===kind&&(!active||r.active===active)&&(r.name+" "+r.remote_id+" "+r.type).toLocaleLowerCase().includes(needle)).sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true})*(el("md-sort").value==="desc"?-1:1));
    page=Math.min(page,Math.max(0,Math.ceil(filtered.length/pageSize)-1));
    const body=el("md-rows");body.replaceChildren();
    for(const r of filtered.slice(page*pageSize,(page+1)*pageSize)){
      const tr=document.createElement("tr");
      for(const val of [r.name,r.remote_id,r.type,r.active,r.captured_at,r.sync_status]){const td=document.createElement("td");td.textContent=val??"—";tr.append(td);}
      const cell=document.createElement("td"),actions=[],context={configuration:company.value,snapshot:capture,kind:r.kind,remote_id:r.remote_id};
      const button=(label,fn,enabled)=>{const b=document.createElement("button");b.type="button";b.textContent=label;b.disabled=!enabled;b.addEventListener("click",fn);return b;};
      actions.push(button("Master synchronization",()=>{location.assign("/connect-master-sync?"+new URLSearchParams({configuration:context.configuration})+"#"+new URLSearchParams(context));},ready&&r.active==="Active"));
      actions.push(button("Propose modification",()=>{root.dispatchEvent(new CustomEvent("connect-master-proposal",{bubbles:true,detail:context}));},ready&&!!r.proposal_kind));
      if(ready&&r.active==="Active")cell.append(window.ConnectTableActions.create("Actions for "+r.name,actions));else cell.textContent="Read only";
      tr.append(cell);body.append(tr);
    }
    el("md-empty").textContent=loading?"Loading saved records…":!company.value?"Select a company.":!Object.hasOwn(counts,kind)?"This master type was not included in the saved capture.":filtered.length?"":"No matching records.";
    el("md-page").textContent=filtered.length?(page*pageSize+1)+"–"+Math.min((page+1)*pageSize,filtered.length)+" of "+filtered.length:"0 records";
    el("md-prev").disabled=loading||page===0;el("md-next").disabled=loading||(page+1)*pageSize>=filtered.length;
  }
  async function load(){
    const id=company.value,token=++generation;rows=[];counts={};capture="";ready=false;page=0;loading=!!id;el("md-evidence").textContent=id?"Loading latest saved capture…":"Select a company.";render();
    if(!id)return;
    try{
      const data=await rpc("latest",{configuration:id},"/api/method/abenext_connect.finance.master_directory_api.");
      if(token!==generation||company.value!==id)return;
      rows=data.rows;counts=data.counts;capture=data.snapshot||"";ready=data.action_ready===true;
      el("md-evidence").textContent=data.status+(data.captured_at?" · "+data.captured_at+" · "+rows.length+" records":"")+(rows.length&&!ready?" · Current registration/mapping required for changes.":"");
    }catch(e){if(token===generation)el("md-evidence").textContent=e.message;}
    finally{if(token===generation){loading=false;render();}}
  }
  company.addEventListener("change",()=>{
    const url=new URL(location.href);if(company.value)url.searchParams.set("configuration",company.value);else url.searchParams.delete("configuration");
    history.replaceState(null,"",url.pathname+url.search);
    root.hidden=!company.value;el("master-list-panel").hidden=!company.value;kind="Account";
    el("md-search").value="";el("md-active").value="";load();
  });
  for(const b of el("md-tabs").querySelectorAll("button"))b.addEventListener("click",()=>{kind=b.dataset.kind;page=0;render();});
  for(const id of ["md-search","md-active","md-sort"])el(id).addEventListener(id==="md-search"?"input":"change",()=>{page=0;render();});
  el("md-clear").addEventListener("click",()=>{el("md-search").value="";el("md-active").value="";el("md-sort").value="asc";page=0;render();});
  el("md-prev").addEventListener("click",()=>{page=Math.max(0,page-1);render();});el("md-next").addEventListener("click",()=>{page++;render();});el("md-refresh").addEventListener("click",load);
  (async()=>{try{
    const configs=await rpc("list_configurations",{},"/api/method/abenext_connect.finance.setup_api.");
    company.replaceChildren(new Option("Select company",""),...configs.map(r=>{const o=new Option(r.business_name+" — "+r.provider+" — "+r.company_hint,r.name);o.dataset.listFields=JSON.stringify(r);return o;}));
    const selected=new URLSearchParams(location.search).get("configuration");
    if(configs.some(r=>r.name===selected)){
      company.value=selected;company.dispatchEvent(new Event("change",{bubbles:true}));company.connectShowDetail?.(selected);
    }else render();
  }catch(e){el("md-evidence").textContent=e.message;render();}})();
})();
