(() => {
  "use strict";
  const nav=document.querySelector(".connect-sidebar");
  if(!nav)return;
  const main=nav.closest("main"),section=main?.querySelector(":scope > section");
  if(!section)return;
  const dashboard=section.id==="overview";
  const create=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  const root=create(dashboard?"article":"details","connect-setup-progress");
  const heading=create(dashboard?"div":"summary","connect-setup-heading");
  const title=create("span","connect-setup-title","Setup Progress");
  const count=create("span","connect-setup-count","Checking…");
  heading.append(title,count);
  const body=create("div","connect-setup-body"),intro=create("p","connect-setup-intro","Follow your verified setup steps. Test results are not production authorization.");
  const filters=create("div","connect-setup-filters");
  function picker(label){const wrap=create("label"),s=create("select");s.setAttribute("aria-label",label);wrap.append(create("span",null,label),s);filters.append(wrap);return s;}
  const customer=picker("Customer"),configuration=picker("Company");
  const reload=create("button","connect-setup-refresh","Refresh");reload.type="button";filters.append(reload);
  const track=create("div","connect-setup-track"),bar=create("div","connect-setup-bar");track.append(bar);track.setAttribute("role","progressbar");track.setAttribute("aria-label","Verified setup progress");track.setAttribute("aria-valuemin","0");track.setAttribute("aria-valuemax","100");
  const status=create("p","connect-setup-status");status.setAttribute("role","status");
  const list=create("ol","connect-setup-list");body.append(intro,filters,track,status,list);root.append(heading,body);
  const previous=section.querySelector(".connect-next-steps");
  if(dashboard){previous?.remove();const hero=section.querySelector(".connect-dashboard-hero");if(hero)hero.after(root);else section.prepend(root);}else{const intro=section.querySelector(":scope > .page-intro");if(intro)intro.after(root);else section.prepend(root);}
  let selectedCustomer="",selectedConfig="",busy=false,loaded=false,timer=null;
  function options(field,rows,value,placeholder){field.replaceChildren(new Option(placeholder,""),...rows.map(r=>new Option(r.label,r.name)));field.value=value||"";}
  function render(data){
    selectedCustomer=data.customer;selectedConfig=data.configuration;
    options(customer,data.customers,data.customer,"Choose customer");
    options(configuration,data.configurations,data.configuration,"Choose company");
    const done=data.steps.filter(s=>s.state==="done").length,total=data.steps.length,pct=Math.round(done/Math.max(total,1)*100);
    count.textContent=done+" of "+total+" completed";bar.style.width=pct+"%";track.setAttribute("aria-valuenow",String(pct));
    const first=data.steps.findIndex(s=>s.state!=="done");
    list.replaceChildren();
    data.steps.forEach((step,index)=>{
      const li=create("li","connect-setup-step");const current=index===first&&step.state==="pending";
      li.dataset.state=current?"current":step.state;
      const marker=create("span","connect-setup-marker",step.state==="done"?"✓":step.state==="error"?"!":step.state==="running"?"":String(index+1));marker.setAttribute("aria-hidden","true");
      const copy=create("div","connect-setup-copy"),name=create("strong",null,step.title),detail=create("p",null,step.detail);
      const label=create("span","connect-setup-label",step.state==="done"?"Completed":step.state==="error"?"Needs attention":step.state==="running"?"Processing":current?"Next step":"Pending");
      copy.append(name,label,detail);
      if(step.state!=="done"){const link=create("a","connect-setup-link",current?"Continue setup →":"Open setup →");link.href=step.route;copy.append(link);}
      li.append(marker,copy);list.append(li);
    });
    status.textContent="Updated "+new Date().toLocaleTimeString([], {hour:"2-digit",minute:"2-digit",second:"2-digit"})+" · selected company only";
  }
  async function refresh(){
    if(busy)return;busy=true;reload.disabled=true;customer.disabled=true;configuration.disabled=true;root.setAttribute("aria-busy","true");
    if(!loaded)status.textContent="Checking saved setup evidence…";
    try{
      const q=new URLSearchParams();if(selectedCustomer)q.set("customer",selectedCustomer);if(selectedConfig)q.set("configuration",selectedConfig);
      const response=await fetch("/api/method/abenext_connect.setup_progress.status?"+q,{credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}});
      if(!response.ok)throw Error("Progress unavailable");
      const result=await response.json();if(!result.message?.steps)throw Error("Invalid response");
      render(result.message);loaded=true;
    }catch(error){status.textContent="Unable to check progress. Select Refresh to retry.";count.textContent="Unverified";bar.style.width="0%";track.removeAttribute("aria-valuenow");list.replaceChildren();loaded=false;}
    finally{busy=false;reload.disabled=false;customer.disabled=false;configuration.disabled=false;root.removeAttribute("aria-busy");}
  }
  customer.addEventListener("change",()=>{selectedCustomer=customer.value;selectedConfig="";refresh();});
  configuration.addEventListener("change",()=>{selectedConfig=configuration.value;refresh();});
  reload.addEventListener("click",refresh);
  function schedule(){clearTimeout(timer);if(document.hidden||(!dashboard&&!root.open))return;timer=setTimeout(async()=>{await refresh();schedule();},10000);}
  if(dashboard){refresh();schedule();}else{count.textContent="View setup steps";root.addEventListener("toggle",()=>{if(root.open){refresh();schedule();}else clearTimeout(timer);});}
  document.addEventListener("visibilitychange",()=>{if(!document.hidden&&(dashboard||root.open))refresh();schedule();});
  window.addEventListener("pagehide",()=>clearTimeout(timer));
})();
