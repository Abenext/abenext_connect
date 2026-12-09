(() => {
  "use strict";
  const make=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  function summary(title){
    const node=make("summary","connect-section-summary");
    const copy=make("span","connect-section-copy");
    copy.append(make("strong",null,title));
    const arrow=make("span","connect-section-chevron");arrow.setAttribute("aria-hidden","true");node.append(copy,arrow);return node;
  }
  function wrap(article,title,open=false){
    if(!article||article.dataset.sectionMounted||article.hidden)return;
    const heading=article.querySelector(":scope > .connect-service-heading");
    const h=article.querySelector(":scope > h2");
    if(!title&&!heading&&!h)return;
    article.dataset.sectionMounted="1";
    const details=make("details","connect-section connect-section-card");
    const top=summary(title||h?.textContent.trim()||heading?.querySelector("h2")?.textContent.trim()||"Settings");
    if(heading){top.firstChild.replaceWith(heading);heading.classList.add("connect-section-service-heading");}
    else if(h&&!h.id){h.hidden=true;}
    const progress=article.querySelector(":scope > .connect-service-progress");
    if(progress)article.before(progress);
    article.before(details);details.append(top,article);article.classList.add("connect-section-body");
    details.open=open;
    return details;
  }
  // Keep original inputs, IDs, listeners, lists, permissions, and values in place.
  // Only stable, known panels are wrapped; dynamically hidden provider groups remain intact.
  function init(){
    for(const id of ["sf-app","desktop-app","online-app"]){
      const app=document.getElementById(id);if(!app)continue;
      const cards=Array.from(app.querySelectorAll(".connect-record-detail > article.connect-service-panel"));
      cards.forEach((card,i)=>{if(card.querySelector(":scope > .connect-service-heading"))wrap(card,null,i===0);});
    }
    const customers=document.getElementById("customer-details");
    if(customers){
      const cards=customers.querySelectorAll(":scope > article,:scope > details > article");
      for(const card of cards){const h=card.querySelector(":scope > h2");if(h)wrap(card,h.textContent.trim().replace(/^\d+\.\s*/,""),h.textContent.trim()==="Companies");}
    }
    // Reuse the QuickBooks compact inline step pattern, keeping each
    // provider's original card inside its own visibility/authorization group.
    function numberedSteps(root,steps){
      if(!root||!steps.length)return;
      root.classList.add("connect-setup-workflow");
      for(const step of steps){
        step.classList.add("connect-setup-stage");
        const top=step.querySelector(":scope > summary");
        if(!top||top.querySelector(".connect-setup-marker"))continue;
        const marker=make("span","connect-setup-marker");
        marker.setAttribute("aria-hidden","true");top.prepend(marker);
      }
      function renumber(){
        let number=0;
        for(const step of steps){
          const marker=step.querySelector(":scope > summary > .connect-setup-marker");
          if(!marker)continue;
          let hidden=false;
          for(let n=step;n&&n!==root;n=n.parentElement){if(n.hidden){hidden=true;break;}}
          if(!hidden){number++;const value=String(number);if(marker.textContent!==value)marker.textContent=value;}
        }
      }
      renumber();
      new MutationObserver(renumber).observe(root,{subtree:true,attributes:true,attributeFilter:["hidden"]});
    }
    const comm=document.getElementById("communications-app");
    if(comm){
      for(const id of ["comm-channel-settings","comm-panel-bot","comm-panel-advanced"]){
        if(document.getElementById(id)?.querySelector(".connect-scoped-workflow"))continue;
        const root=document.getElementById(id),steps=[];
        if(!root)continue;
        const cards=Array.from(root.querySelectorAll("article.doc-toolbar"));
        for(const card of cards){
          if(card.closest("article.doc-toolbar")!==card||card.parentElement.closest("article.doc-toolbar"))continue;
          const existing=card.querySelector(":scope > details.connect-advanced");
          const heading=card.querySelector(":scope > h2");
          if(existing){
            const top=existing.querySelector(":scope > summary");if(!top)continue;
            const title=top.textContent.trim();
            const replacement=summary(title);
            top.replaceWith(replacement);
            const body=make("div","connect-section-body");
            const contents=Array.from(existing.childNodes).filter(n=>n!==replacement);
            body.append(...contents);existing.append(body);
            existing.classList.add("connect-section");
            card.classList.add("connect-setup-stage-host");
            steps.push(existing);
          }else if(heading||card.dataset.setupTitle){
            const title=card.dataset.setupTitle||heading.textContent.trim();
            const step=wrap(card,title,["Account connection","Provider connection","Bot settings","Import received email"].includes(title));
            if(step)steps.push(step);
          }
        }
        numberedSteps(root,steps);
      }
      const creation=document.getElementById("comm-channel-create");
      if(creation){
        const provider=creation.querySelector("#comm-provider-cards");
        if(provider){
          const label=make("div","connect-setup-create-label","1. Choose provider");provider.before(label);
          const fields=creation.querySelector(":scope > .accounting-fields");
          if(fields)fields.before(make("div","connect-setup-create-label","2. Account details"));
        }
      }
    }
    numberedSteps(customers,customers?Array.from(customers.querySelectorAll("details.connect-section-card")):[]);
    const approvals=document.getElementById("approval-app");
    if(approvals){const assignment=document.getElementById("assign-company")?.closest("article");wrap(assignment,"Reviewer assignment",false);}
    const sync=document.getElementById("sync-app");
    if(sync){
      const link=document.getElementById("sync-link-fields");
      const steps=[];
      if(link){
        const step=make("details","connect-section"),body=make("div","connect-section-body");
        link.before(step);step.append(summary("Link a QuickBooks master"),body);body.append(link);step.open=true;steps.push(step);
      }
      const edit=document.getElementById("sync-name")?.closest("article");
      const compare=wrap(edit,"Compare & resolve linked master",true);if(compare)steps.push(compare);
      numberedSteps(sync,steps);
    }
    // Keep document and approval side-by-side viewers open. Subsections inside
    // each viewer are independently expandable and never discard entered values.
    function groupHeadings(article){
      if(!article)return;
      const headings=Array.from(article.querySelectorAll(":scope > h3"));
      for(const h of headings){
        const nodes=[];let n=h.nextSibling;
        while(n&&!(n.nodeType===1&&(n.matches("h2,h3,section,hr")||n.classList.contains("connect-section")))){nodes.push(n);n=n.nextSibling;}
        if(!nodes.some(n=>n.nodeType===1))continue;
        const details=make("details","connect-section connect-section-sub"),body=make("div","connect-section-body");
        const top=summary(h.textContent.trim());h.before(details);details.append(top,body);body.append(...nodes);h.hidden=true;
        details.open=true;
      }
    }
    groupHeadings(document.querySelector("#review-app .doc-source"));
    groupHeadings(document.getElementById("accounting-review"));
    const portal=document.getElementById("client-app");
    if(portal)for(const id of ["client-intake","client-receipts"]){
      const section=document.getElementById(id);if(!section)continue;
      const h=section.querySelector(":scope > h3");if(!h)continue;
      const details=make("details","connect-section"),body=make("div","connect-section-body");
      const nodes=Array.from(section.childNodes).filter(n=>n!==h);section.append(details);details.append(summary(h.textContent.trim()),body);body.append(...nodes);h.hidden=true;details.open=true;
    }
  }
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",init,{once:true});
  else if(document.readyState==="interactive")document.addEventListener("DOMContentLoaded",init,{once:true});
  else init();
})();

