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
    copy:"M8 8h12v13H8z M16 8V3H3v13h5",
    move:"M3 7V5h7l2 2h9v13H3z M7 13h10 M14 10l3 3-3 3",
    folder:"M3 7V5h7l2 2h9v13H3z M12 10v7 M8.5 13.5h7",
    upload:"M12 16V3 M7 8l5-5 5 5 M4 16v5h16v-5",
    share:"M12 16V3 M8 7l4-4 4 4 M5 10H3v11h18V10h-2",
    history:"M3 11a9 9 0 1 1 2 7 M3 4v7h7 M12 7v5l3 2",
    search:"M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
    restore:"M3 11a9 9 0 1 1 2 7 M3 4v7h7",
    link:"M10 13l4-4 M8 15l-2 2a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0 M16 9l2-2a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0",
    generic:"M5 5h14v14H5z M8 9h8 M8 13h8 M8 16h5",
    delete:"M3 6h18 M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2 M5 6l1 13a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-13 M10 10v7 M14 10v7"
  };
  function kind(text){
    const name=text.trim().replace(/^\+\s*/,"");
    if(/^(open|view|preview)$/i.test(name))return "view";
    if(/^(edit|rename)$/i.test(name))return "edit";
    if(/^download(?:\s|$)/i.test(name))return "download";
    if(/^(delete|remove)(?:\s|$)/i.test(name)||/recycle bin/i.test(name))return "delete";
    if(/^copy(?:\s|$)/i.test(name))return "copy";
    if(/^move(?:\s|$)/i.test(name))return "move";
    if(/^new folder$/i.test(name))return "folder";
    if(/^upload(?:\s|$)/i.test(name))return "upload";
    if(/^share(?:\s|$)/i.test(name))return "share";
    if(/^(recent|history)(?:\s|$)/i.test(name))return "history";
    if(/^search(?:\s|$)/i.test(name))return "search";
    if(/^restore(?:\s|$)/i.test(name))return "restore";
    return null;
  }
  function icon(type){
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"),p=document.createElementNS(svg.namespaceURI,"path");
    svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");svg.setAttribute("fill","none");svg.setAttribute("stroke","currentColor");svg.setAttribute("stroke-width","1.7");svg.setAttribute("stroke-linecap","round");svg.setAttribute("stroke-linejoin","round");p.setAttribute("d",paths[type]);svg.append(p);if(type==="view"){const pupil=document.createElementNS(svg.namespaceURI,"circle");pupil.setAttribute("cx","12");pupil.setAttribute("cy","12");pupil.setAttribute("r","3");pupil.setAttribute("fill","none");pupil.setAttribute("stroke","currentColor");svg.setAttribute("stroke-width","1.9");svg.append(pupil);}return svg;
  }
  function create(label,actions,options={}){
    if(options.inline===true&&actions.length<=3&&actions.length&&actions.every(a=>/^(open|view|preview|edit|download|delete|remove)$/i.test(a.textContent.trim()))){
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
        if(action.hidden)continue;
        // The original button owns the existing event handler and permission checks.
        const item=document.createElement("button");item.type="button";item.textContent=action.textContent;item.className=action.className;const type=kind(action.textContent.trim())||"generic";item.dataset.action=type;item.prepend(icon(type));item.classList.add("connect-menu-icon-item");item.disabled=action.disabled||trigger.disabled;
        item.addEventListener("click",()=>{if(!trigger.isConnected||trigger.disabled||action.disabled||action.hidden){close();return;}close(true);action.click();});menu.append(item);
      }
      if(!menu.children.length)return;
      document.body.append(menu);active={trigger,menu};trigger.setAttribute("aria-expanded","true");
      const r=trigger.getBoundingClientRect(),m=menu.getBoundingClientRect();
      menu.style.left=Math.max(8,Math.min(innerWidth-m.width-8,r.right-m.width))+"px";
      menu.style.top=Math.max(8,Math.min(innerHeight-m.height-8,r.bottom+m.height+8>innerHeight?r.top-m.height-6:r.bottom+6))+"px";
      menu.querySelector("button:not(:disabled)")?.focus();
    });
    return trigger;
  }
  document.addEventListener("pointerdown",event=>{if(active&&!active.menu.contains(event.target)&&!active.trigger.contains(event.target))close();});
  document.addEventListener("focusin",event=>{if(active&&!active.menu.contains(event.target)&&!active.trigger.contains(event.target))close();});
  document.addEventListener("keydown",event=>{if(!active)return;if(event.key==="Escape"){event.preventDefault();close(true);return;}if(!["ArrowDown","ArrowUp","Home","End"].includes(event.key)||!active.menu.contains(document.activeElement))return;const items=Array.from(active.menu.querySelectorAll("button:not(:disabled)"));if(!items.length)return;event.preventDefault();const index=items.indexOf(document.activeElement);items[event.key==="Home"?0:event.key==="End"?items.length-1:(index+(event.key==="ArrowDown"?1:items.length-1))%items.length].focus();});
  window.addEventListener("resize",()=>close());document.addEventListener("scroll",event=>{if(active&&!active.menu.contains(event.target))close();},true);
  // Custom list columns retain a stable logical index after visual reordering.
  // Existing filters use recordCells(); selection and Actions stay fixed.
  function recordCells(row){
    const cells=Array.from(row.cells).filter(c=>!c.classList.contains("connect-select-cell"));
    if(cells.every(c=>c.dataset.listColumn!==undefined)){
      return cells.sort((a,b)=>Number(a.dataset.listColumn)-Number(b.dataset.listColumn));
    }
    return cells;
  }
  function columnOrder(selected,count){
    return [...selected,...Array.from({length:count},(_,i)=>i).filter(i=>!selected.includes(i))];
  }
  function listSettings(key,fields,defaults,tableSource){
    const storageKey="abenext-connect-custom-columns:"+location.pathname+":"+key;
    const valid=value=>Array.isArray(value)?[...new Set(value.filter(i=>Number.isInteger(i)&&i>=0&&i<fields.length))]:[];
    let selected=defaults.slice();
    try{const saved=valid(JSON.parse(localStorage.getItem(storageKey)));if(saved.length)selected=saved;}catch(e){}
    function apply(){
      const table=tableSource();if(!table)return;
      table.dataset.customListSettings="1";
      for(const row of table.rows){
        const cells=recordCells(row);
        if(row.dataset.detail){if(cells[0])cells[0].colSpan=selected.length+1+(table.tHead?.querySelector(".connect-select-cell")?1:0);continue;}
        if(cells.length!==fields.length+1||cells.some(c=>c.colSpan!==1))continue;
        cells.forEach((cell,i)=>{cell.dataset.listColumn=String(i);cell.classList.toggle("connect-list-column-hidden",i<fields.length&&!selected.includes(i));});
        const ordered=[...columnOrder(selected,fields.length).map(i=>cells[i]),cells[fields.length]];
        const physical=Array.from(row.cells).filter(c=>!c.classList.contains("connect-select-cell"));
        if(ordered.some((cell,i)=>physical[i]!==cell))row.append(...ordered);
      }
    }
    const button=document.createElement("button");button.type="button";button.className="connect-list-settings";button.textContent="List Settings";button.title="Choose visible form fields and column order";button.setAttribute("aria-haspopup","dialog");
    button.addEventListener("click",()=>{
      if(document.querySelector(".connect-list-settings-dialog"))return;
      const dialog=document.createElement("dialog");dialog.className="connect-confirm-dialog connect-list-settings-dialog";
      const heading=document.createElement("h2");heading.className="connect-confirm-title";heading.textContent="List Settings";heading.id="connect-custom-settings-title";dialog.setAttribute("aria-labelledby",heading.id);
      const description=document.createElement("p");description.className="connect-confirm-body";description.textContent="Choose fields and change their order. Settings are saved in this browser.";
      const list=document.createElement("div");list.className="connect-list-settings-fields";
      const enabled=new Set(selected);
      let order=columnOrder(selected,fields.length);
      function paint(){list.replaceChildren();order.forEach((index,position)=>{
        const field=fields[index];
        const row=document.createElement("div"),label=document.createElement("label"),check=document.createElement("input"),span=document.createElement("span");
        row.className="connect-list-settings-row";check.type="checkbox";check.checked=enabled.has(index);span.textContent=field;label.append(check,span);row.append(label);list.append(row);
        check.addEventListener("change",()=>{if(check.checked)enabled.add(index);else enabled.delete(index);notice.textContent="";});
        for(const [delta,caption,cls] of [[-1,"↑","connect-list-up"],[1,"↓","connect-list-down"]]){
          const move=document.createElement("button");move.type="button";move.textContent=caption;move.className=cls;
          move.setAttribute("aria-label","Move "+field+(delta<0?" up":" down"));
          const target=position+delta;move.disabled=target<0||target>=order.length;
          move.addEventListener("click",()=>{if(target<0||target>=order.length)return;[order[position],order[target]]=[order[target],order[position]];paint();list.children[target]?.querySelector("."+cls)?.focus();});
          row.append(move);
        }
      });}
      const notice=document.createElement("p");notice.className="connect-list-feedback";notice.setAttribute("role","status");
      const actions=document.createElement("div");actions.className="connect-confirm-actions";
      const add=(label,fn,cls)=>{const b=document.createElement("button");b.type="button";b.textContent=label;b.className=cls;b.addEventListener("click",fn);actions.append(b);};
      add("Reset to Default",()=>{enabled.clear();defaults.forEach(i=>enabled.add(i));order=columnOrder(defaults,fields.length);paint();notice.textContent="";},"connect-ui-secondary");
      add("Cancel",()=>dialog.close(),"connect-ui-secondary");
      add("Save",()=>{if(!enabled.size){notice.textContent="Select at least one field.";return;}selected=order.filter(i=>enabled.has(i));try{localStorage.setItem(storageKey,JSON.stringify(selected));}catch(e){}apply();dialog.close();},"connect-ui-primary");
      dialog.append(heading,description,list,notice,actions);document.body.append(dialog);paint();
      dialog.addEventListener("close",()=>{dialog.remove();button.focus();},{once:true});try{dialog.showModal();}catch(e){dialog.remove();}
    });
    return {button,apply};
  }
  function closeFor(container){if(active&&(!active.trigger.isConnected||container.contains(active.trigger)))close();}
  window.ConnectTableActions={create,icon,kind,listSettings,recordCells,closeFor};
})();
