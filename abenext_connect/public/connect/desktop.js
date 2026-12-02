(() => {
  "use strict";
  const app=document.getElementById("desktop-app");if(!app)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.finance.desktop_registration.";
  let busy=false,current=null;
  const cfg=()=>el("desktop-company").value;
  async function rpc(method,data={},post=false,endpoint=base){
    const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    let url=endpoint+method;
    if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
    else url+="?"+new URLSearchParams(data);
    const r=await fetch(url,opts);if(!r.ok)throw Error("Request failed. Check customer ownership, company path and saved frequency.");
    return (await r.json()).message;
  }
  function controls(){
    for(const node of app.querySelectorAll("input,button,select"))node.disabled=busy;
    el("desktop-register").disabled=busy||!cfg();
    el("desktop-download").disabled=busy||!current?.current;
    el("desktop-revoke").disabled=busy||!current?.configured;
  }
  async function perform(fn){if(busy)return;busy=true;controls();try{await fn();}catch(e){el("desktop-status").textContent=e.message;}finally{busy=false;controls();}}
  function clear(){el("desktop-credentials").hidden=true;el("desktop-password").value="";el("desktop-user").value="";}
  function show(data){
    current=data;clear();el("desktop-file").value=data.company_file||"";
    el("desktop-file").readOnly=!!data.configured;el("desktop-requested").checked=!!data.requested;
    el("desktop-frequency").textContent="Saved frequency: "+(data.frequency||"Select company");
    el("desktop-status").textContent=(data.status||"Select company")+(data.configured?(data.effective_enabled?" · Active":" · Not active"):"");
    el("desktop-history").textContent=data.last_snapshot?"Last saved snapshot: "+data.last_snapshot:"No saved registration snapshot.";
  }
  function download(qwc){
    const blob=new Blob([qwc],{type:"application/xml"}),url=URL.createObjectURL(blob),a=document.createElement("a");
    a.href=url;a.download="Abenext-Connect-"+cfg().slice(0,12)+".qwc";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  el("desktop-company").addEventListener("change",()=>perform(async()=>{show({});if(cfg())show(await rpc("status",{configuration:cfg()}));}));
  el("desktop-register").addEventListener("click",()=>perform(async()=>{
    if(!window.confirm("Generate or rotate read-only registration credentials? Prior password will stop working."))return;
    const data=await rpc("register",{configuration:cfg(),company_file:el("desktop-file").value,requested:el("desktop-requested").checked,confirmation:"REGISTER_PERSISTENT_READ_ONLY"},true);
    show(data);el("desktop-user").value=data.username;el("desktop-password").value=data.password;el("desktop-credentials").hidden=false;download(data.qwc);
  }));
  el("desktop-download").addEventListener("click",()=>perform(async()=>download((await rpc("download_qwc",{configuration:cfg()},true)).qwc)));
  el("desktop-revoke").addEventListener("click",()=>perform(async()=>{
    if(!window.confirm("Revoke this registration and its current password?"))return;
    await rpc("revoke",{configuration:cfg()},true);show(await rpc("status",{configuration:cfg()}));
  }));
  el("desktop-hide").addEventListener("click",clear);
  window.addEventListener("pagehide",clear);
  perform(async()=>{const rows=await rpc("list_configurations",{},false,"/api/method/abenext_connect.finance.setup_api.");el("desktop-company").replaceChildren(new Option("Select Desktop company",""),...rows.filter(r=>r.provider==="Desktop").map(r=>new Option(r.business_name+" · "+r.company_hint,r.name)));});
})();