/* Desk link fields: select only existing, server-provided options.
 * Keep the original select, values and change handlers authoritative. */
(() => {
  "use strict";
  const ids=["comm-customer","comm-company","comm-email","comm-attachment-source","comm-call-member","company-config","grant-draft","portal-folder-select","sync-company","sync-snapshot","doc-company","master-snapshot","statement-history","assign-company","master-company","master-source","client-company","check-review","sf-upload-draft","online-review","desktop-write-review"];
  function init(){
    let closeActive=null;
    for(const id of ids){
      const select=document.getElementById(id);
      if(!select||select.multiple||select.required||select.hidden||select.closest("label[hidden]")||select.dataset.deskLink)continue;
      select.dataset.deskLink="1";
      const make=(tag,cls)=>{const n=document.createElement(tag);n.className=cls;return n;};
      const wrap=make("div","desk-link-field"),input=make("input","desk-link-input"),list=make("div","desk-link-options"),arrow=make("span","desk-link-arrow");
      input.id=id+"-desk-link";input.type="text";input.autocomplete="off";input.spellcheck=false;input.setAttribute("role","combobox");input.setAttribute("aria-autocomplete","list");input.setAttribute("aria-expanded","false");input.setAttribute("aria-controls",id+"-desk-options");
      const label=select.labels?.[0];if(label){label.htmlFor=input.id;}else input.setAttribute("aria-label",select.getAttribute("aria-label")||id.replace(/-/g," "));
      list.id=id+"-desk-options";list.setAttribute("role","listbox");list.hidden=true;arrow.setAttribute("aria-hidden","true");
      select.classList.add("desk-link-native");select.tabIndex=-1;select.setAttribute("aria-hidden","true");
      select.after(wrap);wrap.append(input,arrow,list);
      let opened=false,highlight=-1,matches=[],searching=false,signature="";
      function selectedText(){return select.value?select.selectedOptions[0]?.textContent||"":"";}
      function sync(){
        const key=select.value+"|"+select.disabled;
        input.disabled=select.disabled;
        input.placeholder=select.options[0]?.value===""?select.options[0].textContent:"Select…";
        if(!opened||key!==signature){input.value=selectedText();}
        signature=key;
        if(select.disabled&&opened)close();
      }
      function highlightAt(i){
        highlight=i;
        Array.from(list.children).forEach((n,j)=>n.classList.toggle("is-highlighted",j===i));
        const row=list.children[i];if(row){input.setAttribute("aria-activedescendant",row.id);row.scrollIntoView({block:"nearest"});}else input.removeAttribute("aria-activedescendant");
      }
      function render(query=""){
        const needle=query.trim().toLocaleLowerCase();
        matches=Array.from(select.options).filter(o=>!o.disabled&&!o.parentElement?.disabled&&(!o.value?!needle: o.textContent.toLocaleLowerCase().includes(needle)));
        list.replaceChildren();
        matches.forEach((option,i)=>{
          const row=make("div","desk-link-option");row.id=list.id+"-"+i;row.setAttribute("role","option");row.setAttribute("aria-selected",String(option.value===select.value));row.textContent=option.textContent;
          row.addEventListener("pointerdown",e=>e.preventDefault());row.addEventListener("click",event=>{event.preventDefault();event.stopPropagation();choose(option);});list.append(row);
        });
        if(!matches.some(o=>o.value)){const empty=make("div","desk-link-empty");empty.textContent=needle?"No matching records":"No records available";list.append(empty);}
        highlight=-1;input.removeAttribute("aria-activedescendant");
      }
      function open(){
        if(select.disabled)return;
        if(closeActive&&closeActive!==close)closeActive();
        closeActive=close;opened=true;searching=false;list.hidden=false;input.setAttribute("aria-expanded","true");render();
      }
      function close(){
        opened=false;searching=false;list.hidden=true;input.setAttribute("aria-expanded","false");input.removeAttribute("aria-activedescendant");input.value=selectedText();if(closeActive===close)closeActive=null;
      }
      function choose(option){
        if(select.disabled||!Array.from(select.options).includes(option)||option.disabled)return;
        const changed=select.value!==option.value;select.value=option.value;close();sync();
        if(changed){select.dispatchEvent(new Event("change",{bubbles:true}));}
      }
      input.addEventListener("focus",()=>{sync();open();input.select();});
      input.addEventListener("click",()=>{if(!opened)open();});
      input.addEventListener("input",()=>{if(!opened)open();searching=true;render(input.value);});
      input.addEventListener("keydown",event=>{
        if(event.key==="ArrowDown"||event.key==="ArrowUp"){event.preventDefault();if(!opened)open();if(matches.length)highlightAt(highlight<0?(event.key==="ArrowDown"?0:matches.length-1):(highlight+(event.key==="ArrowDown"?1:-1)+matches.length)%matches.length);}
        else if(event.key==="Enter"&&opened){event.preventDefault();if(matches[highlight])choose(matches[highlight]);else if(searching&&matches.length===1)choose(matches[0]);}
        else if(event.key==="Escape"&&opened){event.preventDefault();close();}
        else if(event.key==="Tab")close();
      });
      input.addEventListener("blur",close);
      select.addEventListener("focus",()=>input.focus());
      select.addEventListener("change",()=>{close();sync();});
      new MutationObserver(()=>{sync();if(opened)render(searching?input.value:"");}).observe(select,{subtree:true,childList:true,attributes:true,attributeFilter:["disabled","selected","label","value"]});
      // Programmatic selection changes can occur without DOM mutations.
      document.addEventListener("focusin",sync);
      document.addEventListener("change",sync);
      document.addEventListener("reset",()=>queueMicrotask(sync));
      sync();
    }
  }
  if(document.readyState==="loading"||document.readyState==="interactive")document.addEventListener("DOMContentLoaded",init,{once:true});else init();
})();

