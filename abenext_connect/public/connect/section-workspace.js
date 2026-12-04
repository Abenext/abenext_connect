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
    const comm=document.getElementById("communications-app");
    if(comm){
      const cards=Array.from(comm.querySelectorAll(".connect-comm-panel article.doc-toolbar"));
      for(const card of cards){
        if(card.id||card.classList.contains("connect-channel-inventory")||card.closest(".connect-service-panel article"))continue;
        const h=card.querySelector(":scope > h2");if(!h)continue;
        const title=h.textContent.trim();
        wrap(card,title,["WhatsApp inbox","Account connection","Provider connection","Bot settings"].includes(title));
      }
    }
    const approvals=document.getElementById("approval-app");
    if(approvals){const assignment=document.getElementById("assign-company")?.closest("article");wrap(assignment,"Reviewer assignment",false);}
    const sync=document.getElementById("sync-app");
    if(sync){const edit=document.getElementById("sync-name")?.closest("article");wrap(edit,"Compare & resolve linked master",true);}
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
