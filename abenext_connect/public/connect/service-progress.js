(() => {
  "use strict";
  const make=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  const revealers=new WeakMap();
  function create(app,definitions){
    const first=app.querySelector(".connect-service-panel");
    if(!first)return ()=>{};
    const panel=make("div","connect-service-progress connect-inline-workflow");
    const head=make("div","connect-service-progress-heading"),counter=make("span",null,"");
    head.append(make("strong",null,"Connection progress"),counter);
    const list=make("ol","connect-process-steps");panel.append(head,list);first.prepend(panel);
    let opened=-1,mounted=false,latest=definitions.map(()=> "pending"),lastCompany=null;
    const items=definitions.map(([title,description],index)=>{
      const li=make("li"),marker=make("span","connect-process-marker"),copy=make("div","connect-service-progress-copy"),name=make("strong",null,title),detail=make("small",null,description);
      const link=make("button","connect-service-jump"),arrow=make("span","connect-service-jump-arrow","›"),body=make("div","connect-workflow-content");
      const id=app.id+"-workflow-"+index;
      marker.setAttribute("aria-hidden","true");link.type="button";link.setAttribute("aria-expanded","false");link.setAttribute("aria-controls",id);arrow.setAttribute("aria-hidden","true");body.id=id;body.hidden=true;
      link.append(name,detail,arrow);copy.append(link,body);li.append(marker,copy);list.append(li);
      link.addEventListener("click",()=>open(opened===index?-1:index));
      return {li,marker,detail,description,link,arrow,body};
    });
    function open(index){
      opened=index;
      items.forEach((item,i)=>{
        const expanded=i===index;
        item.body.hidden=!expanded;
        item.link.setAttribute("aria-expanded",String(expanded));
        item.arrow.textContent=expanded?"⌄":"›";
        item.li.classList.toggle("is-expanded",expanded);
      });
    }
    function mount(){
      const groups=Array.from(app.querySelectorAll("[data-progress-content]"));
      if(!items.every((_,i)=>groups.some(g=>Number(g.dataset.progressContent)===i)))return;
      const sources=new Set(groups.map(g=>g.closest("article.connect-service-panel")).filter(Boolean));
      for(const group of groups)items[Number(group.dataset.progressContent)].body.append(group);
      for(const source of sources){
        source.dataset.sectionMounted="1";
        source.querySelector(":scope > .connect-service-heading")?.remove();
        if(source!==first)source.hidden=true;
      }
      mounted=true;open(latest.findIndex(s=>s!=="done"));
    }
    // Record-directory moves the existing articles synchronously. Mount after
    // that move and before section-workspace wraps any remaining panels.
    if(document.readyState==="complete")mount();
    else document.addEventListener("DOMContentLoaded",mount,{once:true});
    revealers.set(app,target=>{
      const node=typeof target==="string"?document.getElementById(target):target;
      const index=items.findIndex(item=>item.body.contains(node));
      if(index>=0)open(index);
    });
    function update(states,details=[]){
      latest=states.slice();
      const firstPending=states.findIndex(s=>s!=="done"),done=states.filter(s=>s==="done").length;
      counter.textContent=done+" of "+items.length+" completed";
      items.forEach(({li,marker,detail,description},i)=>{
        const state=states[i]||"pending";
        li.dataset.state=state==="pending"&&i===firstPending?"current":state;
        marker.textContent=state==="done"?"✓":state==="error"?"!":state==="running"?"":String(i+1);
        detail.textContent=details[i]||description;
      });
      const select=app.querySelector("#sf-company,#desktop-company,#online-company");
      const company=select?.value||"";
      if(mounted&&company!==lastCompany){lastCompany=company;open(firstPending);}
    }
    update(latest);return update;
  }
  window.ConnectServiceProgress={create,reveal:(app,target)=>revealers.get(app)?.(target)};
})();
