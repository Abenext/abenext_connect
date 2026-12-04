(() => {
  "use strict";
  // Keep menus outside scrollable table wrappers; no record data or API calls here.
  let active=null;
  function close(restore=false){
    if(!active)return;
    const {trigger,menu}=active;active=null;menu.remove();
    trigger.setAttribute("aria-expanded","false");
    if(restore&&trigger.isConnected&&!trigger.disabled)trigger.focus();
  }
  function create(label,actions){
    const trigger=document.createElement("button");
    trigger.type="button";trigger.className="connect-table-more";
    trigger.setAttribute("aria-label",label);trigger.setAttribute("aria-haspopup","true");trigger.setAttribute("aria-expanded","false");trigger.title=label;
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");svg.setAttribute("fill","currentColor");
    for(const y of [5,12,19]){const c=document.createElementNS(svg.namespaceURI,"circle");c.setAttribute("cx","12");c.setAttribute("cy",String(y));c.setAttribute("r","1.8");svg.append(c);}
    trigger.append(svg);
    trigger.addEventListener("click",()=>{
      if(active?.trigger===trigger){close(true);return;}
      close();if(trigger.disabled)return;
      const menu=document.createElement("div");menu.className="connect-table-menu";menu.setAttribute("role","group");menu.setAttribute("aria-label",label);
      for(const action of actions){
        // The original button owns the existing event handler and permission checks.
        const item=document.createElement("button");item.type="button";item.textContent=action.textContent;item.className=action.className;item.disabled=action.disabled||trigger.disabled;
        item.addEventListener("click",()=>{if(trigger.disabled||action.disabled){close();return;}close(true);action.click();});menu.append(item);
      }
      document.body.append(menu);active={trigger,menu};trigger.setAttribute("aria-expanded","true");
      const r=trigger.getBoundingClientRect(),m=menu.getBoundingClientRect();
      menu.style.left=Math.max(8,Math.min(innerWidth-m.width-8,r.right-m.width))+"px";
      menu.style.top=Math.max(8,r.bottom+m.height+8>innerHeight?r.top-m.height-6:r.bottom+6)+"px";
      menu.querySelector("button:not(:disabled)")?.focus();
    });
    return trigger;
  }
  document.addEventListener("pointerdown",event=>{if(active&&!active.menu.contains(event.target)&&!active.trigger.contains(event.target))close();});
  document.addEventListener("focusin",event=>{if(active&&!active.menu.contains(event.target)&&!active.trigger.contains(event.target))close();});
  document.addEventListener("keydown",event=>{if(!active)return;if(event.key==="Escape"){event.preventDefault();close(true);return;}if(!["ArrowDown","ArrowUp","Home","End"].includes(event.key)||!active.menu.contains(document.activeElement))return;const items=Array.from(active.menu.querySelectorAll("button:not(:disabled)"));if(!items.length)return;event.preventDefault();const index=items.indexOf(document.activeElement);items[event.key==="Home"?0:event.key==="End"?items.length-1:(index+(event.key==="ArrowDown"?1:items.length-1))%items.length].focus();});
  window.addEventListener("resize",()=>close());document.addEventListener("scroll",event=>{if(active&&!active.menu.contains(event.target))close();},true);
  window.ConnectTableActions={create};
})();
