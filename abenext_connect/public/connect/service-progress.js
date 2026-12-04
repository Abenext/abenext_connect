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
    const targets={"sf-app":["sf-save","sf-connect","sf-map","sf-preview","sf-import"],"desktop-app":["desktop-register","desktop-register","desktop-download"],"online-app":["online-save","online-connect","online-start","online-start"]}[app.id]||[];
    const items=definitions.map(([title,description],index)=>{
      const li=make("li"),marker=make("span","connect-process-marker"),copy=make("div","connect-service-progress-copy"),name=make("strong",null,title),detail=make("small",null,description);
      marker.setAttribute("aria-hidden","true");
      const target=targets[index];
      if(target){
        const link=make("button","connect-service-jump");link.type="button";
        link.append(name,detail,make("span","connect-service-jump-arrow","›"));
        link.addEventListener("click",()=>{
          const control=document.getElementById(target);
          if(!control||!app.contains(control)||control.closest("[hidden]"))return;
          for(let parent=control.parentElement;parent&&parent!==app;parent=parent.parentElement)if(parent.tagName==="DETAILS")parent.open=true;
          const section=control.closest(".connect-section");
          (section||control).scrollIntoView({block:"start",behavior:"auto"});
          if(!control.disabled)control.focus({preventScroll:true});else section?.querySelector("summary")?.focus({preventScroll:true});
        });
        copy.append(link);
      }else copy.append(name,detail);
      li.append(marker,copy);list.append(li);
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
