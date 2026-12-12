/* Engage-aligned workflow presentation. Existing actions and server states remain authoritative. */
(() => {
  "use strict";
  const listSelector=".connect-service-progress .connect-process-steps,.qb-inline-steps,.connect-setup-list";
  const groups=new Map();
  const make=(tag,cls,text)=>{const n=document.createElement(tag);n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  function visible(row,root){for(let n=row;n&&n!==root;n=n.parentElement)if(n.hidden)return false;return true;}
  function entries(root,kind){
    const rows=kind==="list"?Array.from(root.children).filter(n=>n.matches("li")):Array.from(root.querySelectorAll("details.connect-setup-stage")).filter(n=>n.closest(".connect-setup-workflow")===root);
    return rows.filter(row=>visible(row,root)).map(row=>{
      const control=row.querySelector(kind==="list"?".connect-service-jump":":scope > summary");
      const title=(control?.querySelector("strong,h2")||row.querySelector(".connect-setup-copy strong"))?.textContent.trim();
      const state=row.dataset.state||row.dataset.status||"pending";
      return {row,control,title,state,expanded:kind==="list"?row.classList.contains("is-expanded"):row.open};
    }).filter(x=>x.title);
  }
  function activate(entry){
    if(entry.control){
      if(entry.control.matches("summary")){entry.row.open=true;}
      else if(entry.control.getAttribute("aria-expanded")!=="true")entry.control.click();
    }
    entry.row.scrollIntoView({block:"nearest",behavior:"auto"});
    if(entry.control)entry.control.focus({preventScroll:true});
  }
  function sync(root,kind){
    const rows=entries(root,kind);
    let group=groups.get(root);
    if(!group){
      const bar=make("div","connect-engage-progress");bar.setAttribute("role","group");bar.setAttribute("aria-label","Workflow steps");
      if(kind==="section"){const first=rows[0]?.row;let anchor=first;while(anchor&&anchor.parentElement!==root)anchor=anchor.parentElement;if(anchor)anchor.before(bar);else root.prepend(bar);}else root.before(bar);group={bar,buttons:[],rows:[],signature:""};groups.set(root,group);
    }
    const {bar}=group;bar.hidden=rows.length<2;group.rows=rows;
    const navigationOnly=kind==="section"||root.closest(".connect-scoped-workflow")?.querySelector(".connect-service-progress-heading span")?.textContent.trim().endsWith(" sections");
    const stateOf=(e)=>navigationOnly?(e.expanded?"current":"pending"):e.state;
    const sig=JSON.stringify(rows.map(e=>[e.title,stateOf(e),e.expanded]));
    if(group.signature!==sig){
      group.signature=sig;
      while(group.buttons.length>rows.length)group.buttons.pop().remove();
      rows.forEach((e,i)=>{
        let b=group.buttons[i];
        if(!b){b=make("button","connect-engage-step");b.type="button";b.append(make("span","connect-engage-circle"),make("span","connect-engage-label"));b.addEventListener("click",()=>{const entry=group.rows[i];if(entry)activate(entry);});group.buttons.push(b);bar.append(b);}
        const state=stateOf(e);b.dataset.state=state;b.firstChild.textContent=String(i+1);b.lastChild.textContent=e.title;
        b.setAttribute("aria-label",e.title+(navigationOnly?"":" — "+({done:"Completed",success:"Completed",current:"Current",running:"Processing",error:"Needs attention",waiting:"Waiting"}[state]||"Pending")));
        if(e.expanded||(!rows.some(x=>x.expanded)&&state==="current"))b.setAttribute("aria-current","step");else b.removeAttribute("aria-current");
      });
    }
    rows.forEach(e=>{
      if(kind!=="list"||!e.control)return;
      let badge=e.control.querySelector(".connect-engage-badge");
      if(!badge){badge=make("span","connect-engage-badge");e.control.append(badge);}
      const state=stateOf(e),label=navigationOnly?(e.expanded?"Open":"Section"):({done:"Completed",success:"Completed",current:"Next step",running:"Processing",error:"Needs attention",waiting:"Waiting"}[state]||"Pending");
      if(badge.textContent!==label)badge.textContent=label;
      if(badge.dataset.state!==state)badge.dataset.state=state;
    });
  }
  function refresh(){
    for(const [root,g] of groups)if(!root.isConnected){g.bar.remove();groups.delete(root);}
    document.querySelectorAll(listSelector).forEach(root=>sync(root,"list"));
    document.querySelectorAll(".connect-setup-workflow").forEach(root=>{if(root.querySelector("details.connect-setup-stage"))sync(root,"section");});
  }
  function init(){
    refresh();
    let queued=false;
    function schedule(){if(queued)return;queued=true;requestAnimationFrame(()=>{queued=false;refresh();});}
    const workspace=document.querySelector(".layout")||document.querySelector(".client-shell");if(!workspace)return;
    new MutationObserver(records=>{if(records.some(r=>!r.target.closest?.(".connect-engage-progress,.connect-engage-badge")&&!Array.from(r.addedNodes||[]).some(n=>n.nodeType===1&&n.matches(".connect-engage-progress,.connect-engage-badge"))))schedule();}).observe(workspace,{subtree:true,childList:true,attributes:true,attributeFilter:["hidden","open","data-state","data-status","class"]});
    workspace.addEventListener("toggle",schedule,true);
  }
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",init,{once:true});else init();
})();
