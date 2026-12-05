(() => {
  "use strict";
  // Presentation only: original selects and their existing handlers remain
  // the source of record identity, access checks and persistence.
  const byId = id => document.getElementById(id);
  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };
  function button(text, action, cls) {
    const b = node("button",text,cls);
    b.type="button"; b.addEventListener("click",action);return b;
  }
  function directory(id, spec) {
    const select=byId(id);
    if(!select || select.dataset.directoryMounted)return;
    select.dataset.directoryMounted="1";
    const label=select.closest("label");
    const caption=label || select;
    // Also hide the separate label used by some legacy configuration forms.
    const associated=Array.from(select.labels || []);
    for(const item of associated)item.hidden=true;
    select.hidden=true;
    const panel=node(spec.full?"article":"div",undefined,"connect-record-directory"+(spec.full?" doc-toolbar":""));
    const heading=node("div",undefined,"connect-record-heading");
    const headingText=node("div");
    const title=node("h2",spec.title), count=node("p","Loading records…");
    count.setAttribute("aria-live","polite");headingText.append(title,count);heading.append(headingText);
    let detail=null,detailTitle=null,openNew=null,back=null;
    if(spec.full){
      const targets=spec.full(select).filter(Boolean);
      if(!targets.length)return;
      detail=node("div",undefined,"connect-record-detail");
      targets[0].before(panel,detail);
      const bar=node("div",undefined,"connect-record-detail-bar");
      detailTitle=node("h2","Record details");
      back=button("Back to list",()=>{detail.hidden=true;panel.hidden=false;render();});
      bar.append(detailTitle,back);detail.append(bar);
      for(const target of targets)detail.append(target);
      detail.hidden=true;
    }else{
      const anchor=spec.anchor?byId(spec.anchor):null;
      (anchor||caption).before(panel);
    }
    let choosing=false;
    async function choose(value,text){
      if(select.disabled||choosing)return;
      choosing=true;
      try{
        const old=select.value;
        if(select.connectBeforeChoose && !(await select.connectBeforeChoose(value)))return;
        if(select.disabled||select.value!==old)return;
        select.value=value;
        select.connectSelectionApproved=true;
        try{select.dispatchEvent(new Event("change",{bubbles:true}));}
        finally{select.connectSelectionApproved=false;}
        if(select.value!==value){select.value=old;return;}
        if(detail){detailTitle.textContent=text;panel.hidden=true;detail.hidden=false;}
        render();
      }finally{choosing=false;}
    }
    if(spec.newRecord){
      openNew=button("+ New "+spec.newRecord,()=>choose("","New "+spec.newRecord),"cta");
      heading.append(openNew);
    }else if(spec.createPanel){
      const create=byId(spec.createPanel);
      if(create){create.hidden=true;openNew=button("+ New "+spec.createLabel,()=>{create.hidden=!create.hidden;openNew.textContent=create.hidden?"+ New "+spec.createLabel:"Close "+spec.createLabel+" form";},"cta");heading.append(openNew);}
    }else if(spec.setupLink){
      const link=node("a","+ New configuration","cta");link.href="/connect-quickbooks";heading.append(link);
    }
    const filters=node("div",undefined,"connect-record-filters");
    const search=node("input");search.type="search";search.placeholder="Search records";search.maxLength=140;
    search.setAttribute("aria-label","Search "+spec.title.toLowerCase());
    const refresh=spec.refresh?button("Refresh",()=>byId(spec.refresh)?.click()):null;
    filters.classList.add("connect-desk-filters");
    const fields=spec.columns.slice(1).map((col,index)=>{
      const categorical=/^(provider|status|review status|type)$/i.test(col);
      const input=node(categorical?"select":"input");
      input.setAttribute("aria-label","Filter "+col);
      if(categorical)input.append(new Option("All "+col.toLowerCase(),""));
      else {input.type="search";input.maxLength=140;input.placeholder=col;}
      filters.append(input);
      return {input,col,index:index+1,categorical};
    });
    filters.prepend(search);
    const clear=button("Clear",()=>{search.value="";fields.forEach(f=>f.input.value="");sort.value="default";page=0;render();},"connect-filter-clear");
    clear.title="Clear all filters";
    const sort=node("select");sort.setAttribute("aria-label","Sort records");
    sort.append(new Option("Default order","default"));
    spec.columns.forEach((col,i)=>{sort.append(new Option(col+" ↑",i+":asc"),new Option(col+" ↓",i+":desc"));});
    filters.append(clear,sort);if(refresh)filters.append(refresh);
    function partsFor(opt){
      const parts=opt.textContent.split(spec.separator||" · ");
      return parts.length===spec.columns.length?parts:[opt.textContent];
    }
    const wrap=node("div",undefined,"accounting-table-wrap");
    const table=node("table",undefined,"accounting-table connect-record-table");
    const thead=node("thead"), header=node("tr");
    for(const col of [...spec.columns,"Actions"])header.append(node("th",col));
    thead.append(header);
    const tbody=node("tbody");table.append(thead,tbody);wrap.append(table);
    const empty=node("div",undefined,"connect-list-empty");
    const emptyIcon=node("span",undefined,"connect-list-empty-icon");emptyIcon.setAttribute("aria-hidden","true");
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"),path=document.createElementNS("http://www.w3.org/2000/svg","path");
    svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("fill","none");svg.setAttribute("stroke","currentColor");svg.setAttribute("stroke-width","1.7");svg.setAttribute("stroke-linejoin","round");
    path.setAttribute("d","M3 3h18v18H3z M3 9h18 M3 15h18 M12 3v18");svg.append(path);emptyIcon.append(svg);
    const emptyCopy=node("div"),emptyTitle=node("strong","No Data Found"),emptyText=node("p","No records available.");emptyCopy.append(emptyTitle,emptyText);empty.append(emptyIcon,emptyCopy);empty.setAttribute("role","status");
    const footer=node("div",undefined,"connect-record-footer"), info=node("span");
    let page=0;
    const prev=button("Previous",()=>{page=Math.max(0,page-1);render();});
    const next=button("Next",()=>{page++;render();});
    footer.append(info,prev,next);
    const feedback=node("p",undefined,"connect-list-feedback");feedback.setAttribute("role","status");feedback.hidden=true;
    function report(message){feedback.textContent=message;feedback.hidden=!message;}
    panel.append(heading,filters,feedback,wrap,empty,footer);
    function render(){
      const all=Array.from(select.options).filter(o=>o.value!=="");
      const needle=search.value.trim().toLocaleLowerCase();
      for(const field of fields){
        if(!field.categorical)continue;
        const values=[...new Set(all.map(o=>partsFor(o)[field.index]).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
        const selected=field.input.value, signature=JSON.stringify(values);
        if(field.signature!==signature){field.input.replaceChildren(new Option("All "+field.col.toLowerCase(),""),...values.map(v=>new Option(v,v)));field.input.value=values.includes(selected)?selected:"";field.signature=signature;}
      }
      const filtered=fields.some(f=>f.input.value);
      const matched=all.filter(o=>{
        const parts=partsFor(o);
        return o.textContent.toLocaleLowerCase().includes(needle)&&fields.every(f=>!f.input.value||(f.categorical?parts[f.index]===f.input.value:String(parts[f.index]||"").toLocaleLowerCase().includes(f.input.value.trim().toLocaleLowerCase())));
      });
      if(sort.value!=="default"){
        const [index,direction]=sort.value.split(":");
        matched.sort((a,b)=>String(partsFor(a)[Number(index)]||"").localeCompare(String(partsFor(b)[Number(index)]||""),undefined,{numeric:true,sensitivity:"base"})*(direction==="desc"?-1:1));
      }
      const pageSize=25;
      page=Math.min(page,Math.max(0,Math.ceil(matched.length/pageSize)-1));
      count.textContent=all.length+" record"+(all.length===1?"":"s")+(needle||filtered?" · "+matched.length+" matching":"");
      tbody.replaceChildren();
      for(const opt of matched.slice(page*pageSize,(page+1)*pageSize)){
        const row=node("tr");
        if(opt.value===select.value)row.className="is-selected";
        const raw=opt.textContent;
        let parts=raw.split(spec.separator||" · ");
        if(parts.length!==spec.columns.length)parts=[raw];
        for(let i=0;i<spec.columns.length;i++){
          const cell=node("td");
          if(i===0){
            const link=button(parts[0]||raw,()=>choose(opt.value,raw),"connect-record-name");
            link.disabled=select.disabled||opt.disabled;cell.append(link);
          }else cell.textContent=parts[i]||"—";
          row.append(cell);
        }
        const action=node("td"), open=button("Open",()=>choose(opt.value,raw));
        open.disabled=select.disabled||opt.disabled;action.className="connect-table-action-cell";const actions=[open];
        if(typeof select.connectDelete==="function"){const remove=button("Delete",()=>{report("");select.connectDelete(opt.value,raw,report);},"connect-menu-danger");remove.disabled=open.disabled;actions.push(remove);}
        const more=window.ConnectTableActions?window.ConnectTableActions.create("Actions for "+raw,actions):open;more.disabled=open.disabled;action.append(more);row.append(action);tbody.append(row);
      }
      empty.hidden=matched.length>0;
      emptyText.textContent=needle||filtered?"No matching records.":"No records available."+(spec.newRecord?" Use New "+spec.newRecord+" to add one.":spec.setupLink?" Create a configuration in QuickBooks Setup first.":"");
      info.textContent=matched.length?(page*pageSize+1)+"–"+Math.min((page+1)*pageSize,matched.length)+" of "+matched.length:"0 records";
      prev.disabled=page===0;next.disabled=(page+1)*pageSize>=matched.length;
      if(openNew)openNew.disabled=select.disabled;
      if(detailTitle && !detail.hidden && select.value && select.selectedOptions.length)detailTitle.textContent=select.selectedOptions[0].textContent;
      if(refresh)refresh.disabled=select.disabled;
    }
    search.addEventListener("input",()=>{page=0;render();});
    for(const f of fields)f.input.addEventListener(f.categorical?"change":"input",()=>{page=0;render();});
    sort.addEventListener("change",()=>{page=0;render();});
    select.addEventListener("change",()=>render());
    new MutationObserver(()=>render()).observe(select,{childList:true,subtree:true,attributes:true,attributeFilter:["disabled","label","selected"]});
    render();
  }
  const articles=id=>()=>Array.from(byId(id).querySelector(":scope > section").children).filter(n=>n.matches("article,.qb-grid"));
  // Setup and connector pages open the selected company in a separate detail view.
  directory("saved",{title:"QuickBooks configurations",columns:["Business","Provider","Company reference"],separator:" — ",newRecord:"Configuration",full:()=>[byId("qb-app").querySelector(".qb-grid")]});
  directory("desktop-company",{title:"Desktop companies",columns:["Business","Company reference"],setupLink:true,full:articles("desktop-app")});
  directory("online-company",{title:"Online companies",columns:["Business","Company reference"],setupLink:true,full:articles("online-app")});
  directory("sf-company",{title:"ShareFile businesses",columns:["Business","Company reference"],setupLink:true,full:articles("sf-app")});
  // These are context filters, not records. The actual multi-record queues
  // use table views; the original dependent fields and handlers remain intact.
  directory("doc-saved",{title:"Saved documents",columns:["Document","Review status"],refresh:"doc-refresh",createPanel:"doc-upload-panel",createLabel:"Document"});
  directory("approval-list",{title:"Submitted documents",columns:["Submitted","Status","Company reference"],refresh:"approval-refresh"});
  directory("sync-mapping",{title:"Linked master records",columns:["Type","Local name","Provider ID"],refresh:"sync-refresh",anchor:"sync-link-fields",createPanel:"sync-link-fields",createLabel:"Mapping"});
  directory("comm-channel",{title:"Registered channels",columns:["Provider","Identity","Status"],anchor:"comm-channel-create",createPanel:"comm-channel-create",createLabel:"Channel"});
  directory("company-select",{title:"Customer companies",columns:["Company"]});
  directory("member-select",{title:"Portal memberships",columns:["Member"]});
  directory("grant-select",{title:"Document access grants",columns:["Grant","Status"]});
  directory("saved-snapshot",{title:"Saved snapshots",columns:["Snapshot"]});
})();
