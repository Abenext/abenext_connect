(() => {
  "use strict";
  const root=document.getElementById("licence-app");if(!root)return;
  const el=id=>document.getElementById(id),base="/api/method/abenext_connect.licensing_v2.api.";
  let busy=false;
  async function rpc(method,body){
    const opts={method:body===undefined?"GET":"POST",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
    if(body!==undefined){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=root.dataset.csrf;opts.body=JSON.stringify(body);}
    const r=await fetch(base+method,opts);if(!r.ok)throw Error("Licence operation unavailable. Check the code or contact Abenext.");
    return (await r.json()).message;
  }
  let activated=false;
  const date=value=>Number.isFinite(value)?new Date(value*1000).toLocaleString():"—";
  function show(data){
    activated=data.activated===true;
    el("licence-mode").textContent=data.state+(data.reason?" · "+data.reason:"")+(data.renew_reminder?" · Renewal due":"");
    el("licence-plan").textContent=data.plan||"—";el("licence-paid").textContent=data.paid_through||"—";
    el("licence-grace").textContent=data.grace_until||"—";
    el("licence-next").textContent=date(data.refresh_after);el("licence-offline").textContent=date(data.offline_valid_until);
    el("licence-activation").hidden=activated;
    const features=el("licence-features");features.replaceChildren();
    for(const feature of data.features||[]){const li=document.createElement("li");li.textContent=feature;features.append(li);}
    if(!features.children.length)features.textContent="No verified features";
    const meters=el("licence-meters");meters.replaceChildren();
    for(const [name,meter] of Object.entries(data.meters||{})){
      const row=document.createElement("p");
      row.textContent=name+" · "+meter.period+" · Used "+meter.used+" · Remaining "+meter.remaining+" / "+meter.included;
      meters.append(row);
    }
    if(!meters.children.length)meters.textContent="No signed metered balances";
  }
  async function run(method,body){if(busy)return;busy=true;for(const id of ["licence-activate","licence-refresh","licence-code"])el(id).disabled=true;
    try{show(await rpc(method,body));el("licence-result").textContent=method==="status"?"":"Licence state updated.";}
    catch(e){el("licence-result").textContent=e.message;}
    finally{busy=false;el("licence-refresh").disabled=false;for(const id of ["licence-activate","licence-code"])el(id).disabled=activated;}
  }
  el("licence-refresh").addEventListener("click",()=>run("refresh",{}));
  el("licence-activate").addEventListener("click",()=>{const code=el("licence-code").value.trim();el("licence-code").value="";if(code&&window.confirm("Activate this Connect installation with the single-use code?"))run("activate",{activation_code:code});});
  async function settlements(){
    const target=el("licence-settlement");
    el("licence-settlement-refresh").disabled=true;
    try{
      const data=await rpc("settlement_status");
      target.replaceChildren();
      for(const [state,count] of Object.entries(data.counts||{})){
        const row=document.createElement("p");row.textContent=state+": "+count;target.append(row);
      }
      for(const op of data.pending||[]){
        const row=document.createElement("p");row.textContent=op.state+" · "+op.operation_id+" · "+op.modified;target.append(row);
      }
      if(!target.children.length)target.textContent="No recorded operations.";
    }catch(e){target.textContent="Saved operation status unavailable.";}
    finally{el("licence-settlement-refresh").disabled=false;}
  }
  el("licence-settlement-refresh").addEventListener("click",settlements);
  run("status");
  settlements();
})();