/* Single top breadcrumb. The existing record open/back handlers remain authoritative. */
(() => {
  "use strict";
  const pages={
    "qb-app":"QuickBooks","sf-app":"ShareFile","desktop-app":"QuickBooks Desktop",
    "online-app":"QuickBooks Online","customer-app":"Customers","review-app":"Documents",
    "approval-app":"Approvals","sync-app":"Master Synchronization","master-app":"Master Data",
    "communications-app":"Messages","client-app":"Customer Portal"
  };
  function init(){
    const app=document.querySelector("main.layout,main.client-shell"),header=document.querySelector("body > header");
    if(!app||!header||!pages[app.id])return;
    const section=app.querySelector(":scope > section");if(!section)return;
    const old=header.querySelector(":scope > small");if(!old)return;
    const by=id=>document.getElementById(id);
    const visible=node=>!!node&&!node.closest("[hidden]");
    const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
    const crumb=make("div",undefined,"connect-top-breadcrumb");crumb.setAttribute("role","navigation");crumb.setAttribute("aria-label","Current workspace");
    old.replaceWith(crumb);
    app.classList.add("connect-breadcrumb-workspace");
    // Keep original operational limitations accessible, even though the large heading is removed.
    if(["review-app","approval-app","sync-app","master-app","client-app"].includes(app.id)){
      const intro=section.querySelector(":scope > .page-intro")||Array.from(section.children).find(n=>n.tagName==="P"&&!n.id&&!n.classList.contains("eyebrow"));
      if(intro){const help=make("details",undefined,"connect-page-information");help.append(make("summary","Page information"),make("p",intro.textContent));intro.after(help);}
    }
    function focusForm(target){
      if(!visible(target))return;
      target.scrollIntoView({block:"start",behavior:"auto"});
      const control=Array.from(target.querySelectorAll("summary, h2, h3, input:not([type=hidden]):not([disabled]), button:not([disabled])")).find(n=>n.getClientRects().length)||target;
      if(!control.matches("button,input,select,textarea,a,summary"))control.tabIndex=-1;
      control.focus({preventScroll:true});
    }
    function selection(id){const select=by(id);return select?.value?select.selectedOptions[0]?.textContent.trim()||"":"";}
    function context(){
      if(app.id==="desktop-app"||app.id==="online-app"){
        const prefix=app.id==="desktop-app"?"desktop":"online",target=by(prefix+"-workspace");
        return {page:"QuickBooks configurations",name:selection(prefix+"-company"),target:visible(target)?target:section,backUrl:by(prefix+"-back")?.getAttribute("href")||"/connect-quickbooks"};
      }
      const detail=app.querySelector(".connect-record-detail:not([hidden])");
      if(visible(detail)){
        const bar=detail.querySelector(":scope > .connect-record-detail-bar");
        return {name:bar?.querySelector("h2")?.textContent.trim(),target:detail,back:bar?.querySelector("button")};
      }
      if(app.id==="customer-app"){
        if(visible(by("customer-details")))return {name:by("customer-detail-title").textContent.trim(),target:by("customer-details"),back:by("customer-back")};
        if(visible(by("customer-create-panel")))return {name:"New Customer",target:by("customer-create-panel"),back:by("customer-cancel")};
      }
      if(app.id==="review-app"&&visible(by("doc-workspace")))return {name:by("doc-detail-name")?.textContent.trim()||by("doc-filename")?.textContent.trim()||selection("doc-saved"),target:by("doc-workspace"),back:by("doc-back")};
      if(app.id==="approval-app"&&visible(by("approval-detail")))return {name:selection("approval-list"),target:by("approval-detail")};
      if(app.id==="master-app"&&visible(by("master-create-panel")))return {name:"New master proposal",target:by("master-create-panel"),back:by("master-new")};
      if(app.id==="master-app"){
        const detail=app.querySelector("tr[data-detail]:not([hidden])");
        if(visible(detail)&&detail.previousElementSibling)return {name:(window.ConnectTableActions?.recordCells(detail.previousElementSibling)||Array.from(detail.previousElementSibling.cells).filter(cell=>!cell.classList.contains("connect-select-cell")))[0]?.textContent.trim(),target:detail,back:detail.querySelector(".connect-master-detail-back")||detail.previousElementSibling.querySelector("button")};
      }
      if(app.id==="communications-app"){
        const panel=app.querySelector(".connect-comm-panel:not([hidden])");
        if(visible(panel)){
          const page=panel.getAttribute("aria-label")||"Messages";
          if(visible(by("comm-channel-settings")))return {page,name:by("comm-channel-title").textContent.trim(),target:by("comm-channel-settings"),back:by("comm-channel-back")};
          if(visible(by("comm-channel-create")))return {page,name:"New channel",target:by("comm-channel-create"),back:by("comm-create-back")};
          return {page,target:panel};
        }
      }
      if(app.id==="client-app"&&visible(by("client-content")))return {name:selection("client-company"),target:by("client-content")};
      if(app.id==="sync-app"&&selection("sync-company"))return {name:selection("sync-company"),target:section};
      return {};
    }
    let previous="",scheduled=false;
    function render(){
      scheduled=false;
      const ctx=context(),name=ctx.name||"",key=JSON.stringify([name,ctx.page,ctx.target?.id,ctx.backUrl,!!ctx.back,!!ctx.back?.disabled]);
      if(key===previous)return;previous=key;
      const base=make("a",ctx.page||pages[app.id],"connect-crumb-link");base.href=ctx.backUrl||location.pathname+(ctx.page?location.hash:"");
      if(ctx.back?.disabled)base.setAttribute("aria-disabled","true");
      if(ctx.back||ctx.backUrl)base.title="Return to QuickBooks configuration";
      base.addEventListener("click",event=>{
        const current=context();if(current.backUrl)return;
        event.preventDefault();
        if(current.back){if(!current.back.disabled){current.back.click();}}
        else if(current.target&&app.id==="review-app"){focusForm(by("doc-saved")?.closest("article")||section);}
        else if(current.target&&app.id==="approval-app"){focusForm(by("approval-list")?.closest("article")||section);}
        else if(current.target&&app.id==="communications-app"){focusForm(current.target);}
        else focusForm(section);
      });
      crumb.replaceChildren(base);
      if(name){
        const separator=make("span","/","connect-crumb-separator");separator.setAttribute("aria-hidden","true");
        const record=make("a",name,"connect-crumb-record");record.href="#"+(ctx.target?.id||"current-record");record.setAttribute("aria-current","page");
        record.addEventListener("click",event=>{event.preventDefault();const current=context();if(current.target)focusForm(current.target);});
        crumb.append(separator,record);
      }else base.setAttribute("aria-current","page");
    }
    function schedule(){if(!scheduled){scheduled=true;requestAnimationFrame(render);}}
    new MutationObserver(schedule).observe(app,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:["hidden","disabled","aria-selected","selected"]});
    app.addEventListener("change",schedule);app.addEventListener("click",schedule);
    render();
  }
  if(document.readyState==="loading"||document.readyState==="interactive")document.addEventListener("DOMContentLoaded",init,{once:true});else init();
})();

