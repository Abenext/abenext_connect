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
  const paths={
    view:"M2.1 12.4a1 1 0 0 1 0-.8 11 11 0 0 1 19.8 0 1 1 0 0 1 0 .8 11 11 0 0 1-19.8 0Z",
    edit:"M4 20l4-1 12-12-4-4L4 15z M14 5l4 4",
    download:"M12 3v12 M7 10l5 5 5-5 M4 16v5h16v-5",
    delete:"M3 6h18 M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2 M5 6l1 13a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-13 M10 10v7 M14 10v7"
  };
  function kind(text){return /^(open|view|preview)$/i.test(text)?"view":/^(edit)$/i.test(text)?"edit":/^(download)$/i.test(text)?"download":/^(delete|remove)$/i.test(text)?"delete":null;}
  function icon(type){
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"),p=document.createElementNS(svg.namespaceURI,"path");
    svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");svg.setAttribute("fill","none");svg.setAttribute("stroke","currentColor");svg.setAttribute("stroke-width","1.7");svg.setAttribute("stroke-linecap","round");svg.setAttribute("stroke-linejoin","round");p.setAttribute("d",paths[type]);svg.append(p);if(type==="view"){const pupil=document.createElementNS(svg.namespaceURI,"circle");pupil.setAttribute("cx","12");pupil.setAttribute("cy","12");pupil.setAttribute("r","3");pupil.setAttribute("fill","none");pupil.setAttribute("stroke","currentColor");svg.setAttribute("stroke-width","1.9");svg.append(pupil);}return svg;
  }
  function create(label,actions){
    if(actions.length<=3&&actions.length&&actions.every(a=>kind(a.textContent.trim()))){
      const group=document.createElement("div");group.className="connect-table-icon-group";group.setAttribute("role","group");group.setAttribute("aria-label",label);
      const initial=actions.map(a=>a.disabled);
      actions.forEach((a,i)=>{
        const text=a.textContent.trim(),type=kind(text);a.classList.add("connect-table-icon");a.dataset.action=type;a.title=text;a.setAttribute("aria-label",text+" — "+label);a.replaceChildren(icon(type));group.append(a);
      });
      Object.defineProperty(group,"disabled",{get:()=>actions.every(a=>a.disabled),set:value=>actions.forEach((a,i)=>a.disabled=Boolean(value)||initial[i])});
      return group;
    }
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
        const item=document.createElement("button");item.type="button";item.textContent=action.textContent;item.className=action.className;const type=kind(action.textContent.trim());if(type){item.prepend(icon(type));item.classList.add("connect-menu-icon-item");}item.disabled=action.disabled||trigger.disabled;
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
