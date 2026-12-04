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
