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
    if(spec.files)panel.classList.add("connect-document-directory");
    const isFolder=opt=>!!spec.files&&opt.dataset.itemKind==="folder";
    const isCopy=opt=>!!spec.files&&opt.dataset.itemKind==="copy";
    const openItem=opt=>isFolder(opt)?select.connectBrowseFolder?.(opt.dataset.folderId):isCopy(opt)?select.connectOpenCopy?.(opt.dataset.copyId):choose(opt.value,opt.textContent);
    const heading=node("div",undefined,"connect-record-heading");
    const headingText=node("div");
    const title=node("h2",spec.title), count=node("p","Loading records…");
    const existing=caption.closest("article")?.querySelector(":scope > h2");
    if(!spec.full&&existing&&!existing.id&&existing.textContent.trim().toLowerCase()===spec.title.toLowerCase())existing.hidden=true;
    count.setAttribute("aria-live","polite");headingText.append(title,count);heading.append(headingText);
    if(spec.files){
      const context=byId("doc-library")?.querySelector(".review-library-context");
      if(context){headingText.className="review-current-location";context.prepend(headingText);}
    }
    let detail=null,detailTitle=null,openNew=null,back=null;
    if(spec.full){
      const targets=spec.full(select).filter(Boolean);
      if(!targets.length)return;
      detail=node("div",undefined,"connect-record-detail");
      targets[0].before(panel,detail);
      const bar=node("div",undefined,"connect-record-detail-bar");
      detailTitle=node("h2","Record details");
      back=button("Back to list",()=>{detail.hidden=true;panel.hidden=false;if(id==="saved"||id==="md-company"||id==="sync-company"){const url=new URL(location.href);url.searchParams.delete("configuration");history.replaceState(null,"",url.pathname+url.search+url.hash);if(id==="md-company"||id==="sync-company"){select.value="";select.dispatchEvent(new Event("change",{bubbles:true}));}}render();});
      bar.append(detailTitle,back);detail.append(bar);
      for(const target of targets)detail.append(target);
      detail.hidden=true;
      select.connectShowDetail=value=>{const opt=Array.from(select.options).find(o=>o.value===value);if(!opt)return;detailTitle.textContent=opt.textContent;panel.hidden=true;detail.hidden=false;render();};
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
    }else if(spec.createDialog){
      const dialog=byId(spec.createDialog);
      if(dialog){
        openNew=button(spec.files?"+ Upload files":"+ New "+spec.createLabel,()=>{
          if(select.disabled||dialog.open)return;
          if(typeof select.connectOpenCreate==="function")select.connectOpenCreate();
        },"cta");
        openNew.setAttribute("aria-haspopup","dialog");openNew.setAttribute("aria-controls",dialog.id);
        if(spec.files){
          const group=node("div",undefined,"connect-document-heading-actions");
          const createFolder=byId("doc-new-folder");if(createFolder)group.append(createFolder);
          group.append(openNew);
          for(const id of ["doc-share-folder","doc-recycle-bin","doc-recent","doc-search-all"]){const control=byId(id);if(control)group.append(control);}
          for(const control of group.querySelectorAll("button")){
            const type=window.ConnectTableActions?.kind(control.textContent);
            if(type){control.dataset.toolbarAction=type;control.prepend(window.ConnectTableActions.icon(type));control.classList.add("connect-document-toolbar-button");}
          }
          const toolbar=byId("doc-folder-path")?.parentElement;
          if(toolbar){toolbar.append(group);toolbar.querySelector(":scope > .doc-actions:empty")?.remove();heading.hidden=true;}else heading.append(group);
        }else heading.append(openNew);
      }
    }else if(spec.createPanel){
      const create=byId(spec.createPanel);
      if(create){create.hidden=true;openNew=button("+ New "+spec.createLabel,()=>{create.hidden=!create.hidden;openNew.textContent=create.hidden?"+ New "+spec.createLabel:"Close "+spec.createLabel+" form";},"cta");heading.append(openNew);}
    }else if(spec.setupLink){
      const link=node("a","+ New configuration","cta");link.href="/connect-quickbooks";heading.append(link);
    }
    // Preferences contain column indices only, never record data or credentials.
    const defaults=spec.defaults||spec.columns.map((_,i)=>i);
    const storageKey="abenext-connect-list-columns:"+(spec.files?"file-explorer-v2":"v1")+":"+location.pathname+":"+id;
    function validColumns(value){
      if(!Array.isArray(value))return defaults.slice();
      const clean=[...new Set(value.filter(i=>Number.isInteger(i)&&i>=0&&i<spec.columns.length))];
      return clean.length?clean:defaults.slice();
    }
    let visible=defaults.slice();
    try{visible=validColumns(JSON.parse(localStorage.getItem(storageKey)));}catch(e){}
    function saveColumns(value){
      visible=validColumns(value);
      try{localStorage.setItem(storageKey,JSON.stringify(visible));}catch(e){}
      page=0;render();
    }
    const settings=button("List Settings",openSettings,"connect-list-settings");
    settings.title="Choose visible columns and their order";
    settings.setAttribute("aria-haspopup","dialog");
    function openSettings(){
      if(document.querySelector(".connect-list-settings-dialog"))return;
      const dialog=node("dialog",undefined,"connect-confirm-dialog connect-list-settings-dialog");
      const heading=node("h2","List Settings","connect-confirm-title");
      heading.id="connect-list-settings-title";
      dialog.setAttribute("aria-labelledby",heading.id);
      const description=node("p","Select fields and change their order. Your settings are saved in this browser.","connect-confirm-body");
      const list=node("div",undefined,"connect-list-settings-fields");
      const notice=node("p",undefined,"connect-list-feedback");notice.setAttribute("role","status");
      let order=[...visible,...spec.columns.map((_,i)=>i).filter(i=>!visible.includes(i))];
      let enabled=new Set(visible);
      function paint(){
        list.replaceChildren();
        for(const [position,index] of order.entries()){
          const row=node("div",undefined,"connect-list-settings-row");
          const label=node("label"),check=node("input");check.type="checkbox";check.checked=enabled.has(index);
          check.addEventListener("change",()=>{if(check.checked)enabled.add(index);else enabled.delete(index);notice.textContent="";});
          label.append(check,node("span",spec.columns[index]));
          function move(delta){
            const target=position+delta;if(target<0||target>=order.length)return;
            [order[position],order[target]]=[order[target],order[position]];paint();
            list.children[target]?.querySelector(delta<0?".connect-list-up":".connect-list-down")?.focus();
          }
          const up=button("↑",()=>move(-1),"connect-list-up"),down=button("↓",()=>move(1),"connect-list-down");
          up.setAttribute("aria-label","Move "+spec.columns[index]+" up");down.setAttribute("aria-label","Move "+spec.columns[index]+" down");
          up.disabled=position===0;down.disabled=position===order.length-1;
          row.append(label,up,down);list.append(row);
        }
      }
      const actions=node("div",undefined,"connect-confirm-actions");
      const reset=button("Reset to Default",()=>{enabled=new Set(defaults);order=[...defaults,...spec.columns.map((_,i)=>i).filter(i=>!defaults.includes(i))];notice.textContent="";paint();},"connect-ui-secondary");
      const cancel=button("Cancel",()=>dialog.close(),"connect-ui-secondary");
      const save=button("Save",()=>{const chosen=order.filter(i=>enabled.has(i));if(!chosen.length){notice.textContent="Select at least one field.";return;}saveColumns(chosen);dialog.close();},"connect-ui-primary");
      actions.append(reset,cancel,save);dialog.append(heading,description,list,notice,actions);
      document.body.append(dialog);
      dialog.addEventListener("close",()=>{dialog.remove();settings.focus();},{once:true});
      paint();
      if(typeof dialog.showModal==="function"){try{dialog.showModal();}catch(e){dialog.remove();}}
      else{dialog.remove();report("List Settings requires a browser with dialog support.");}
    }
    const filters=node("div",undefined,"connect-record-filters");
    const search=node("input");search.type="search";search.placeholder=spec.files?"Search files":"Search records";search.maxLength=140;
    search.setAttribute("aria-label","Search "+spec.title.toLowerCase());
    if(spec.files)search.placeholder="Search this folder…";
    const refresh=spec.refresh?button("Refresh",()=>byId(spec.refresh)?.click()):null;
    filters.classList.add("connect-desk-filters");
    const fields=spec.columns.slice(1).map((col,index)=>{
      const categorical=/^(provider|status|review status|type|document type|connection status|ocr status)$/i.test(col);
      const input=node(categorical?"select":"input");
      input.setAttribute("aria-label","Filter "+col);
      if(categorical)input.append(new Option("All "+col.toLowerCase(),""));
      else {input.type="search";input.maxLength=140;input.placeholder=col;}
      if(!spec.files||categorical||col==="Document type")filters.append(input);
      return {input,col,index:index+1,categorical};
    });
    filters.prepend(search);
    const clear=button("Clear",()=>{search.value="";fields.forEach(f=>f.input.value="");if(itemType)itemType.value="";favoriteOnly=false;panel.querySelector(".connect-document-favorites")?.setAttribute("aria-pressed","false");sort.value="default";page=0;render();},"connect-filter-clear");
    clear.title="Clear all filters";
    const sort=node("select");sort.setAttribute("aria-label","Sort records");
    sort.append(new Option("Default order","default"));
    spec.columns.forEach((col,i)=>{sort.append(new Option(col+" ↑",i+":asc"),new Option(col+" ↓",i+":desc"));});
    let itemType=null,viewMode="list",favoriteOnly=false;
    let favorites=new Set();
    const favoriteKey=opt=>opt.value;
    function toggleFavorite(opt){if(!select.disabled&&typeof select.connectFavorite==="function")select.connectFavorite(opt.value,!favorites.has(opt.value));}
    if(spec.files){
      itemType=node("select");itemType.setAttribute("aria-label","Item type");
      itemType.append(new Option("All items",""),new Option("Folders","folder"),new Option("Files","file"));
      filters.append(itemType);itemType.addEventListener("change",()=>{page=0;render();});
      const toggle=node("div",undefined,"connect-document-view-toggle");
      const list=button("☰",()=>setView("list")),grid=button("▦",()=>setView("grid"));
      list.title="List view";grid.title="Grid view";list.setAttribute("aria-label","List view");grid.setAttribute("aria-label","Grid view");
      function setView(mode){viewMode=mode;list.setAttribute("aria-pressed",String(mode==="list"));grid.setAttribute("aria-pressed",String(mode==="grid"));render();}
      list.setAttribute("aria-pressed","true");grid.setAttribute("aria-pressed","false");toggle.append(list,grid);
      const star=button("☆ Favorites",()=>{favoriteOnly=!favoriteOnly;star.setAttribute("aria-pressed",String(favoriteOnly));page=0;render();},"connect-document-favorites");
      star.setAttribute("aria-pressed","false");star.title="Saved favorites in this folder";
      filters.append(toggle,star);
    }
    filters.append(clear,settings,sort);if(refresh)filters.append(refresh);
    // Weak keys release cached metadata when the underlying list is refreshed.
    const partsCache=new WeakMap();
    function partsFor(opt){
      const raw=opt.dataset.listFields||"",label=opt.textContent;
      const cached=partsCache.get(opt);
      if(cached&&cached.raw===raw&&cached.label===label)return cached.parts;
      let parts;
      if(spec.metadata&&raw){
        try{const data=JSON.parse(raw);parts=spec.metadata.map(key=>String(data[key]??""));}catch(e){}
      }
      if(!parts){
        const split=label.split(spec.separator||" · ");
        parts=split.length<=spec.columns.length?split:[label];
      }
      partsCache.set(opt,{raw,label,parts});
      return parts;
    }
    const wrap=node("div",undefined,"accounting-table-wrap");
    const table=node("table",undefined,"accounting-table connect-record-table");
    if(spec.files)table.classList.add("connect-document-bulk-table");
    const selectedFiles=new Set();let pageFiles=[];
    const bulk=node("div",undefined,"connect-document-bulk");bulk.hidden=true;
    const bulkCount=node("span");const downloadSelected=button("Download ZIP",()=>select.connectBulkDownload?.([...selectedFiles]));
    const clearSelected=button("Clear selection",()=>{selectedFiles.clear();render();});bulk.append(bulkCount,downloadSelected,clearSelected);
    function selectionBox(opt){const box=node("input");box.type="checkbox";box.className="connect-row-check";box.checked=selectedFiles.has(opt.value);box.disabled=select.disabled||opt.disabled||isFolder(opt)||isCopy(opt);box.setAttribute("aria-label","Select "+partsFor(opt)[0]);box.addEventListener("change",()=>{if(box.checked)selectedFiles.add(opt.value);else selectedFiles.delete(opt.value);render();});return box;}
    const thead=node("thead"), header=node("tr");
    function renderHeader(){
      header.replaceChildren(...visible.map(i=>{
        const th=node("th",spec.columns[i]);
        if(spec.files){
          const asc=i+":asc",desc=i+":desc",current=sort.value;
          th.replaceChildren(button(spec.columns[i]+(current===asc?" ↑":current===desc?" ↓":""),()=>{sort.value=current===asc?desc:asc;page=0;render();},"connect-document-sort"));
          th.setAttribute("aria-sort",current===asc?"ascending":current===desc?"descending":"none");
        }
        return th;
      }),node("th","Actions"));
      if(spec.files){const th=node("th",undefined,"connect-select-cell"),box=node("input");box.type="checkbox";box.className="connect-row-check";box.setAttribute("aria-label","Select all files on this page");box.checked=pageFiles.length>0&&pageFiles.every(o=>selectedFiles.has(o.value));box.indeterminate=!box.checked&&pageFiles.some(o=>selectedFiles.has(o.value));box.disabled=select.disabled||!pageFiles.length;box.addEventListener("change",()=>{for(const o of pageFiles){if(box.checked)selectedFiles.add(o.value);else selectedFiles.delete(o.value);}render();});th.append(box);header.prepend(th);}
    }
    thead.append(header);
    const tbody=node("tbody");table.append(thead,tbody);wrap.append(table);
    const cards=node("div",undefined,"connect-document-grid");cards.hidden=true;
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
    if(spec.files){const tabs=node("div",undefined,"connect-document-tabs");tabs.append(node("span","Items"));panel.append(heading,tabs,filters,bulk,feedback,wrap,cards,empty,footer);}else panel.append(heading,filters,feedback,wrap,empty,footer);
    if(spec.files){emptyTitle.textContent="No items";emptyText.textContent="Upload a PDF or image to get started.";wrap.classList.add("connect-document-table");}
    let explorerContext="",renderFrame=null;
    function scheduleRender(){if(renderFrame===null)renderFrame=requestAnimationFrame(()=>{renderFrame=null;render();});}
    function render(){
      if(renderFrame!==null){cancelAnimationFrame(renderFrame);renderFrame=null;}
      window.ConnectTableActions?.closeFor?.(panel);
      if(spec.files&&explorerContext!==select.dataset.folderContext){explorerContext=select.dataset.folderContext;selectedFiles.clear();page=0;search.value="";fields.forEach(f=>f.input.value="");if(itemType)itemType.value="";favoriteOnly=false;panel.querySelector(".connect-document-favorites")?.setAttribute("aria-pressed","false");}
      if(spec.files){try{favorites=new Set(JSON.parse(select.dataset.favorites||"[]"));}catch(e){favorites=new Set();}}
      const all=Array.from(select.options).filter(o=>o.value!=="");
      if(spec.files){title.textContent=select.dataset.folderTitle||"Files";title.classList.add("connect-document-folder-title");}
      for(const field of fields){field.input.hidden=!visible.includes(field.index);if(field.input.hidden)field.input.value="";}
      if(sort.value!=="default"&&!visible.includes(Number(sort.value.split(":")[0])))sort.value="default";
      for(const option of sort.options){if(option.value!=="default")option.hidden=!visible.includes(Number(option.value.split(":")[0]));}
      const needle=search.value.trim().toLocaleLowerCase();
      for(const field of fields){
        if(!field.categorical)continue;
        const values=[...new Set(all.map(o=>partsFor(o)[field.index]).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
        const selected=field.input.value, signature=JSON.stringify(values);
        if(field.signature!==signature){field.input.replaceChildren(new Option("All "+field.col.toLowerCase(),""),...values.map(v=>new Option(v,v)));field.input.value=values.includes(selected)?selected:"";field.signature=signature;}
      }
      const filtered=fields.some(f=>f.input.value)||!!itemType?.value||favoriteOnly;
      const matched=all.filter(o=>{
        const parts=partsFor(o);
        return (!itemType?.value||itemType.value===(isFolder(o)?"folder":"file"))&&(!favoriteOnly||favorites.has(favoriteKey(o)))&&(!needle||parts.some(part=>String(part||"").toLocaleLowerCase().includes(needle)))&&fields.every(f=>!f.input.value||(f.categorical?parts[f.index]===f.input.value:String(parts[f.index]||"").toLocaleLowerCase().includes(f.input.value.trim().toLocaleLowerCase())));
      });
      if(sort.value!=="default"){
        const [index,direction]=sort.value.split(":");
        matched.sort((a,b)=>{
          if(isFolder(a)!==isFolder(b))return isFolder(a)?-1:1;
          const size=opt=>Number(opt.dataset.byteCount||0);
          const compared=spec.files&&spec.columns[Number(index)]==="Size"?size(a)-size(b):String(partsFor(a)[Number(index)]||"").localeCompare(String(partsFor(b)[Number(index)]||""),undefined,{numeric:true,sensitivity:"base"});
          return compared*(direction==="desc"?-1:1);
        });
      }
      const pageSize=25;
      page=Math.min(page,Math.max(0,Math.ceil(matched.length/pageSize)-1));
      pageFiles=spec.files?matched.slice(page*pageSize,(page+1)*pageSize).filter(o=>!isFolder(o)&&!isCopy(o)&&!o.disabled):[];
      if(spec.files){const available=new Set(pageFiles.map(o=>o.value));for(const id of selectedFiles)if(!available.has(id))selectedFiles.delete(id);bulk.hidden=!selectedFiles.size;bulkCount.textContent=selectedFiles.size+" selected";downloadSelected.disabled=select.disabled||selectedFiles.size>10||typeof select.connectBulkDownload!=="function";downloadSelected.title=selectedFiles.size>10?"Select up to 10 files":"Download up to 25 MiB as ZIP";clearSelected.disabled=select.disabled;}
      renderHeader();
      count.textContent=all.length+(spec.files?" item":" record")+(all.length===1?"":"s")+(needle||filtered?" · "+matched.length+" matching":"");
      tbody.replaceChildren();cards.replaceChildren();
      wrap.hidden=spec.files&&viewMode==="grid";cards.hidden=!spec.files||viewMode!=="grid";
      for(const opt of matched.slice(page*pageSize,(page+1)*pageSize)){
        const row=node("tr");
        if(opt.value===select.value)row.className="is-selected";
        const raw=opt.textContent;
        const parts=partsFor(opt);
        if(spec.files){const td=node("td",undefined,"connect-select-cell");if(!isFolder(opt)&&!isCopy(opt))td.append(selectionBox(opt));row.append(td);row.classList.toggle("connect-row-checked",selectedFiles.has(opt.value));}
        for(const i of visible){
          const cell=node("td");
          if(i===0){
            const link=button(parts[0]||raw,()=>openItem(opt),"connect-record-name");
            link.disabled=select.disabled||opt.disabled;
            if(spec.files){
              const file=node("span",undefined,"connect-document-file");
              const ext=String(parts[0]||"").split(".").pop().toLowerCase();
              const glyph=node("span",isFolder(opt)?"":ext==="pdf"?"PDF":(["png","jpg","jpeg"].includes(ext)?"IMG":"FILE"),isFolder(opt)?"review-folder-glyph":"connect-document-glyph");
              glyph.dataset.type=ext==="pdf"?"pdf":"image";glyph.setAttribute("aria-hidden","true");
              const star=button(favorites.has(favoriteKey(opt))?"★":"☆",()=>toggleFavorite(opt),"connect-document-star");
              star.disabled=select.disabled||opt.disabled||isCopy(opt);star.setAttribute("aria-label","Favorite "+parts[0]);star.setAttribute("aria-pressed",String(favorites.has(favoriteKey(opt))));
              link.title=parts[0]||raw;file.append(star,glyph,link);if(isCopy(opt)){const badge=node("small","Linked copy","connect-copy-label");file.append(badge);}cell.append(file);
            }else cell.append(link);
          }else if(spec.files&&/status/i.test(spec.columns[i])){
            const state=node("span",isFolder(opt)?"—":parts[i]||"Not run","connect-document-state");
            if(isFolder(opt))state.classList.add("is-folder");
            state.dataset.state=/approved|suggestions ready/i.test(parts[i])?"ready":/queued|processing|pending/i.test(parts[i])?"pending":/failed|rejected/i.test(parts[i])?"failed":"neutral";cell.append(state);
          }else cell.textContent=parts[i]||"—";
          row.append(cell);
        }
        const action=node("td"), open=button("Open",()=>openItem(opt));
        open.disabled=select.disabled||opt.disabled;action.className="connect-table-action-cell";const actions=[open];
        if(spec.files&&!isFolder(opt)&&typeof select.connectDownload==="function"){const download=button("Download",()=>select.connectDownload(isCopy(opt)?opt.dataset.copyId:opt.value,parts[0]||raw,isCopy(opt)));download.disabled=open.disabled;actions.push(download);}
        if(!isFolder(opt)&&!isCopy(opt)&&typeof select.connectDelete==="function"){const remove=button(spec.files?"Move to Recycle Bin":"Delete",()=>{report("");select.connectDelete(opt.value,raw,report);},"connect-menu-danger");remove.disabled=open.disabled;actions.push(remove);}
        if(spec.files&&!isFolder(opt)&&!isCopy(opt)&&typeof select.connectMove==="function"){
          const move=button("Move",()=>select.connectMove(opt.value,parts[0]||raw));move.disabled=open.disabled;actions.splice(actions.length-1,0,move);
        }
        if(spec.files&&!isCopy(opt)&&typeof select.connectRename==="function"){const rename=button("Rename",()=>select.connectRename(isFolder(opt)?opt.dataset.folderId:opt.value,parts[0]||raw,isFolder(opt)));rename.disabled=open.disabled;actions.splice(1,0,rename);}
        if(spec.files&&typeof select.connectCopy==="function"){
          const copy=button("Copy to…",()=>select.connectCopy(isFolder(opt)?opt.dataset.folderId:isCopy(opt)?opt.dataset.copyId:opt.value,parts[0]||raw,isFolder(opt),isCopy(opt)));
          copy.disabled=open.disabled;actions.splice(1,0,copy);
        }
        if(isCopy(opt)&&typeof select.connectRemoveCopy==="function"){
          const remove=button("Remove linked copy",()=>select.connectRemoveCopy(opt.dataset.copyId,parts[0]||raw),"connect-menu-danger");remove.disabled=open.disabled;actions.push(remove);
        }
        const more=window.ConnectTableActions?window.ConnectTableActions.create("Actions for "+raw,actions,{forceMenu:true}):open;more.disabled=open.disabled;action.append(more);
        row.append(action);
        if(!(spec.files&&viewMode==="grid"))tbody.append(row);
        if(spec.files&&viewMode==="grid"){
          const card=node("article",undefined,"connect-document-card");
          const title=node("div",undefined,"connect-document-card-title");
          const icon=node("span",isFolder(opt)?"":String(parts[0]).toLowerCase().endsWith(".pdf")?"PDF":"IMG",isFolder(opt)?"review-folder-glyph":"connect-document-glyph");
          if(!isFolder(opt))icon.dataset.type=String(parts[0]).toLowerCase().endsWith(".pdf")?"pdf":"image";
          const link=button(parts[0]||raw,()=>openItem(opt),"connect-record-name");link.disabled=open.disabled;title.append(icon,link);
          const star=button(favorites.has(favoriteKey(opt))?"★":"☆",()=>toggleFavorite(opt),"connect-document-star");star.disabled=select.disabled||opt.disabled||isCopy(opt);star.setAttribute("aria-label","Favorite "+parts[0]);star.setAttribute("aria-pressed",String(favorites.has(favoriteKey(opt))));title.append(star);
          const meta=node("p",isFolder(opt)?"Folder":[isCopy(opt)?"Linked copy":"",parts[1],parts[2]].filter(Boolean).join(" · "));
          if(!isFolder(opt)&&!isCopy(opt))title.prepend(selectionBox(opt));
          card.append(title,meta,action.firstChild);cards.append(card);
        }
      }
      empty.hidden=matched.length>0;
      emptyText.textContent=needle||filtered?"No matching records.":spec.files?"Create a folder or upload a document to get started.":"No records available."+(spec.newRecord?" Use New "+spec.newRecord+" to add one.":spec.setupLink?" Create a configuration in QuickBooks Setup first.":"");
      info.textContent=matched.length?(page*pageSize+1)+"–"+Math.min((page+1)*pageSize,matched.length)+" of "+matched.length:"0 records";
      prev.disabled=page===0;next.disabled=(page+1)*pageSize>=matched.length;
      if(openNew)openNew.disabled=select.disabled||(spec.files&&!byId("doc-company")?.value);
      if(detailTitle && !detail.hidden && select.value && select.selectedOptions.length)detailTitle.textContent=select.selectedOptions[0].textContent;
      if(refresh)refresh.disabled=select.disabled;
    }
    search.addEventListener("input",()=>{page=0;scheduleRender();});
    for(const f of fields)f.input.addEventListener(f.categorical?"change":"input",()=>{page=0;scheduleRender();});
    sort.addEventListener("change",()=>{page=0;render();});
    select.addEventListener("change",()=>render());
    new MutationObserver(scheduleRender).observe(select,{childList:true,subtree:true,attributes:true,attributeFilter:["disabled","label","selected","data-list-fields","data-favorites","data-folder-context","data-folder-title"]});
    render();
  }
  const articles=id=>()=>Array.from(byId(id).querySelector(":scope > section").children).filter(n=>n.matches("article,.qb-grid"));
  // Setup and connector pages open the selected company in a separate detail view.
  const qbFields=["business_name","provider","company_hint","frequency","sync_customers","sync_vendors","sync_accounts","sync_items","owner","creation","modified","name"];
  const qbLabels=["Business name","Provider","Company reference","Sync frequency","Sync customers","Sync vendors","Sync accounts","Sync items","Creator","Created on","Last modified","Configuration ID"];
  directory("saved",{title:"QuickBooks configurations",columns:qbLabels,metadata:qbFields,defaults:[0,1,2],separator:" — ",newRecord:"Configuration",full:()=>[byId("qb-app").querySelector(".qb-grid")]});
  directory("md-company",{title:"Master Data",columns:qbLabels,metadata:qbFields,defaults:[0,1,2],separator:" — ",full:()=>[byId("master-directory"),byId("master-create-panel"),byId("master-list-panel")]});
  directory("sf-company",{title:"ShareFile businesses",columns:["Business name","Company reference","Provider","ShareFile subdomain","Connection status","Folder name","Last modified"],metadata:["business_name","company_hint","provider","subdomain","connection_status","folder_name","sharefile_modified"],defaults:[0,1],setupLink:true,full:articles("sf-app")});
  directory("doc-saved",{title:"Files",files:true,columns:["Name","Size","Last modified","Creator","OCR status","Review status","Document type"],metadata:["original_name","size_label","modified","owner","ocr_status","review_status","document_type"],defaults:[0,1,2,3,4,5],refresh:"doc-refresh",createDialog:"doc-upload-panel",createLabel:"Document"});
  directory("approval-list",{title:"Submitted documents",columns:["Submitted","Status","Company reference","Review ID","Document ID","Draft revision","Reviewer","Submitted by","Decided by","Decided at","Decision note"],metadata:["submitted_at","status","configuration","name","draft","revision","reviewer","submitted_by","decided_by","decided_at","decision_note"],defaults:[0,1,2],refresh:"approval-refresh"});
  directory("sync-company",{title:"Master Synchronization",columns:qbLabels,metadata:qbFields,defaults:[0,1,2],separator:" — ",full:()=>[byId("sync-company-tools"),byId("sync-record-panel")]});
  directory("sync-mapping",{title:"Linked master records",columns:["Type","Local name","Provider ID","Provider","Configuration","Baseline name","Baseline version","Revision","Direction","Last action","Last snapshot","Mapping ID"],metadata:["kind","local_name","remote_id","provider","configuration","baseline_name","baseline_version","revision","direction","last_action","last_snapshot","name"],defaults:[0,1,2],refresh:"sync-refresh",anchor:"sync-link-fields",createPanel:"sync-link-fields",createLabel:"Mapping"});
  // Communications has its own channel inventory; do not mount a second list.
  directory("company-select",{title:"Customer companies",columns:["Company name","Configuration","Status","Customer ID","Company ID"],metadata:["company_name","configuration","enabled","customer","name"],defaults:[0]});
  directory("member-select",{title:"Portal memberships",columns:["Member","Status","Membership ID"],metadata:["member","enabled","name"],defaults:[0,1]});
  directory("grant-select",{title:"Document access grants",columns:["Document ID","Status","Assigned at","Grant ID"],metadata:["draft","grant_status","assigned_at","name"],defaults:[0,1]});
  directory("saved-snapshot",{title:"Saved snapshots",columns:["Captured at","Records","Added","Changed","Removed","Snapshot ID"],metadata:["captured_at","total","added","changed","removed","name"],defaults:[0,1,2,3]});
})();
