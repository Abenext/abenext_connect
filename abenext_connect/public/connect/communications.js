(() => {
 "use strict";
 const app=document.getElementById("communications-app");if(!app)return;
 const el=id=>document.getElementById(id),v=id=>el(id).value,base="/api/method/abenext_connect.communications.api.",customerBase="/api/method/abenext_connect.customer_api.";
 const liveTwilioBase="/api/method/abenext_connect.communications.live_twilio.";
 const webhookBase="/api/method/abenext_connect.communications.webhook_api.";
 const replyBase="/api/method/abenext_connect.communications.reply_api.",emailBase="/api/method/abenext_connect.communications.email_api.";
 const attachmentBase="/api/method/abenext_connect.communications.attachment_api.",deliveryBase="/api/method/abenext_connect.communications.delivery_api.";
 const autoBase="/api/method/abenext_connect.communications.email_schedule.",mediaBase="/api/method/abenext_connect.communications.media_api.",callBase="/api/method/abenext_connect.communications.call_handoff.",controlBase="/api/method/abenext_connect.communications.control_api.";
 const botBase="/api/method/abenext_connect.communications.bot_api.";
 const aiBase="/api/method/abenext_connect.communications.bot_ai_api.",consentBase="/api/method/abenext_connect.communications.consent_api.",sendBase="/api/method/abenext_connect.communications.send_api.";
 const extraBase="/api/method/abenext_connect.communications.provider_connection_api.";
 const extraCallbackBase="/api/method/abenext_connect.communications.extra_receive_api.";
 const workflowRoot=el("comm-channel-settings");
 const workflowSpecs=[
   ["signed","signed","Account connection","Save account and webhook signing credentials.","comm-webhook-save"],
   ["meta-media","meta","Meta media credentials","Configure the media access token.","comm-media-configure"],
   ["twilio-media","twilio","Twilio media credentials","Configure the API key and secret.","comm-twilio-media-save"],
   ["twilio-live","twilio","Live Twilio setup & verification","Verify one authorized incoming message.","comm-twilio-live-import"],
   ["extra","extra","Provider connection","Save credentials and check read-only API access.","comm-extra-save"],
   ["extra-callback","extraCallback","Receive callback settings","Configure authenticated incoming callbacks.","comm-extra-callback-save"],
   ["email-import","email","Import received email","Import an authorized received communication.","comm-email-import"],
   ["email-schedule","email","Email intake schedule","Configure and verify automatic intake.","comm-email-auto-save"]
 ];
 const workflowDefinitions=workflowSpecs.map(([key,group,title,description,id])=>({key,group,title,description,card:el(id)?.closest("article.doc-toolbar")}));
 // Leave the original forms in place if an asset or markup is missing.
 const channelProgress=workflowDefinitions.every(d=>d.card)&&window.ConnectServiceProgress?.createScoped
   ?window.ConnectServiceProgress.createScoped(workflowRoot,workflowDefinitions):null;
 function setupProgress(id,specs,options){
   const root=el(id),definitions=specs.map(([key,group,title,description,control])=>({key,group,title,description,card:el(control)?.closest("article.doc-toolbar")}));
   return root&&definitions.every(d=>d.card&&root.contains(d.card))&&new Set(definitions.map(d=>d.card)).size===definitions.length&&window.ConnectServiceProgress?.createScoped
     ?window.ConnectServiceProgress.createScoped(root,definitions,options):null;
 }
 const botProgress=setupProgress("comm-panel-bot",[
   ["bot","bot","Bot settings","Configure welcome, menu, handover and local preview.","comm-bot-save"],
   ["faq","bot","Business FAQs","Save public business questions and answers.","comm-ai-save"],
   ["interactive","bot","Interactive buttons & templates","Preview buttons or check approved Meta templates.","comm-interactive-preview"]
 ],{title:"Bot setup progress"});
 const integrationProgress=setupProgress("comm-panel-advanced",[
   ["rehearsal","all","Fictional inbox rehearsal","Test local sample messages.","comm-add"],
   ["attachments","all","Secure email attachments","Queue authorized attachments for private screening.","comm-attachment-submit"],
   ["delivery","all","Portal document delivery","Prepare delivery using an existing approved grant.","comm-delivery-prepare"],
   ["media","all","Received media","Review existing received media.","comm-media-list"],
   ["engage","all","Engage call handoff","Check calling readiness and prepare consent-based handoff.","comm-engage-status"],
   ["history","all","Communication history","Review current company communication records.","comm-unified-rows"],
   ["licensing","all","Licensing readiness","Inspect central grant status.","comm-license-rows"]
 ],{title:"Integration settings",sectionsOnly:true});
 let callbackGeneration=null;
 let extraGeneration=null,extraConfigured=false;
 const interactiveBase="/api/method/abenext_connect.communications.interactive_api.",conversationBase="/api/method/abenext_connect.communications.bot_conversation.";
 let knowledgeRevision=null;
 let busy=false,channels=[],botRevision=null,botState={opted_out:false,handed_over:false};

 // UI only: provider identities and all access decisions remain in the existing scoped APIs.
 const providerMarks={"whatsapp":"M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z","twilio":"M12 0C5.381-.008.008 5.352 0 11.971V12c0 6.64 5.359 12 12 12 6.64 0 12-5.36 12-12 0-6.641-5.36-12-12-12zm0 20.801c-4.846.015-8.786-3.904-8.801-8.75V12c-.014-4.846 3.904-8.786 8.75-8.801H12c4.847-.014 8.786 3.904 8.801 8.75V12c.015 4.847-3.904 8.786-8.75 8.801H12zm5.44-11.76c0 1.359-1.12 2.479-2.481 2.479-1.366-.007-2.472-1.113-2.479-2.479 0-1.361 1.12-2.481 2.479-2.481 1.361 0 2.481 1.12 2.481 2.481zm0 5.919c0 1.36-1.12 2.48-2.481 2.48-1.367-.008-2.473-1.114-2.479-2.48 0-1.359 1.12-2.479 2.479-2.479 1.361-.001 2.481 1.12 2.481 2.479zm-5.919 0c0 1.36-1.12 2.48-2.479 2.48-1.368-.007-2.475-1.113-2.481-2.48 0-1.359 1.12-2.479 2.481-2.479 1.358-.001 2.479 1.12 2.479 2.479zm0-5.919c0 1.359-1.12 2.479-2.479 2.479-1.367-.007-2.475-1.112-2.481-2.479 0-1.361 1.12-2.481 2.481-2.481 1.358 0 2.479 1.12 2.479 2.481z","meta":"M6.915 4.03c-1.968 0-3.683 1.28-4.871 3.113C.704 9.208 0 11.883 0 14.449c0 .706.07 1.369.21 1.973a6.624 6.624 0 0 0 .265.86 5.297 5.297 0 0 0 .371.761c.696 1.159 1.818 1.927 3.593 1.927 1.497 0 2.633-.671 3.965-2.444.76-1.012 1.144-1.626 2.663-4.32l.756-1.339.186-.325c.061.1.121.196.183.3l2.152 3.595c.724 1.21 1.665 2.556 2.47 3.314 1.046.987 1.992 1.22 3.06 1.22 1.075 0 1.876-.355 2.455-.843a3.743 3.743 0 0 0 .81-.973c.542-.939.861-2.127.861-3.745 0-2.72-.681-5.357-2.084-7.45-1.282-1.912-2.957-2.93-4.716-2.93-1.047 0-2.088.467-3.053 1.308-.652.57-1.257 1.29-1.82 2.05-.69-.875-1.335-1.547-1.958-2.056-1.182-.966-2.315-1.303-3.454-1.303zm10.16 2.053c1.147 0 2.188.758 2.992 1.999 1.132 1.748 1.647 4.195 1.647 6.4 0 1.548-.368 2.9-1.839 2.9-.58 0-1.027-.23-1.664-1.004-.496-.601-1.343-1.878-2.832-4.358l-.617-1.028a44.908 44.908 0 0 0-1.255-1.98c.07-.109.141-.224.211-.327 1.12-1.667 2.118-2.602 3.358-2.602zm-10.201.553c1.265 0 2.058.791 2.675 1.446.307.327.737.871 1.234 1.579l-1.02 1.566c-.757 1.163-1.882 3.017-2.837 4.338-1.191 1.649-1.81 1.817-2.486 1.817-.524 0-1.038-.237-1.383-.794-.263-.426-.464-1.13-.464-2.046 0-2.221.63-4.535 1.66-6.088.454-.687.964-1.226 1.533-1.533a2.264 2.264 0 0 1 1.088-.285z","vonage":"M9.279 11.617l-4.54-10.07H0l6.797 15.296a.084.084 0 0 0 .153 0zm9.898-10.07s-6.148 13.868-6.917 15.565c-1.838 4.056-3.2 5.07-4.588 5.289a.026.026 0 0 0 .004.052h4.34c1.911 0 3.219-1.285 5.06-5.341C17.72 15.694 24 1.547 24 1.547z","frappe":"M2.88 0C1.29 0 0 1.29 0 2.88v18.24C0 22.71 1.29 24 2.88 24h18.24c1.59 0 2.88-1.29 2.88-2.88V2.88C24 1.29 22.71 0 21.12 0H2.88zM8.4 6h8.024v2.111H8.4V6zm0 5.385h7.49v2.113h-4.93V18H8.4v-6.615z"};
 const providerBrand={"Meta WhatsApp":["meta","#0866ff"],"Twilio WhatsApp":["twilio","#f22f46"],"Vonage WhatsApp":["vonage","#141414"],"Frappe Email":["frappe","#0089ff"]};
 const svgNS="http://www.w3.org/2000/svg";
 function make(tag,value,cls){const e=document.createElement(tag);if(value!==undefined)e.textContent=value;if(cls)e.className=cls;return e;}
 function brand(provider){const info=providerBrand[provider]||["whatsapp","#168b48"],svg=document.createElementNS(svgNS,"svg"),path=document.createElementNS(svgNS,"path");svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");svg.classList.add("connect-provider-mark");path.setAttribute("fill",info[1]);path.setAttribute("d",providerMarks[info[0]]||providerMarks.whatsapp);svg.append(path);return svg;}
 const sectionInfo={inbox:["Messages","Read and review incoming WhatsApp messages and imported emails."],channels:["WhatsApp & Email Setup","Set up WhatsApp, Twilio and Email accounts for your selected company."],bot:["WhatsApp Bot","Manage your welcome message, menu, replies and business FAQs."],advanced:["Integration Settings","Manage history, media, call handoff, diagnostics and licensing readiness."]};
 let activeTab="inbox",channelView="list";
 const sections=Object.keys(sectionInfo);
 function updatePrimaryActions(){
   const hasCustomer=!!v("comm-customer"),hasCompany=!!v("comm-company");
   const noCompanies=hasCustomer&&!Array.from(el("comm-company").options).some(option=>!!option.value);
   const setupTab=activeTab!=="inbox";
   el("comm-new-channel").hidden=!setupTab||(activeTab==="channels"&&channelView==="create");
   el("comm-new-channel").disabled=busy;
   el("comm-add-company-link").hidden=!setupTab||!noCompanies||busy;
   el("comm-select-business").hidden=!setupTab||hasCompany||noCompanies||busy;
   el("comm-select-business").textContent=hasCustomer?"Choose company":"Choose customer";
 }
 function updateAccountPicker(){
   const picker=el("comm-active-channel"),label=el("comm-active-channel-label");
   label.hidden=activeTab==="inbox"||(activeTab==="channels"&&channelView==="create");
   const rows=channels.filter(row=>activeTab!=="bot"||row.provider!=="Frappe Email");
   const values=rows.map(row=>[row.name,row.provider+" · "+row.identity]);
   const signature=JSON.stringify(values);
   if(picker.dataset.options!==signature){
     picker.replaceChildren(new Option(activeTab==="bot"?"Select WhatsApp channel…":"Select saved channel…",""),...values.map(([name,text])=>new Option(text,name)));
     picker.dataset.options=signature;
   }
   picker.options[0].textContent=activeTab==="bot"?"Select WhatsApp channel…":"Select saved channel…";
   picker.value=rows.some(row=>row.name===v("comm-channel"))?v("comm-channel"):"";
   picker.disabled=busy||!v("comm-company")||!rows.length;
 }
 function switchTab(key,writeHistory=true){
   if(!Object.prototype.hasOwnProperty.call(sectionInfo,key))return;
   activeTab=key;
   if(key!=="channels"&&channelView==="create")channelView="list";
   for(const link of app.querySelectorAll("nav.connect-sidebar [data-connect-comm-tab]")){
     if(link.dataset.connectCommTab===key)link.setAttribute("aria-current","page");
     else link.removeAttribute("aria-current");
   }
   for(const section of sections)el("comm-panel-"+section).hidden=section!==key;
   const [title,description]=sectionInfo[key];
   el("comm-section-title").textContent=title;el("comm-section-crumb").textContent=title;el("comm-section-description").textContent=description;
   if(writeHistory&&location.hash!=="#"+key)history.pushState(null,"","#"+key);
   updatePrimaryActions();
   updateChannelView();
   updateAccountPicker();
 }
 function tabFromUrl(){const key=location.hash.slice(1);switchTab(Object.prototype.hasOwnProperty.call(sectionInfo,key)?key:"inbox",false);}
 // Sidebar is the sole workspace navigation; preserve hash URLs and shared state.
 for(const link of app.querySelectorAll("nav.connect-sidebar [data-connect-comm-tab]")){
   link.addEventListener("click",event=>{
     if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
     event.preventDefault();switchTab(link.dataset.connectCommTab);
     window.scrollTo({top:0,behavior:"auto"});
   });
 }
 window.addEventListener("popstate",tabFromUrl);window.addEventListener("hashchange",tabFromUrl);
 for(const b of app.querySelectorAll("[data-comm-go]"))b.addEventListener("click",()=>switchTab(b.dataset.commGo));
 el("comm-open-bot").addEventListener("click",()=>switchTab("bot"));
 el("comm-select-business").addEventListener("click",()=>{el("comm-business-panel").scrollIntoView({block:"center"});el(v("comm-customer")?"comm-company":"comm-customer").focus();});
 el("comm-new-channel").addEventListener("click",()=>{
   if(busy)return;
   if(!v("comm-company")){
     el("comm-status").textContent="Choose a customer and assigned company before adding a channel.";
     el("comm-business-panel").scrollIntoView({block:"center"});
     el(v("comm-customer")?"comm-company":"comm-customer").focus();
     return;
   }
   switchTab("channels");
   el("comm-identity").value="";el("comm-email").value="";
   channelView="create";updateChannelView();controls();
   el("comm-channel-create").querySelector("button[data-provider]")?.focus();
 });
 el("comm-active-channel").addEventListener("change",()=>{
   if(busy)return;
   const name=v("comm-active-channel");
   if(name&&!channels.some(row=>row.name===name))return;
   channelView=name?"detail":"list";
   el("comm-channel").value=name;
   el("comm-channel").dispatchEvent(new Event("change"));
 });
 function updateChannelView(){
   el("comm-channel-inventory").hidden=channelView!=="list";
   el("comm-channel-create").hidden=channelView!=="create";
   el("comm-channel-settings").hidden=channelView!=="detail"||!v("comm-channel");
   updateAccountPicker();
 }
 for(const id of ["comm-channel-back","comm-create-back"])el(id).addEventListener("click",()=>{
   if(busy)return;channelView="list";updateChannelView();updatePrimaryActions();
   el("comm-channel-search").focus();
 });
 tabFromUrl();
 for(const option of el("comm-provider").options){const b=make("button",undefined,"connect-provider-card");b.type="button";b.dataset.provider=option.value;b.append(brand(option.value),make("span",option.textContent));b.addEventListener("click",()=>{el("comm-provider").value=option.value;el("comm-provider").dispatchEvent(new Event("change"));});el("comm-provider-cards").append(b);}
 function channelFilterOptions(id,values,label){const field=el(id),previous=field.value;const unique=[...new Set(values.filter(Boolean))].sort();field.replaceChildren(new Option(label,""),...unique.map(value=>new Option(value,value)));field.value=unique.includes(previous)?previous:"";}
 const channelListSettings=window.ConnectTableActions.listSettings("channels",["Provider","Account / number","Setup status","Email account","Revision","Channel ID"],[0,1,2],()=>el("comm-channel-list").querySelector("table"));
 el("comm-channel-sort").before(channelListSettings.button);
 function renderChannelList(){
   const list=el("comm-channel-list");list.replaceChildren();
   channelFilterOptions("comm-channel-provider",channels.map(row=>row.provider),"All providers");
   channelFilterOptions("comm-channel-filter",channels.map(row=>row.adapter_status||"Saved"),"All statuses");
   const query=v("comm-channel-search").trim().toLowerCase(),provider=v("comm-channel-provider"),status=v("comm-channel-filter");
   const rows=channels.filter(row=>(!provider||row.provider===provider)&&(!status||(row.adapter_status||"Saved")===status)&&(!query||[row.provider,row.identity,row.adapter_status].join(" ").toLowerCase().includes(query)));
   const sort=v("comm-channel-sort");if(sort){const key=row=>sort==="status"?row.adapter_status||"Saved":row[sort]||"";rows.sort((a,b)=>String(key(a)).localeCompare(String(key(b)),undefined,{numeric:true}));}
   const wrap=make("div",undefined,"accounting-table-wrap"),table=make("table",undefined,"accounting-table connect-record-table"),head=make("thead"),header=make("tr"),body=make("tbody");
   for(const name of ["Provider","Account / number","Setup status","Email account","Revision","Channel ID","Actions"])header.append(make("th",name));head.append(header);
   for(const row of rows){
     const tr=make("tr");if(row.name===v("comm-channel"))tr.className="is-selected";
     const name=make("td"),label=make("span",undefined,"connect-channel-brand");label.append(brand(row.provider),make("span",row.provider));name.append(label);
     const action=make("td"),b=make("button","Open");b.type="button";b.disabled=busy;b.addEventListener("click",()=>{if(busy)return;channelView="detail";el("comm-channel").value=row.name;el("comm-channel").dispatchEvent(new Event("change"));});action.className="connect-table-action-cell";const remove=make("button","Delete","connect-menu-danger");remove.type="button";remove.disabled=busy;
     remove.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Delete unused channel "+row.provider+" · "+row.identity+"?"))return;const result=await rpc("delete_channel",{company_scope:v("comm-company"),channel:row.name,expected_revision:row.revision,confirmation:"DELETE_UNUSED_CONNECT_CHANNEL"},true);if(!result.deleted){el("comm-status").textContent=result.reason||"Deletion blocked.";return;}await loadChannels();el("comm-status").textContent="Channel deleted.";window.ConnectUI.notify("Unused channel deleted.","success");}));
     const more=window.ConnectTableActions?window.ConnectTableActions.create("Actions for "+row.provider+" "+row.identity,[b,remove]):b;more.disabled=busy;action.append(more);
     const identity=make("td"),link=make("button",row.identity||"Open account","connect-record-name");link.type="button";link.disabled=busy;link.addEventListener("click",()=>b.click());identity.append(link);
     tr.append(name,identity,make("td",row.adapter_status||"Saved"),make("td",row.email_account||""),make("td",String(row.revision??"")),make("td",row.name),action);body.append(tr);
   }
   table.append(head,body);wrap.append(table);list.append(wrap);channelListSettings.apply();
   if(!rows.length){
     const empty=make("div",undefined,"connect-list-empty"),symbol=make("span",undefined,"connect-list-empty-icon"),copy=make("div"),svg=document.createElementNS(svgNS,"svg"),path=document.createElementNS(svgNS,"path");
     symbol.setAttribute("aria-hidden","true");svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("fill","none");svg.setAttribute("stroke","currentColor");svg.setAttribute("stroke-width","1.7");svg.setAttribute("stroke-linejoin","round");path.setAttribute("d","M3 3h18v18H3z M3 9h18 M3 15h18 M12 3v18");svg.append(path);symbol.append(svg);
     copy.append(make("strong","No Data Found"),make("p",!v("comm-company")?"Choose or assign a company before adding channels.":channels.length?"No results match your search or filters.":"No channels yet. Use Add Channel above to get started."));
     empty.setAttribute("role","status");empty.append(symbol,copy);list.append(empty);
   }
   const count=make("p",rows.length+" of "+channels.length+" channels","connect-channel-count");list.append(count);
 }
 el("comm-channel-search").addEventListener("input",renderChannelList);
 for(const id of ["comm-channel-provider","comm-channel-filter","comm-channel-sort"])el(id).addEventListener("change",renderChannelList);
 el("comm-channel-clear").addEventListener("click",()=>{for(const id of ["comm-channel-search","comm-channel-provider","comm-channel-filter","comm-channel-sort"])el(id).value="";renderChannelList();});
 el("comm-company").addEventListener("change",()=>{for(const id of ["comm-channel-search","comm-channel-provider","comm-channel-filter","comm-channel-sort"])el(id).value="";});
 el("comm-customer").addEventListener("change",()=>{for(const id of ["comm-channel-search","comm-channel-provider","comm-channel-filter","comm-channel-sort"])el(id).value="";});
 function updateWorkspace(selected){
   const provider=selected?.provider||"",email=provider==="Frappe Email",twilio=provider==="Twilio WhatsApp",meta=provider==="Meta WhatsApp";
   for(const b of app.querySelectorAll("[data-provider]"))b.setAttribute("aria-pressed",String(b.dataset.provider===v("comm-provider")));
   const hasCustomer=!!v("comm-customer"), hasCompany=!!v("comm-company");
   const noCompanies=hasCustomer&&!Array.from(el("comm-company").options).some(option=>!!option.value);
   el("comm-company-help").hidden=busy||!noCompanies;
   updatePrimaryActions();
   if(!selected&&channelView==="detail")channelView="list";
   updatePrimaryActions();
   updateChannelView();
   el("comm-channel-state").textContent=selected?"Setup status: "+(selected.adapter_status||"Saved"):"";
   el("comm-open-bot").hidden=email;
   el("comm-channel-title").textContent=selected?provider+" · "+selected.identity:"Connection settings";
   el("comm-selected-context").textContent=selected?"Selected channel: "+provider+" · "+selected.identity:noCompanies?"Assign a company to this customer before adding a channel.":!hasCustomer?"Select a customer to get started.":!hasCompany?"Select a company to continue.":"No channel selected. Open Connections to choose one.";
   el("comm-bot-context").textContent=selected&&!email?"Bot channel: "+provider+" · "+selected.identity+". Load saved settings to edit.":"Select a saved WhatsApp channel above. Use Add Channel if you need another WhatsApp number.";
   el("comm-account-caption").textContent=twilio?"Twilio Account SID":"WhatsApp Business Account ID";
   el("comm-secret-caption").textContent=twilio?"Twilio Auth Token":"Meta app secret";
   el("comm-meta-token-field").hidden=!meta;
   const groups={signed:twilio||meta,meta,twilio,email,extra:!!selected&&!email&&!twilio&&!meta};
   for(const group of app.querySelectorAll("[data-comm-provider-group]"))group.hidden=!groups[group.dataset.commProviderGroup];
   const progressScope=v("comm-company")+":"+v("comm-channel");
   channelProgress?.update({...groups,extraCallback:groups.extra&&provider!=="Gupshup WhatsApp"},progressScope);
   botProgress?.update({bot:!!selected&&!email},progressScope);
   integrationProgress?.update({all:true},progressScope);
   el("comm-faq-add").disabled=busy||!selected||email||knowledgeRevision===null||el("comm-faq-list").children.length>=20;
   for(const control of el("comm-faq-list").querySelectorAll("input,textarea,button"))control.disabled=busy||!selected||email||knowledgeRevision===null;
   renderChannelList();
 }
 let conversationGroups=new Map(),openedConversation=null,inboxScope="";
 function clearConversations(){
   conversationGroups=new Map();openedConversation=null;inboxScope="";
   el("comm-conversation-list").replaceChildren(make("p","Select a company to view messages.","connect-empty-state"));
   el("comm-live-inbox").replaceChildren();el("comm-conversation-heading").textContent="Select a conversation";
   el("comm-inbox-count").textContent="";
 }
 function appendConversation(row,article){
   const key=JSON.stringify([row.channel,row.sender]);let group=conversationGroups.get(key);
   if(!group){group={sender:row.sender,provider:row.provider,channel:row.channel,articles:[],count:0,newCount:0,latest:row.recorded_at||"",preview:row.text||""};conversationGroups.set(key,group);}
   group.articles.push(article);group.count++;if(row.status==="New")group.newCount++;
   article.hidden=true;el("comm-live-inbox").append(article);
 }
 function renderConversations(){
   const list=el("comm-conversation-list"),needle=v("comm-inbox-search").trim().toLowerCase(),channel=v("comm-inbox-channel"),filter=v("comm-inbox-status");
   const groups=inboxScope===v("comm-company")?[...conversationGroups.entries()]:[];
   const entries=groups.filter(([,g])=>(!channel||g.channel===channel)&&
     (filter==="New"?g.newCount>0:filter==="Reviewed"?g.newCount===0:true)&&
     String(g.sender+" "+g.provider+" "+g.preview).toLowerCase().includes(needle));
   if(!entries.some(([key])=>key===openedConversation))openedConversation=entries[0]?.[0]||null;
   list.replaceChildren();
   for(const [key,g] of entries){
     const b=make("button",undefined,"connect-conversation-row");b.type="button";b.setAttribute("aria-pressed",String(key===openedConversation));
     const copy=make("span",undefined,"connect-conversation-copy");
     copy.append(make("strong",g.sender),make("small",g.provider+" · "+g.count+" message"+(g.count===1?"":"s")),make("small",g.preview.slice(0,100),"connect-conversation-preview"));
     b.append(brand(g.provider),copy);
     if(g.newCount)b.append(make("span",String(g.newCount),"connect-inbox-new-count"));
     b.disabled=busy;b.addEventListener("click",()=>{openedConversation=key;renderConversations();});list.append(b);
   }
   for(const [key,g] of conversationGroups)for(const article of g.articles)article.hidden=key!==openedConversation;
   const selected=conversationGroups.get(openedConversation);
   el("comm-conversation-heading").textContent=selected?selected.sender+" · "+selected.provider:"Select a conversation";
   el("comm-inbox-count").textContent=entries.length+" conversations · "+entries.reduce((n,[,g])=>n+g.newCount,0)+" new messages (loaded inbox)";
   if(!entries.length)list.append(make("p",needle||channel||filter?"No matching conversations.":v("comm-company")?"No verified incoming messages in the loaded inbox.":"Select a company first.","connect-empty-state"));
 }
 el("comm-inbox-search").addEventListener("input",renderConversations);
 for(const id of ["comm-inbox-channel","comm-inbox-status"])el(id).addEventListener("change",renderConversations);
 function addFaq(row={question:"",answer:""}){if(el("comm-faq-list").children.length>=20)return;const item=make("div",undefined,"connect-faq-row");for(const [key,title,kind,max] of [["question","Question","input",160],["answer","Answer","textarea",500]]){const label=make("label",title),field=make(kind);field.dataset.faqField=key;field.value=row[key]||"";field.maxLength=max;label.append(field);item.append(label);}const remove=make("button","Remove");remove.type="button";remove.addEventListener("click",()=>{item.remove();controls();});item.append(remove);el("comm-faq-list").append(item);}
 el("comm-faq-add").addEventListener("click",()=>{addFaq();controls();});
 function faqValues(){return Array.from(el("comm-faq-list").children,row=>Object.fromEntries(Array.from(row.querySelectorAll("[data-faq-field]"),field=>[field.dataset.faqField,field.value])));}

 async function rpc(method,data={},post=false,endpoint=base){
   const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
   let url=endpoint+method;
   if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
   else url+="?"+new URLSearchParams(data);
   const r=await window.ConnectUI.request(url,opts);if(!r.ok){
     if(endpoint===emailBase&&["received_candidates","import_received"].includes(method))throw Error("Email access not available. Check dedicated mailbox, current channel, email intake verification and required authorization.");
     throw Error("Request failed. Check selected company, channel ownership and sample fields.");
   }
   return (await r.json()).message;
 }
 function options(id,rows,label){el(id).replaceChildren(new Option("Select…",""),...rows.map(r=>new Option(label(r),r.name)));}
 function controls(){
   for(const node of app.querySelectorAll("button,input,select,textarea"))node.disabled=busy;
   el("comm-save").disabled=busy||!v("comm-company");
   el("comm-add").disabled=busy||!v("comm-company")||!v("comm-channel");
   el("comm-refresh").disabled=busy||!v("comm-company");
   const whatsapp=channels.some(r=>r.name===v("comm-channel")&&["Meta WhatsApp","Twilio WhatsApp"].includes(r.provider));
   for(const id of ["comm-webhook-load","comm-webhook-save","comm-webhook-disable","comm-webhook-account","comm-webhook-secret","comm-webhook-token","comm-webhook-requested"])el(id).disabled=busy||!whatsapp;
   el("comm-attachment-submit").disabled=busy||!v("comm-company")||!v("comm-attachment-source");
   el("comm-delivery-prepare").disabled=busy||!v("comm-company");
   const selected=channels.find(r=>r.name===v("comm-channel"));
   for(const id of ["comm-email-auto-request","comm-email-auto-status","comm-email-auto-save"])el(id).disabled=busy||!selected||selected.provider!=="Frappe Email";
   for(const id of ["comm-media-version","comm-media-token","comm-media-configure"])el(id).disabled=busy||!selected||selected.provider!=="Meta WhatsApp";
   for(const id of ["comm-twilio-media-key","comm-twilio-media-secret","comm-twilio-media-save","comm-twilio-live-sender","comm-twilio-live-sid","comm-twilio-live-import","comm-twilio-window-recipient","comm-twilio-window-url","comm-twilio-window-arm","comm-twilio-window-status","comm-twilio-window-stop"])el(id).disabled=busy||!selected||selected.provider!=="Twilio WhatsApp";
   el("comm-call-prepare").disabled=busy||!v("comm-company")||!v("comm-call-member");
   const emailSelected=!!selected&&selected.provider==="Frappe Email";
   el("comm-email-list").disabled=busy||!emailSelected;
   el("comm-email-source").disabled=busy||!emailSelected;
   el("comm-email-import").disabled=busy||!emailSelected||!v("comm-email-source");
   const extra=!!selected&&["360dialog WhatsApp","Gupshup WhatsApp","Infobip WhatsApp","Vonage WhatsApp","Sinch WhatsApp"].includes(selected.provider);
   const extraCallback=extra&&selected.provider!=="Gupshup WhatsApp";
   el("comm-extra-callback-load").disabled=busy||!extraCallback;
   for(const id of ["comm-extra-callback-save","comm-extra-callback-user","comm-extra-callback-secret","comm-extra-callback-requested"])el(id).disabled=busy||!extraCallback||callbackGeneration===null;
   el("comm-extra-load").disabled=busy||!extra;
   el("comm-extra-save").disabled=busy||!extra||extraGeneration===null;
   el("comm-extra-secret").disabled=busy||!extra||extraGeneration===null;
   el("comm-extra-test").disabled=busy||!extra||!extraConfigured;
   el("comm-template-check").disabled=busy||!selected||selected.provider!=="Meta WhatsApp";
   el("comm-interactive-preview").disabled=busy||!selected||selected.provider==="Frappe Email";
   const botSelected=!!selected&&selected.provider!=="Frappe Email";
   el("comm-bot-load").disabled=busy||!botSelected;
   el("comm-ai-load").disabled=busy||!botSelected;
   for(const id of ["comm-ai-save","comm-ai-test","comm-ai-knowledge"])el(id).disabled=busy||!botSelected||knowledgeRevision===null;
   for(const id of ["comm-bot-save","comm-bot-add","comm-bot-test","comm-bot-reset","comm-bot-name","comm-bot-language","comm-bot-welcome","comm-bot-fallback","comm-bot-handover","comm-bot-input"])el(id).disabled=busy||!botSelected||botRevision===null;
   el("comm-provider-status").textContent=v("comm-provider")==="Frappe Email"?"Choose an existing dedicated Email Account.":v("comm-provider")==="Meta WhatsApp"?"Enter your Meta phone number ID.": "Enter your WhatsApp number in international format, starting with +.";
   el("comm-identity-caption").textContent=v("comm-provider")==="Meta WhatsApp"?"Meta phone number ID":"WhatsApp number (E.164)";
   el("comm-email-label").hidden=v("comm-provider")!=="Frappe Email";
   el("comm-identity-label").hidden=v("comm-provider")==="Frappe Email";
   updateWorkspace(selected);renderConversations();
 }
 async function perform(fn){if(busy)return;busy=true;const finish=window.ConnectUI.begin();controls();try{el("comm-status").textContent="";await fn();if(!el("comm-status").textContent&&v("comm-company"))el("comm-status").textContent="Request completed. Check the specific operation status.";}catch(e){window.ConnectUI.notify(e.message);el("comm-status").textContent=e.message;}finally{finish();busy=false;controls();}}
 function filterOutbox(){
   const status=v("comm-outbox-status"),query=v("comm-outbox-search").trim().toLowerCase();
   const rows=[...el("comm-outbox").children];let visible=0;
   for(const row of rows){row.hidden=!!((status&&row.dataset.deliveryState!==status)||(query&&!String(row.dataset.search||"").includes(query)));if(!row.hidden)visible++;}
   el("comm-outbox-count").textContent=visible+" of "+rows.length+" loaded replies";
 }
 el("comm-outbox-status").addEventListener("change",filterOutbox);
 el("comm-outbox-search").addEventListener("input",filterOutbox);
 async function loadInbox(){
   const prior=inboxScope===v("comm-company")?openedConversation:null;
   clearConversations();inboxScope=v("comm-company");openedConversation=prior;
   const target=el("comm-inbox"),live=el("comm-live-inbox"),outbox=el("comm-outbox"),emails=el("comm-imported-email");target.replaceChildren();live.replaceChildren();outbox.replaceChildren();emails.replaceChildren();el("comm-outbox-count").textContent="";
   el("comm-attachment-history").replaceChildren();el("comm-delivery-history").replaceChildren();options("comm-attachment-source",[],r=>r.subject);
   clearExtended();el("comm-bot-turn-history").replaceChildren();
   if(!v("comm-company"))return;
   for(const row of await rpc("history",{company_scope:v("comm-company")},false,conversationBase)){const p=document.createElement("p");p.textContent=row.action+" · "+row.state+" · "+row.reply;
     if(row.state==="Open"&&["Menu","Reply","Portal guidance","FAQ draft"].includes(row.action)&&row.reply){const note=document.createElement("input");note.placeholder="Recorded recipient consent reference";note.maxLength=240;const approve=document.createElement("button");approve.textContent="Approve bot reply";approve.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Approve this exact bot draft for the reply outbox? Nothing is sent yet."))return;await rpc("approve_reply",{company_scope:v("comm-company"),turn:row.name,consent_note:note.value,confirmation:"APPROVE_LIVE_BOT_REPLY"},true,conversationBase);await loadInbox();}));p.append(" ",note,approve);}el("comm-bot-turn-history").append(p);}
   for(const row of await rpc("inbox",{company_scope:v("comm-company")},false,webhookBase)){
     const article=document.createElement("article"),heading=document.createElement("h3"),text=document.createElement("p"),meta=document.createElement("small");
     heading.textContent=row.sender+" · "+row.provider;meta.textContent=row.status+" · "+(row.recorded_at||"")+" · "+row.source;text.textContent=row.text;
     article.append(heading,meta,text);
     if(row.status==="New"){const b=document.createElement("button");b.textContent="Mark reviewed";b.addEventListener("click",()=>perform(async()=>{await rpc("mark_reviewed",{company_scope:v("comm-company"),message:row.name},true,webhookBase);await loadInbox();}));article.append(b);}
     const reply=document.createElement("textarea"),note=document.createElement("input"),button=document.createElement("button");
     reply.placeholder="Draft reply";reply.maxLength=1600;note.placeholder="Documented consent reference";note.maxLength=240;button.textContent="Prepare blocked reply";
     button.addEventListener("click",()=>perform(async()=>{
       if(!await window.ConnectUI.confirm("Confirm documented recipient consent and local draft only. No send."))return;
       await rpc("prepare",{company_scope:v("comm-company"),inbound:row.name,body:reply.value,consent_note:note.value,consent:true},true,replyBase);await loadInbox();
     }));
     function consentButton(granted){const b=document.createElement("button");b.textContent=granted?"Record documented consent":"Revoke consent";b.addEventListener("click",()=>perform(async()=>{
       if(!await window.ConnectUI.confirm(granted?"Confirm independently documented recipient consent.":"Confirm recipient opt-out or revocation."))return;
       await rpc("update",{company_scope:v("comm-company"),channel:row.channel,recipient:row.sender,granted,evidence:note.value,confirmation:"CONFIRM_DOCUMENTED_RECIPIENT_CONSENT_STATE"},true,consentBase);
       el("comm-status").textContent=granted?"Consent recorded for up to 24 hours.":"Consent revoked.";
     }));return b;}
     const botButton=document.createElement("button");botButton.textContent="Prepare bot review draft";botButton.addEventListener("click",()=>perform(async()=>{await rpc("prepare",{company_scope:v("comm-company"),inbound:row.name,confirmation:"PREPARE_LOCAL_BOT_TURN_ONLY"},true,conversationBase);await loadInbox();}));const actions=make("details",undefined,"connect-message-actions");actions.append(make("summary","Reply & consent"),reply,note,button,consentButton(true),consentButton(false),botButton);article.append(actions);appendConversation(row,article);
   }
   renderConversations();
   const replyRows=await rpc("outbox",{company_scope:v("comm-company")},false,replyBase);
   for(const row of replyRows){
     const p=document.createElement("article");p.className="doc-toolbar";p.dataset.deliveryState=row.delivery_state;p.dataset.search=(row.recipient+" "+row.provider+" "+row.body).toLowerCase();
     p.append(make("strong",row.recipient+" · "+row.provider),make("p",row.body),make("small",row.delivery_state+" · "+row.prepared_at),make("p","Provider: "+(row.provider_status||"Not recorded")+" · Journal: "+(row.journal_state||"Not recorded")));
     if(row.delivery_state==="Review required")p.append(make("p","Review the existing operation. Do not resend an uncertain result."));
     if(row.commissioning_send_enabled&&!row.dispatch_enabled){const b=document.createElement("button");b.textContent="Send live reply";b.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Send this exact approved WhatsApp reply to "+row.recipient+"? Provider charges may apply."))return;await rpc("send_reply",{company_scope:v("comm-company"),draft:row.name,confirmation:"AUTHORIZE_ONE_COMMISSIONING_REPLY"},true,liveTwilioBase);await loadInbox();}));p.append(" ",b);}
     if(row.dispatch_enabled){const b=document.createElement("button");b.textContent="Send one approved reply";b.addEventListener("click",()=>perform(async()=>{if(!await window.ConnectUI.confirm("Send this exact consented reply to "+row.recipient+"? Provider charges may apply."))return;await rpc("send",{company_scope:v("comm-company"),draft:row.name,confirmation:"AUTHORIZE_ONE_CONSENTED_WHATSAPP_REPLY"},true,row.provider==="360dialog WhatsApp"?"/api/method/abenext_connect.communications.extra_send_api.":sendBase);await loadInbox();}));p.append(" ",b);}
     if(row.delivery_refresh_enabled){const b=document.createElement("button");b.textContent="Refresh Twilio delivery";b.addEventListener("click",()=>perform(async()=>{await rpc("refresh_twilio_delivery",{company_scope:v("comm-company"),draft:row.name},true,sendBase);await loadInbox();}));p.append(" ",b);}outbox.append(p);
   }
   filterOutbox();
   const imported=await rpc("inbox",{company_scope:v("comm-company")},false,emailBase);
   options("comm-attachment-source",imported,r=>r.subject+" · "+r.sender);
   for(const row of imported){
     const article=document.createElement("article"),heading=document.createElement("h3"),p=document.createElement("p");
     heading.textContent=row.subject+" · "+row.sender;p.textContent=row.text;article.append(heading,p);emails.append(article);
   }
   for(const row of await rpc("history",{company_scope:v("comm-company")},false,attachmentBase)){
     const p=document.createElement("p");p.textContent=row.filename+" · "+row.status+(row.draft?" · Draft "+row.draft:"");el("comm-attachment-history").append(p);
   }
   for(const row of await rpc("history",{company_scope:v("comm-company")},false,deliveryBase)){
     const p=document.createElement("p");p.textContent=row.recipient_user+" · "+row.status+" · "+row.draft;el("comm-delivery-history").append(p);
   }
   for(const row of await rpc("inbox",{company_scope:v("comm-company")})){
     const article=document.createElement("article"),heading=document.createElement("h3"),text=document.createElement("p"),meta=document.createElement("small");
     heading.textContent=row.sender+" · "+row.reference;meta.textContent=row.status+" · Synthetic sample";text.textContent=row.text;
     article.append(heading,meta,text);
     if(row.status==="New"){const b=document.createElement("button");b.textContent="Mark reviewed";b.addEventListener("click",()=>perform(async()=>{await rpc("mark_reviewed",{company_scope:v("comm-company"),sample:row.name},true);await loadInbox();}));article.append(b);}
     target.append(article);
   }
   await loadExtended();
 }
 async function loadChannels(){
   clearConversations();channels=[];options("comm-channel",[],r=>r.provider);clearWebhook();clearChannelDetails();
   for(const id of ["comm-inbox","comm-outbox","comm-imported-email","comm-bot-turn-history","comm-attachment-history","comm-delivery-history"])el(id).replaceChildren();
   options("comm-attachment-source",[],r=>r.subject);clearExtended();
   el("comm-inbox-search").value="";el("comm-inbox-status").value="";el("comm-outbox-search").value="";el("comm-outbox-status").value="";el("comm-outbox-count").textContent="";
   el("comm-inbox-channel").replaceChildren(new Option("All channels",""));
   const rows=v("comm-company")?await rpc("channels",{company_scope:v("comm-company")}):[];
   el("comm-inbox-channel").append(...rows.filter(r=>r.provider!=="Frappe Email").map(r=>new Option(r.provider+" · "+r.identity,r.name)));
   channels=rows;options("comm-channel",rows,r=>r.provider+" · "+r.identity+" · "+r.adapter_status);clearWebhook();clearChannelDetails();
   el("comm-channels").textContent=rows.length+" saved channels. Connection verification is separate.";channelView="list";updateChannelView();
   await loadInbox();
 }
 el("comm-customer").addEventListener("change",()=>perform(async()=>{options("comm-company",v("comm-customer")?await rpc("companies",{customer:v("comm-customer")},false,customerBase):[],r=>r.company_name);await loadChannels();}));
 el("comm-company").addEventListener("change",()=>perform(loadChannels));
 el("comm-provider").addEventListener("change",controls);el("comm-channel").addEventListener("change",()=>{clearWebhook();clearChannelDetails();controls();perform(loadSavedChannelSettings);});
 async function loadSavedChannelSettings(){
   const row=channels.find(r=>r.name===v("comm-channel"));if(!row)return;
   const scope=selection(),jobs=[];
   const add=(label,method,base,render)=>jobs.push({label,method,base,render});
   if(row.provider==="Frappe Email")add("Email schedule","status",autoBase,showSchedule);
   else{
     add("Bot settings","load",botBase,renderBot);
     if(["Meta WhatsApp","Twilio WhatsApp"].includes(row.provider))add("Webhook","status",webhookBase,renderWebhook);
     else{
       add("Provider settings","load",extraBase,showExtra);
       if(row.provider!=="Gupshup WhatsApp")add("Callback settings","status",extraCallbackBase,showExtraCallback);
     }
   }
   const failed=[];
   for(const job of jobs){try{job.render(await rpc(job.method,scope,false,job.base));}catch(e){failed.push(job.label);}}
   if(failed.length)el("comm-status").textContent="Saved settings unavailable: "+failed.join(", ")+". Use Load to retry.";
 }
 el("comm-save").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm this test channel belongs to the selected company. No provider connection."))return;
   await rpc("configure",{company_scope:v("comm-company"),provider:v("comm-provider"),identity:v("comm-provider")==="Frappe Email"?"":v("comm-identity"),email_account:v("comm-provider")==="Frappe Email"?v("comm-email"):"",confirmation:"CONFIRM_TEST_CHANNEL_OWNERSHIP"},true);await loadChannels();
 }));
 el("comm-add").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm all message content is fictional."))return;
   await rpc("create_sample",{company_scope:v("comm-company"),channel:v("comm-channel"),reference:v("comm-ref"),sender:v("comm-sender"),text:v("comm-text"),confirmation:"FICTIONAL_LOCAL_SAMPLE_ONLY"},true);await loadInbox();
 }));
 function clearWebhook(){channelProgress?.reset();for(const id of ["comm-webhook-url","comm-webhook-account","comm-webhook-secret","comm-webhook-token"])el(id).value="";el("comm-webhook-requested").checked=false;el("comm-webhook-status").textContent="";}
 function renderWebhook(result){channelProgress?.set("signed",result.configured===true,result.configured?"Signing credentials saved · live delivery not verified":"Not configured");el("comm-webhook-url").value=result.callback_url;el("comm-webhook-account").value=result.provider_account;el("comm-webhook-requested").checked=result.requested;el("comm-webhook-status").textContent=(result.configured?"Signing configuration saved":"Not configured")+" · "+(result.receive_enabled?"Receive permitted by gates; provider delivery not verified":"Receive blocked by licensing or verification");}
 el("comm-engage-status").addEventListener("click",()=>perform(async()=>{
   const state=await rpc("engage_status",{},false,callBase);
   el("comm-engage-open").hidden=!state.installed;
   const result=el("comm-engage-result");
   result.textContent=!state.installed?"Engage is not installed on this site.":state.status_unavailable?"Engage runtime status unavailable.":state.stop_requested?"Engage operator stop requested.":state.live_enabled&&state.dispatch_available?"Engage reports matching live runtime; use its own operator controls.":"Engage live dispatch not confirmed.";
   const checks=el("comm-engage-checks");checks.replaceChildren();
   if(state.installed&&!state.status_unavailable){
     for(const [label,value] of [["Saved calling configuration",state.configuration_saved],["Incoming calls configured",state.incoming_configured],["Outgoing calls configured",state.outgoing_configured],["Matching live runtime",state.runtime_matches_configuration],["Live dispatch reported",state.dispatch_available]]){
       const line=make("p");line.append(make("strong",label+": "),document.createTextNode(value===true?"Yes":"Not confirmed"));checks.append(line);
     }
     checks.append(make("p","Site-level status only. Customer-specific call mapping and Connect dialing are unavailable."));
   }
 }));
 function selection(){return {company_scope:v("comm-company"),channel:v("comm-channel")};}
 el("comm-webhook-load").addEventListener("click",()=>perform(async()=>renderWebhook(await rpc("status",selection(),false,webhookBase))));
 el("comm-webhook-save").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm exact provider account and channel ownership. No outgoing messages."))return;
   try{renderWebhook(await rpc("configure",{...selection(),provider_account:v("comm-webhook-account"),signing_secret:v("comm-webhook-secret"),verify_token:v("comm-webhook-token"),requested:el("comm-webhook-requested").checked,confirmation:"CONFIRM_WHATSAPP_ACCOUNT_OWNERSHIP"},true,webhookBase));}
   finally{el("comm-webhook-secret").value="";el("comm-webhook-token").value="";}
 }));
 el("comm-webhook-disable").addEventListener("click",()=>perform(async()=>renderWebhook(await rpc("disable",selection(),true,webhookBase))));
 async function loadReceivedEmails(){
   options("comm-email-source",[],r=>r.subject);
   el("comm-email-list-status").textContent="Checking received email in the selected account…";
   try{
     const data=await rpc("received_candidates",{...selection(),confirmation:"CONFIRM_DEDICATED_MAILBOX_AND_MESSAGE_OWNERSHIP"},true,emailBase);
     for(const row of data.rows){
       const option=new Option((row.subject||"(No subject)")+" · "+row.sender+" · "+row.received_at+" · "+row.status,row.name);
       option.disabled=row.status!=="Ready to import";el("comm-email-source").append(option);
     }
     el("comm-email-list-status").textContent=data.rows.length+" eligible plain-text messages from "+data.checked+" recent records"+(data.limited?" (latest 50)":"")+". Already imported messages cannot be selected.";
   }catch(error){el("comm-email-list-status").textContent=error.message;throw error;}
 }
 el("comm-email-list").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm this dedicated mailbox belongs to the selected company. List recent received email metadata only."))return;
   await loadReceivedEmails();
 }));
 el("comm-email-source").addEventListener("change",controls);
 el("comm-email-import").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm this dedicated mailbox and exact message belong to the selected company. Plain text only."))return;
   await rpc("import_received",{company_scope:v("comm-company"),channel:v("comm-channel"),communication:v("comm-email-source"),confirmation:"CONFIRM_DEDICATED_MAILBOX_AND_MESSAGE_OWNERSHIP"},true,emailBase);channelProgress?.set("email-import",true,"Authorized import request completed");el("comm-email-source").selectedOptions[0].disabled=true;el("comm-email-source").value="";el("comm-email-list-status").textContent="Email imported. Reload received emails to refresh statuses.";await loadInbox();
 }));
 el("comm-attachment-source").addEventListener("change",controls);
 el("comm-attachment-submit").addEventListener("click",()=>perform(async()=>{
   const file=el("comm-attachment-file").files[0];if(!file||file.size<1||file.size>5*1024*1024)throw Error("Select a PDF, PNG or JPEG up to 5 MiB.");
   if(!await window.ConnectUI.confirm("Confirm this exact file belongs to the selected imported email and is authorized for private processing."))return;
   const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=()=>reject(Error("Unable to read file"));reader.readAsDataURL(file);});
   await rpc("submit",{company_scope:v("comm-company"),email_import:v("comm-attachment-source"),filename:file.name,content_base64:encoded,confirmation:"CONFIRM_EXACT_AUTHORIZED_EMAIL_ATTACHMENT"},true,attachmentBase);
   el("comm-attachment-file").value="";await loadInbox();
 }));
 el("comm-delivery-prepare").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm this existing grant is for the intended authenticated portal recipient. No send."))return;
   await rpc("prepare",{company_scope:v("comm-company"),grant:v("comm-delivery-grant"),confirmation:"CONFIRM_AUTHENTICATED_PORTAL_RECIPIENT"},true,deliveryBase);await loadInbox();
 }));
 function clearExtended(){
   for(const id of ["comm-media-list","comm-call-list","comm-unified-rows","comm-license-rows"])el(id).replaceChildren();
   el("comm-license-status").textContent="";options("comm-call-member",[],r=>r.member);el("comm-call-detail").replaceChildren();el("comm-call-detail").hidden=true;el("comm-call-history-status").textContent="";
 }
 function clearChannelDetails(){
   options("comm-email-source",[],r=>r.subject);el("comm-email-list-status").textContent="";
   el("comm-email-auto-request").checked=false;el("comm-email-auto-result").textContent="";
   el("comm-twilio-window-recipient").value="";el("comm-twilio-window-url").value="";el("comm-twilio-window-result").textContent="";
   el("comm-twilio-live-sender").value="";el("comm-twilio-live-sid").value="";el("comm-twilio-live-status").textContent="";
   clearExtra();el("comm-media-token").value="";el("comm-media-version").value="";el("comm-twilio-media-key").value="";el("comm-twilio-media-secret").value="";clearBot();
 }
 function cells(container,values){const tr=document.createElement("tr");for(const value of values){const td=document.createElement("td");td.textContent=value;tr.append(td);}el(container).append(tr);}
 async function loadExtended(){
   if(!v("comm-company"))return;
   const scope={company_scope:v("comm-company")};
   const prev=v("comm-call-member");
   options("comm-call-member",(await rpc("members",scope,false,customerBase)).filter(r=>r.enabled),r=>r.member);el("comm-call-member").value=prev;
   for(const row of await rpc("history",scope,false,mediaBase)){
     const p=document.createElement("p");p.textContent=row.filename+" · "+row.status+(row.draft?" · "+row.draft:"");
     if(row.status==="Received"){const b=document.createElement("button");b.textContent="Queue verified download";b.addEventListener("click",()=>perform(async()=>{
       if(!await window.ConnectUI.confirm("Confirm authorized download of the signed media receipt. File must pass isolated screening."))return;
       await rpc("queue",{...scope,receipt:row.name,confirmation:row.provider==="Twilio WhatsApp"?"CONFIRM_AUTHORIZED_TWILIO_MEDIA":"CONFIRM_AUTHORIZED_META_MEDIA"},true,mediaBase);await loadInbox();
     }));p.append(" ",b);}el("comm-media-list").append(p);
   }
   const handoffs=await rpc("history",scope,false,callBase);
   const callList=el("comm-call-list");callList.replaceChildren();el("comm-call-detail").replaceChildren();el("comm-call-detail").hidden=true;
   el("comm-call-history-status").textContent=handoffs.some(row=>row.call_history_available)?"Exact outgoing call linking available for review.":"Live call linking requires verified integration and scoped authorization.";
   if(!handoffs.length)callList.append(make("p","No local call handoffs."));
   else{
     const wrap=make("div",undefined,"accounting-table-wrap"),table=make("table",undefined,"accounting-table");
     const header=table.createTHead().insertRow();
     for(const title of ["Recipient","Phone","Purpose","Prepared","Status","Actions"])header.append(make("th",title));
     const body=table.createTBody();
     for(const row of handoffs){
       const tr=body.insertRow();
       for(const value of [row.recipient_user,row.phone,row.purpose,row.prepared_at,row.status])tr.append(make("td",String(value||"")));
       const cell=tr.insertCell();
       if(row.status==="Prepared - blocked"&&row.call_history_available){
         const reference=make("input");reference.placeholder="out:…";reference.maxLength=36;reference.setAttribute("aria-label","Exact Engage outgoing request");
         const link=make("button","Link call");link.type="button";
         link.addEventListener("click",()=>perform(async()=>{
           if(!/^out:[a-f0-9]{32}$/.test(reference.value.trim()))throw Error("Enter exact outgoing request reference from Engage history.");
           if(!await window.ConnectUI.confirm("Confirm this completed call belongs to this customer and recipient. Link the exact reference only."))return;
           await rpc("link_call",{...scope,handoff:row.name,request:reference.value.trim(),confirmation:"LINK_EXACT_COMPLETED_ENGAGE_CALL"},true,callBase);
           await loadInbox();
         }));cell.append(reference,link);
       }
       if(row.status==="Linked call"&&row.call_history_available){
         const button=make("button","View call details");button.type="button";
         button.addEventListener("click",()=>perform(async()=>{
           if(!await window.ConnectUI.confirm("Review this linked call and retained AI draft summary?"))return;
           const result=await rpc("call_details",{...scope,handoff:row.name,include_summary:true,confirmation:"VIEW_LINKED_ENGAGE_CALL"},true,callBase);
           const panel=el("comm-call-detail");panel.replaceChildren(make("strong","Linked outgoing call"),make("p",result.created_at+" · "+result.carrier_status+" · Duration: "+(result.duration_seconds==null?"Not confirmed":result.duration_seconds+" seconds")),make("p",result.summary?"AI draft summary: "+result.summary:"Retained summary unavailable."));panel.hidden=false;
         }));cell.append(button);
       }
       if(row.status==="Prepared - blocked"){
         const button=make("button","Cancel handoff");button.type="button";
         button.addEventListener("click",()=>perform(async()=>{
           if(!await window.ConnectUI.confirm("Cancel this local call handoff? No carrier call is changed."))return;
           await rpc("cancel",{...scope,handoff:row.name,confirmation:"CANCEL_LOCAL_CALL_HANDOFF"},true,callBase);
           await loadInbox();
         }));cell.append(button);
       }
     }
     wrap.append(table);callList.append(wrap);
   }
   const history=await rpc("history",scope,false,controlBase);
   for(const row of history.items)cells("comm-unified-rows",[row.kind,row.status,row.at,row.reference]);
   const lic=await rpc("licensing",scope,false,controlBase);
   el("comm-license-status").textContent=lic.reason+" Server customer bound: "+(lic.server_customer_bound?"Yes":"No")+".";
   for(const row of lic.features)cells("comm-license-rows",[row.feature,row.granted?"Granted":"Not granted"]);
 }
 function showSchedule(result){channelProgress?.set("email-schedule",result.effective===true,result.effective?"Intake effective": "Gated or disabled");el("comm-email-auto-request").checked=result.requested;el("comm-email-auto-result").textContent=result.status+" · "+(result.effective?"Effective":"Gated or disabled")+" · Cursor "+(result.cursor||"not set");}
 el("comm-email-auto-status").addEventListener("click",()=>perform(async()=>showSchedule(await rpc("status",selection(),false,autoBase))));
 el("comm-email-auto-save").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm dedicated mailbox ownership and prospective automatic received-text intake. No send."))return;
   showSchedule(await rpc("configure",{...selection(),requested:el("comm-email-auto-request").checked,confirmation:"CONFIRM_DEDICATED_MAILBOX_AUTOMATION"},true,autoBase));
 }));
 el("comm-media-configure").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm exact Meta account credential and operator-approved Graph version."))return;
   try{const result=await rpc("configure",{...selection(),access_token:v("comm-media-token"),graph_version:v("comm-media-version"),confirmation:"CONFIRM_META_MEDIA_ACCOUNT"},true,mediaBase);channelProgress?.set("meta-media",result.configured===true,"Media credentials saved · download not verified");}
   finally{el("comm-media-token").value="";}
 }));
 el("comm-call-member").addEventListener("change",controls);
 el("comm-call-prepare").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm the intended recipient and documented call consent. Local handoff only; no dial."))return;
   const result=await rpc("prepare",{company_scope:v("comm-company"),membership:v("comm-call-member"),phone:v("comm-call-phone"),purpose:v("comm-call-purpose"),consent_reference:v("comm-call-consent"),confirmation:"CONFIRM_APPROVED_RECIPIENT_CALL_CONSENT"},true,callBase);
   await loadInbox();el("comm-status").textContent=result.status==="Cancelled"?"This exact handoff was previously cancelled. No call sent.":"Local handoff prepared. No call sent.";
 }));
 function clearBot(){
   botProgress?.reset();
   knowledgeRevision=null;el("comm-faq-list").replaceChildren();el("comm-ai-knowledge").value="";el("comm-ai-output").textContent="";
   botRevision=null;botState={opted_out:false,handed_over:false};el("comm-bot-transcript").replaceChildren();
   for(const id of ["comm-bot-name","comm-bot-welcome","comm-bot-fallback","comm-bot-handover","comm-bot-input"])el(id).value="";
   el("comm-bot-language").value="English";el("comm-bot-rules").replaceChildren();el("comm-bot-output").textContent="";el("comm-bot-status").textContent="";
 }
 function addRule(rule={keyword:"",label:"",action:"Reply",reply:""}){
   if(el("comm-bot-rules").children.length>=6)throw Error("Maximum six menu options.");
   const article=document.createElement("article");article.className="doc-toolbar";
   function field(name,title,kind,max,value){const label=document.createElement("label");label.textContent=title;const input=document.createElement(kind);input.dataset.botField=name;
     if(kind==="select"){for(const action of ["Reply","Human handover","Portal guidance"])input.add(new Option(action,action));}else input.maxLength=max;
     input.value=value;label.append(input);article.append(label);}
   field("keyword","Keyword","input",80,rule.keyword);field("label","Menu label","input",60,rule.label);field("action","Action","select",0,rule.action);field("reply","Reply text","textarea",500,rule.reply);
   const remove=document.createElement("button");remove.textContent="Remove option";remove.addEventListener("click",()=>{article.remove();controls();});article.append(remove);el("comm-bot-rules").append(article);
 }
 function renderBot(result){botRevision=result.revision;botProgress?.set("bot",Number(result.revision)>0,Number(result.revision)>0?"Bot settings saved · local preview only":"Configure and save bot settings");const s=result.settings;
   for(const key of ["name","language","welcome","fallback","handover"])el("comm-bot-"+key).value=s[key];
   el("comm-bot-rules").replaceChildren();for(const rule of s.rules)addRule(rule);
   botState={opted_out:false,handed_over:false};el("comm-bot-transcript").replaceChildren();el("comm-bot-output").textContent="";el("comm-bot-status").textContent="Revision "+botRevision+" · Local only; live bot blocked.";
 }
 el("comm-bot-load").addEventListener("click",()=>perform(async()=>renderBot(await rpc("load",selection(),false,botBase))));
 el("comm-bot-add").addEventListener("click",()=>{try{addRule();controls();}catch(e){el("comm-bot-status").textContent=e.message;}});
 el("comm-bot-save").addEventListener("click",()=>perform(async()=>{
   const settings={};for(const key of ["name","language","welcome","fallback","handover"])settings[key]=v("comm-bot-"+key);
   settings.rules=Array.from(el("comm-bot-rules").children,article=>Object.fromEntries(Array.from(article.querySelectorAll("[data-bot-field]"),node=>[node.dataset.botField,node.value])));
   renderBot(await rpc("save",{...selection(),settings,expected_revision:botRevision},true,botBase));
 }));
 el("comm-bot-test").addEventListener("click",()=>perform(async()=>{
   const message=v("comm-bot-input");
   const result=await rpc("simulate",{...selection(),message,...botState},true,botBase);
   botState={opted_out:result.opted_out,handed_over:result.handed_over};
   const transcript=el("comm-bot-transcript");
   const turn=make("div",undefined,"connect-bot-preview-turn");
   turn.append(make("p",message,"connect-bot-preview-user"),make("small",result.action),make("p",result.reply||"No reply (suppressed)","connect-bot-preview-reply"));transcript.append(turn);
   while(transcript.children.length>20)transcript.firstElementChild.remove();
   el("comm-bot-input").value="";el("comm-bot-output").textContent=(result.opted_out?"Opted out · ":result.handed_over?"Human handover · ":"")+"Local preview — nothing sent.";
 }));
 el("comm-bot-reset").addEventListener("click",()=>{botState={opted_out:false,handed_over:false};el("comm-bot-transcript").replaceChildren();el("comm-bot-output").textContent="Local conversation reset.";});
 el("comm-twilio-media-save").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm the exact Twilio account and API key."))return;
   try{const result=await rpc("configure_twilio",{...selection(),api_key_sid:v("comm-twilio-media-key"),api_key_secret:v("comm-twilio-media-secret"),confirmation:"CONFIRM_TWILIO_MEDIA_ACCOUNT"},true,mediaBase);channelProgress?.set("twilio-media",result.configured===true,"Media credentials saved · download not verified");}
   finally{el("comm-twilio-media-secret").value="";}
 }));
 function renderTwilioWindow(row){
   el("comm-twilio-window-url").value=row.callback_url||"";
   if(row.recipient)el("comm-twilio-window-recipient").value=row.recipient;
   el("comm-twilio-window-result").textContent=row.enabled?"Window enabled · "+Math.ceil(row.expires_in/60)+" min remaining. Provider verification pending.":"Live window disabled.";
 }
 el("comm-twilio-window-arm").addEventListener("click",()=>perform(async()=>{
   const recipient=v("comm-twilio-window-recipient").trim();
   if(!await window.ConnectUI.confirm("Enable signed live WhatsApp intake and individual approved replies for "+recipient+" for one hour?"))return;
   await rpc("arm",{...selection(),recipient,confirmation:"AUTHORIZE_ONE_HOUR_TWILIO_COMMISSIONING"},true,liveTwilioBase);
   renderTwilioWindow(await rpc("status",selection(),false,liveTwilioBase));await loadInbox();
 }));
 el("comm-twilio-window-status").addEventListener("click",()=>perform(async()=>{
   renderTwilioWindow(await rpc("status",selection(),false,liveTwilioBase));await loadInbox();
 }));
 el("comm-twilio-window-stop").addEventListener("click",()=>perform(async()=>{
   await rpc("disarm",selection(),true,liveTwilioBase);
   renderTwilioWindow(await rpc("status",selection(),false,liveTwilioBase));await loadInbox();
 }));
 el("comm-twilio-live-import").addEventListener("click",()=>perform(async()=>{
   el("comm-twilio-live-status").textContent="";
   if(!await window.ConnectUI.confirm("Import this one real incoming WhatsApp text into the selected company?"))return;
   const result=await rpc("import_message",{...selection(),sender:v("comm-twilio-live-sender").trim(),message_sid:v("comm-twilio-live-sid").trim(),confirmation:"AUTHORIZE_ONE_REAL_INBOUND_TWILIO_TEXT"},true,"/api/method/abenext_connect.communications.live_twilio.");
   channelProgress?.set("twilio-live",result.provider_verified===true&&result.imported===true,result.provider_verified&&result.imported?"One incoming message verified and saved":"Import not verified");
   el("comm-twilio-live-status").textContent=result.provider_verified&&result.imported?"Twilio message verified and saved. No reply sent.":"Import not verified.";
   await loadInbox();
 }));
 function renderKnowledge(result){knowledgeRevision=result.revision;botProgress?.set("faq",Number(result.revision)>0,Number(result.revision)>0?"Public FAQ revision saved":"Configure and save public FAQs");el("comm-faq-list").replaceChildren();for(const row of result.knowledge)addFaq(row);el("comm-ai-knowledge").value=JSON.stringify(result.knowledge,null,2);el("comm-ai-output").textContent=result.reason;}
 el("comm-ai-load").addEventListener("click",()=>perform(async()=>renderKnowledge(await rpc("load",selection(),false,aiBase))));
 el("comm-ai-save").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm FAQ contains public business information only."))return;
   renderKnowledge(await rpc("save",{...selection(),knowledge:faqValues(),expected_revision:knowledgeRevision,confirmation:"CONFIRM_PUBLIC_FAQ_ONLY"},true,aiBase));
 }));
 el("comm-ai-test").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm fictional test question only."))return;
   const r=await rpc("preview",{...selection(),message:v("comm-bot-input"),...botState,confirmation:"FICTIONAL_LOCAL_BOT_TEST"},true,aiBase);
   el("comm-ai-output").textContent=r.action+"\n"+r.reply+"\nNo AI invocation or send.";
 }));
 function clearExtra(){clearExtraCallback();extraGeneration=null;extraConfigured=false;el("comm-extra-fields").replaceChildren();el("comm-extra-secret").value="";el("comm-extra-status").textContent="";}
 function showExtra(result){channelProgress?.set("extra",result.configured===true,result.configured?"Credentials saved · "+(result.last_check||"Not tested"):"Not configured");extraGeneration=result.generation;extraConfigured=result.configured;el("comm-extra-fields").replaceChildren();
   for(const field of result.fields){const label=document.createElement("label"),input=document.createElement("input");label.textContent=field.label;input.dataset.providerField=field.name;input.maxLength=140;input.value=result.settings[field.name]||"";label.append(input);el("comm-extra-fields").append(label);}
   el("comm-extra-secret").value="";el("comm-extra-status").textContent=(result.configured?"Credentials saved":"Credentials not configured")+" · "+(result.last_check||"Not tested")+(result.checked_at?" · "+result.checked_at:"")+" · Read-only check; live delivery is not verified.";
 }
 el("comm-extra-load").addEventListener("click",()=>perform(async()=>showExtra(await rpc("load",selection(),false,extraBase))));
 el("comm-extra-save").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm this provider account belongs to the selected company."))return;
   const settings=Object.fromEntries(Array.from(el("comm-extra-fields").querySelectorAll("[data-provider-field]"),node=>[node.dataset.providerField,node.value.trim()]));
   try{showExtra(await rpc("save",{...selection(),settings,credential:v("comm-extra-secret"),expected_generation:extraGeneration,confirmation:"CONFIRM_PROVIDER_ACCOUNT_OWNERSHIP"},true,extraBase));}
   finally{el("comm-extra-secret").value="";}
 }));
 el("comm-extra-test").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Authorize one read-only API access check? No message will be sent."))return;
   showExtra(await rpc("test_connection",{...selection(),confirmation:"AUTHORIZE_READ_ONLY_PROVIDER_CHECK"},true,extraBase));
 }));
 el("comm-interactive-preview").addEventListener("click",()=>perform(async()=>{
   const r=await rpc("preview_buttons",{...selection(),body:v("comm-interactive-body"),options:JSON.parse(v("comm-interactive-options"))},true,interactiveBase);
   el("comm-interactive-result").textContent=JSON.stringify(r,null,2);
   botProgress?.set("interactive",true,"Local button preview completed · nothing sent");
 }));
 el("comm-template-check").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Check one provider template? No message sent."))return;
   const r=await rpc("check_template",{...selection(),name:v("comm-template-name"),language:v("comm-template-language"),confirmation:"AUTHORIZE_META_TEMPLATE_LOOKUP"},true,interactiveBase);
   el("comm-interactive-result").textContent=JSON.stringify(r,null,2);
 }));
 function clearExtraCallback(){callbackGeneration=null;for(const id of ["comm-extra-callback-url","comm-extra-callback-user","comm-extra-callback-secret"])el(id).value="";el("comm-extra-callback-requested").checked=false;el("comm-extra-callback-status").textContent="";}
 function showExtraCallback(result){channelProgress?.set("extra-callback",result.configured===true,result.configured?"Callback configuration saved · verification pending":"Not configured");callbackGeneration=result.generation;el("comm-extra-callback-url").value=result.callback_url;el("comm-extra-callback-user").value=result.callback_user;el("comm-extra-callback-secret").value="";el("comm-extra-callback-requested").checked=result.requested;el("comm-extra-callback-status").textContent=(result.configured?"Configuration saved":"Not configured")+" · Live provider verification pending.";}
 el("comm-extra-callback-load").addEventListener("click",()=>perform(async()=>showExtraCallback(await rpc("status",selection(),false,extraCallbackBase))));
 el("comm-extra-callback-save").addEventListener("click",()=>perform(async()=>{
   if(!await window.ConnectUI.confirm("Confirm exact callback ownership and provider authentication configuration."))return;
   try{showExtraCallback(await rpc("configure",{...selection(),callback_user:v("comm-extra-callback-user"),signing_secret:v("comm-extra-callback-secret"),requested:el("comm-extra-callback-requested").checked,expected_generation:callbackGeneration,confirmation:"CONFIRM_PROVIDER_CALLBACK_OWNERSHIP"},true,extraCallbackBase));}
   finally{el("comm-extra-callback-secret").value="";}
 }));
 el("comm-refresh").addEventListener("click",()=>perform(loadInbox));
 perform(async()=>{options("comm-customer",await rpc("customers",{},false,customerBase),r=>r.customer_name+" · "+r.customer_code);options("comm-company",[],r=>r.company_name);options("comm-email",await rpc("email_accounts"),r=>r.email_id+" · "+r.name);await loadChannels();});
})();
