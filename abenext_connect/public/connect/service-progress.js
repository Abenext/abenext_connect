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
  // Provider-dependent workflows use the same connected step markup and
  // styling as the fixed QuickBooks/ShareFile workflows. Existing controls
  // are moved, not cloned, preserving handlers and credential fields.
  function createScoped(root,definitions,options={}){
    const panel=make("div","connect-service-progress connect-inline-workflow connect-scoped-workflow");
    const head=make("div","connect-service-progress-heading"),counter=make("span",null,"");
    head.append(make("strong",null,options.title||"Connection progress"),counter);
    const list=make("ol","connect-process-steps");panel.append(head,list);
    const items=definitions.map(({key,group,title,description,card},index)=>{
      const li=make("li"),marker=make("span","connect-process-marker"),copy=make("div","connect-service-progress-copy");
      const link=make("button","connect-service-jump"),detail=make("small",null,description),arrow=make("span","connect-service-jump-arrow","›"),body=make("div","connect-workflow-content");
      body.id=root.id+"-workflow-"+index;body.hidden=true;link.type="button";link.setAttribute("aria-controls",body.id);link.setAttribute("aria-expanded","false");marker.setAttribute("aria-hidden","true");arrow.setAttribute("aria-hidden","true");
      link.append(make("strong",null,title),detail,arrow);copy.append(link,body);li.append(marker,copy);list.append(li);
      const advanced=card.querySelector(":scope > details.connect-advanced");
      if(advanced){body.append(...Array.from(advanced.childNodes).filter(n=>n!==advanced.querySelector(":scope > summary")));}
      else{body.append(...Array.from(card.childNodes).filter(n=>!(n.nodeType===1&&n.matches("h2"))));}
      card.remove();
      link.addEventListener("click",()=>open(opened===key?null:key));
      return {key,group,description,li,marker,detail,link,arrow,body,state:"pending",message:""};
    });
    root.append(panel);
    let opened=null,scope=null,visible=[];
    function open(key){
      opened=visible.some(i=>i.key===key)?key:null;
      for(const i of items){const expanded=i.key===opened&&!i.li.hidden;i.body.hidden=!expanded;i.link.setAttribute("aria-expanded",String(expanded));i.arrow.textContent=expanded?"⌄":"›";i.li.classList.toggle("is-expanded",expanded);}
    }
    function paint(){
      const pending=visible.find(i=>i.state!=="done");
      counter.textContent=options.sectionsOnly?visible.length+" sections":visible.filter(i=>i.state==="done").length+" of "+visible.length+" completed";
      for(const [index,i] of visible.entries()){
        i.li.dataset.state=options.sectionsOnly?"pending":i.state==="pending"&&i===pending?"current":i.state;
        i.marker.textContent=i.state==="done"?"✓":String(index+1);
        i.detail.textContent=i.message||i.description;
        i.li.classList.toggle("is-last-visible",index===visible.length-1);
      }
    }
    return {
      update(groups,nextScope){
        const changed=scope!==nextScope;scope=nextScope;
        if(changed)for(const i of items){i.state="pending";i.message="";}
        visible=items.filter(i=>groups[i.group]===true);
        for(const i of items)i.li.hidden=!visible.includes(i);
        panel.hidden=!visible.length;
        paint();
        if(changed||opened!==null&&!visible.some(i=>i.key===opened))open((visible.find(i=>i.state!=="done")||visible[0])?.key||null);
      },
      set(key,done,message){
        const i=items.find(i=>i.key===key);if(!i||!visible.includes(i))return;
        i.state=done===true?"done":"pending";i.message=message||"";paint();
      },
      reset(){scope=null;opened=null;for(const i of items){i.state="pending";i.message="";}paint();open(null);}
    };
  }
  window.ConnectServiceProgress={create,createScoped,reveal:(app,target)=>revealers.get(app)?.(target)};
})();
