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
  function show(data){el("licence-mode").textContent=data.state+(data.reason?" · "+data.reason:"")+(data.renew_reminder?" · Renewal due":"");el("licence-plan").textContent=data.plan||"—";el("licence-paid").textContent=data.paid_through||"—";el("licence-grace").textContent=data.grace_until||"—";}
  async function run(method,body){if(busy)return;busy=true;for(const id of ["licence-activate","licence-refresh","licence-code"])el(id).disabled=true;
    try{show(await rpc(method,body));el("licence-result").textContent=method==="status"?"":"Licence state updated.";}
    catch(e){el("licence-result").textContent=e.message;}
    finally{busy=false;for(const id of ["licence-activate","licence-refresh","licence-code"])el(id).disabled=false;}
  }
  el("licence-refresh").addEventListener("click",()=>run("refresh",{}));
  el("licence-activate").addEventListener("click",()=>{const code=el("licence-code").value.trim();el("licence-code").value="";if(code&&window.confirm("Activate this Connect installation with the single-use code?"))run("activate",{activation_code:code});});
  run("status");
})();
