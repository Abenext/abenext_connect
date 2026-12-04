(() => {
  "use strict";
  const make=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  // Each service owns its evidence. This component only renders it.
  function create(app, definitions){
    const first=app.querySelector(".connect-service-panel");
    if(!first)return ()=>{};
    const panel=make("div","connect-service-progress");
    const head=make("div","connect-service-progress-heading");
    const title=make("strong",null,"Connection progress"),counter=make("span",null,"");
    head.append(title,counter);
    const list=make("ol","connect-process-steps");
    panel.append(head,list);
    first.prepend(panel);
    const items=definitions.map(([title,description])=>{
      const li=make("li"),marker=make("span","connect-process-marker"),copy=make("div","connect-service-progress-copy"),name=make("strong",null,title),detail=make("small",null,description);
      marker.setAttribute("aria-hidden","true");copy.append(name,detail);li.append(marker,copy);list.append(li);
      return {li,marker,detail,description};
    });
    function update(states,details=[]){
      const firstPending=states.findIndex(s=>s!=="done");
      const done=states.filter(s=>s==="done").length;
      counter.textContent=done+" of "+items.length+" completed";
      items.forEach(({li,marker,detail,description},i)=>{
        const state=states[i]||"pending";
        li.dataset.state=state==="pending"&&i===firstPending?"current":state;
        marker.textContent=state==="done"?"✓":state==="error"?"!":state==="running"?"":String(i+1);
        detail.textContent=details[i]||description;
      });
      // Keep large section numbers in sync with the actual process where marked.
      for(const badge of app.querySelectorAll("[data-service-step]")){
        const i=Number(badge.dataset.serviceStep),state=states[i]||"pending";
        badge.dataset.state=state==="pending"&&i===firstPending?"current":state;
        badge.dataset.number ||= badge.textContent.trim();
        badge.textContent=state==="done"?"✓":state==="error"?"!":state==="running"?"":badge.dataset.number;
        const heading=badge.parentElement;let status=heading.querySelector(".connect-service-step-status");if(!status){status=make("span","connect-service-step-status");heading.append(status);}
        status.dataset.state=badge.dataset.state;status.textContent=({done:"Completed",running:"Processing…",error:"Needs attention",current:"Next step",pending:"Pending"})[badge.dataset.state];
      }
    }
    update(definitions.map(()=> "pending"));
    return update;
  }
  window.ConnectServiceProgress={create};
})();