/* Select records on the current visible list page; no bulk write or delete. */
(() => {
  "use strict";
  const selector="table.connect-record-table:not(.connect-document-bulk-table),table.customer-list-table,#client-app table:has(#client-documents)";
  const cellClass="connect-select-cell";
  function dataCells(row){return Array.from(row.cells).filter(c=>!c.classList.contains(cellClass));}
  function check(cell){return cell?.querySelector("input.connect-row-check");}
  function cellFor(row){return Array.from(row.cells).find(c=>c.classList.contains(cellClass));}
  function add(row,header){
    const cell=document.createElement(header?"th":"td");
    cell.className=cellClass;
    if(header)cell.scope="col";
    const input=document.createElement("input");input.type="checkbox";input.className="connect-row-check";
    input.setAttribute("aria-label",header?"Select all visible records":"Select "+(dataCells(row)[0]?.textContent.trim()||"record"));
    cell.append(input);row.prepend(cell);return input;
  }
  function refresh(table){
    const header=table.tHead?.rows[0];if(!header||table.tHead.rows.length!==1)return;
    const columns=dataCells(header).length;if(columns<2)return;
    const all=check(cellFor(header))||add(header,true);
    const selectable=[];
    for(const body of table.tBodies)for(const row of body.rows){
      const cells=dataCells(row);
      if(row.dataset.detail&&table.dataset.customListSettings==="1"&&cells.length===1){
        const span=dataCells(header).filter(cell=>!cell.classList.contains("connect-list-column-hidden")).length+1;
        if(cells[0].colSpan!==span)cells[0].colSpan=span;
        continue;
      }
      if(cells.length===1&&cells[0].colSpan>=columns){
        if(cells[0].colSpan!==columns+1)cells[0].colSpan=columns+1;
        continue;
      }
      if(cells.length!==columns||cells.some(c=>c.colSpan!==1)||row.dataset.detail)continue;
      const input=check(cellFor(row))||add(row,false);
      if(row.hidden){input.checked=false;}
      else selectable.push(input);
      row.classList.toggle("connect-row-checked",input.checked);
    }
    const enabled=selectable.filter(input=>!input.disabled);
    const selected=enabled.filter(input=>input.checked).length;
    all.checked=enabled.length>0&&selected===enabled.length;
    all.indeterminate=selected>0&&selected<enabled.length;
    if(all.disabled!==(enabled.length===0))all.disabled=enabled.length===0;
  }
  function init(){
    const app=document.querySelector("main.layout,main.client-shell");if(!app)return;
    let pending=false;
    function scan(){pending=false;app.querySelectorAll(selector).forEach(refresh);}
    function schedule(){if(!pending){pending=true;requestAnimationFrame(scan);}}
    app.addEventListener("change",event=>{
      const input=event.target;if(!input.matches("input.connect-row-check"))return;
      const table=input.closest("table");if(!table?.matches(selector))return;
      if(input.closest("thead")){
        for(const body of table.tBodies)for(const row of body.rows){
          const box=check(cellFor(row));if(box&&!box.disabled&&!row.hidden)box.checked=input.checked;
        }
      }
      refresh(table);
    });
    new MutationObserver(schedule).observe(app,{subtree:true,childList:true,attributes:true,attributeFilter:["hidden","disabled"]});
    scan();
  }
  if(document.readyState==="loading"||document.readyState==="interactive")document.addEventListener("DOMContentLoaded",init,{once:true});else init();
})();
