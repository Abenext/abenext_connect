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
 let callbackGeneration=null;
 let extraGeneration=null,extraConfigured=false;
 const interactiveBase="/api/method/abenext_connect.communications.interactive_api.",conversationBase="/api/method/abenext_connect.communications.bot_conversation.";
 let knowledgeRevision=null;
 let busy=false,channels=[],botRevision=null,botState={opted_out:false,handed_over:false};
 async function rpc(method,data={},post=false,endpoint=base){
   const opts={method:post?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
   let url=endpoint+method;
   if(post){opts.headers["Content-Type"]="application/json";opts.headers["X-Frappe-CSRF-Token"]=app.dataset.csrf;opts.body=JSON.stringify(data);}
   else url+="?"+new URLSearchParams(data);
   const r=await fetch(url,opts);if(!r.ok)throw Error("Request failed. Check selected company, channel ownership and sample fields.");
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
   el("comm-email-import").disabled=busy||!channels.some(r=>r.name===v("comm-channel")&&r.provider==="Frappe Email");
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
   el("comm-provider-status").textContent=["Meta WhatsApp","Twilio WhatsApp"].includes(v("comm-provider"))?"Signed receive and explicit reply adapter prepared; live verification pending.":v("comm-provider")==="Frappe Email"?"Frappe Email Account mapping.":"Registration and request builder prepared; live transport and webhook pending.";
   el("comm-identity-caption").textContent=v("comm-provider")==="Meta WhatsApp"?"Meta phone number ID":"WhatsApp number (E.164)";
   el("comm-email-label").hidden=v("comm-provider")!=="Frappe Email";
   el("comm-identity-label").hidden=v("comm-provider")==="Frappe Email";
 }
 async function perform(fn){if(busy)return;busy=true;controls();try{el("comm-status").textContent="";await fn();if(!el("comm-status").textContent)el("comm-status").textContent="Request completed. Check the specific operation status.";}catch(e){el("comm-status").textContent=e.message;}finally{busy=false;controls();}}
 async function loadInbox(){
   const target=el("comm-inbox"),live=el("comm-live-inbox"),outbox=el("comm-outbox"),emails=el("comm-imported-email");target.replaceChildren();live.replaceChildren();outbox.replaceChildren();emails.replaceChildren();
   el("comm-attachment-history").replaceChildren();el("comm-delivery-history").replaceChildren();options("comm-attachment-source",[],r=>r.subject);
   clearExtended();el("comm-bot-turn-history").replaceChildren();
   if(!v("comm-company"))return;
   for(const row of await rpc("history",{company_scope:v("comm-company")},false,conversationBase)){const p=document.createElement("p");p.textContent=row.action+" · "+row.state+" · "+row.reply;
     if(row.state==="Open"&&["Menu","Reply","Portal guidance","FAQ draft"].includes(row.action)&&row.reply){const note=document.createElement("input");note.placeholder="Recorded recipient consent reference";note.maxLength=240;const approve=document.createElement("button");approve.textContent="Approve bot reply";approve.addEventListener("click",()=>perform(async()=>{if(!window.confirm("Approve this exact bot draft for the reply outbox? Nothing is sent yet."))return;await rpc("approve_reply",{company_scope:v("comm-company"),turn:row.name,consent_note:note.value,confirmation:"APPROVE_LIVE_BOT_REPLY"},true,conversationBase);await loadInbox();}));p.append(" ",note,approve);}el("comm-bot-turn-history").append(p);}
   for(const row of await rpc("inbox",{company_scope:v("comm-company")},false,webhookBase)){
     const article=document.createElement("article"),heading=document.createElement("h3"),text=document.createElement("p"),meta=document.createElement("small");
     heading.textContent=row.sender+" · "+row.provider;meta.textContent=row.status+" · "+row.source;text.textContent=row.text;
     article.append(heading,meta,text);
     if(row.status==="New"){const b=document.createElement("button");b.textContent="Mark reviewed";b.addEventListener("click",()=>perform(async()=>{await rpc("mark_reviewed",{company_scope:v("comm-company"),message:row.name},true,webhookBase);await loadInbox();}));article.append(b);}
     const reply=document.createElement("textarea"),note=document.createElement("input"),button=document.createElement("button");
     reply.placeholder="Draft reply";reply.maxLength=1600;note.placeholder="Documented consent reference";note.maxLength=240;button.textContent="Prepare blocked reply";
     button.addEventListener("click",()=>perform(async()=>{
       if(!window.confirm("Confirm documented recipient consent and local draft only. No send."))return;
       await rpc("prepare",{company_scope:v("comm-company"),inbound:row.name,body:reply.value,consent_note:note.value,consent:true},true,replyBase);await loadInbox();
     }));
     function consentButton(granted){const b=document.createElement("button");b.textContent=granted?"Record documented consent":"Revoke consent";b.addEventListener("click",()=>perform(async()=>{
       if(!window.confirm(granted?"Confirm independently documented recipient consent.":"Confirm recipient opt-out or revocation."))return;
       await rpc("update",{company_scope:v("comm-company"),channel:row.channel,recipient:row.sender,granted,evidence:note.value,confirmation:"CONFIRM_DOCUMENTED_RECIPIENT_CONSENT_STATE"},true,consentBase);
       el("comm-status").textContent=granted?"Consent recorded for up to 24 hours.":"Consent revoked.";
     }));return b;}
     const botButton=document.createElement("button");botButton.textContent="Prepare bot review draft";botButton.addEventListener("click",()=>perform(async()=>{await rpc("prepare",{company_scope:v("comm-company"),inbound:row.name,confirmation:"PREPARE_LOCAL_BOT_TURN_ONLY"},true,conversationBase);await loadInbox();}));article.append(reply,note,button,consentButton(true),consentButton(false),botButton);live.append(article);
   }
   for(const row of await rpc("outbox",{company_scope:v("comm-company")},false,replyBase)){
     const p=document.createElement("p");p.textContent=row.recipient+" · "+row.status+" · "+row.body+(row.provider_status?" · Provider: "+row.provider_status:"");
     if(row.commissioning_send_enabled&&!row.dispatch_enabled){const b=document.createElement("button");b.textContent="Send live reply";b.addEventListener("click",()=>perform(async()=>{if(!window.confirm("Send this exact approved WhatsApp reply to "+row.recipient+"? Provider charges may apply."))return;await rpc("send_reply",{company_scope:v("comm-company"),draft:row.name,confirmation:"AUTHORIZE_ONE_COMMISSIONING_REPLY"},true,liveTwilioBase);await loadInbox();}));p.append(" ",b);}
     if(row.dispatch_enabled){const b=document.createElement("button");b.textContent="Send one approved reply";b.addEventListener("click",()=>perform(async()=>{if(!window.confirm("Send this exact consented reply to "+row.recipient+"? Provider charges may apply."))return;await rpc("send",{company_scope:v("comm-company"),draft:row.name,confirmation:"AUTHORIZE_ONE_CONSENTED_WHATSAPP_REPLY"},true,row.provider==="360dialog WhatsApp"?"/api/method/abenext_connect.communications.extra_send_api.":sendBase);await loadInbox();}));p.append(" ",b);}
     if(row.delivery_refresh_enabled){const b=document.createElement("button");b.textContent="Refresh Twilio delivery";b.addEventListener("click",()=>perform(async()=>{await rpc("refresh_twilio_delivery",{company_scope:v("comm-company"),draft:row.name},true,sendBase);await loadInbox();}));p.append(" ",b);}outbox.append(p);
   }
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
   const rows=v("comm-company")?await rpc("channels",{company_scope:v("comm-company")}):[];
   channels=rows;options("comm-channel",rows,r=>r.provider+" · "+r.identity+" · "+r.adapter_status);clearWebhook();clearChannelDetails();
   el("comm-channels").textContent=rows.length+" saved diagnostic channels; none connected.";
   await loadInbox();
 }
 el("comm-customer").addEventListener("change",()=>perform(async()=>{options("comm-company",v("comm-customer")?await rpc("companies",{customer:v("comm-customer")},false,customerBase):[],r=>r.company_name);await loadChannels();}));
 el("comm-company").addEventListener("change",()=>perform(loadChannels));
 el("comm-provider").addEventListener("change",controls);el("comm-channel").addEventListener("change",()=>{clearWebhook();clearChannelDetails();controls();});
 el("comm-save").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm this test channel belongs to the selected company. No provider connection."))return;
   await rpc("configure",{company_scope:v("comm-company"),provider:v("comm-provider"),identity:v("comm-provider")==="Frappe Email"?"":v("comm-identity"),email_account:v("comm-provider")==="Frappe Email"?v("comm-email"):"",confirmation:"CONFIRM_TEST_CHANNEL_OWNERSHIP"},true);await loadChannels();
 }));
 el("comm-add").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm all message content is fictional."))return;
   await rpc("create_sample",{company_scope:v("comm-company"),channel:v("comm-channel"),reference:v("comm-ref"),sender:v("comm-sender"),text:v("comm-text"),confirmation:"FICTIONAL_LOCAL_SAMPLE_ONLY"},true);await loadInbox();
 }));
 function clearWebhook(){for(const id of ["comm-webhook-url","comm-webhook-account","comm-webhook-secret","comm-webhook-token"])el(id).value="";el("comm-webhook-requested").checked=false;el("comm-webhook-status").textContent="";}
 function renderWebhook(result){el("comm-webhook-url").value=result.callback_url;el("comm-webhook-account").value=result.provider_account;el("comm-webhook-requested").checked=result.requested;el("comm-webhook-status").textContent=(result.configured?"Signing configuration saved":"Not configured")+" · "+(result.receive_enabled?"Receive permitted by gates; provider delivery not verified":"Receive blocked by licensing or verification");}
 el("comm-engage-status").addEventListener("click",()=>perform(async()=>{
   const state=await rpc("engage_status",{},false,callBase);
   el("comm-engage-open").hidden=!state.installed;
   el("comm-engage-result").textContent=!state.installed?"Engage is not installed on this site.":state.status_unavailable?"Engage runtime status unavailable.":state.live_enabled&&state.dispatch_available?"Engage reports live dispatch available; use its own operator controls.":"Engage live dispatch unavailable.";
 }));
 function selection(){return {company_scope:v("comm-company"),channel:v("comm-channel")};}
 el("comm-webhook-load").addEventListener("click",()=>perform(async()=>renderWebhook(await rpc("status",selection(),false,webhookBase))));
 el("comm-webhook-save").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm exact provider account and channel ownership. No outgoing messages."))return;
   try{renderWebhook(await rpc("configure",{...selection(),provider_account:v("comm-webhook-account"),signing_secret:v("comm-webhook-secret"),verify_token:v("comm-webhook-token"),requested:el("comm-webhook-requested").checked,confirmation:"CONFIRM_WHATSAPP_ACCOUNT_OWNERSHIP"},true,webhookBase));}
   finally{el("comm-webhook-secret").value="";el("comm-webhook-token").value="";}
 }));
 el("comm-webhook-disable").addEventListener("click",()=>perform(async()=>renderWebhook(await rpc("disable",selection(),true,webhookBase))));
 el("comm-email-import").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm this dedicated mailbox and exact message belong to the selected company. Plain text only."))return;
   await rpc("import_received",{company_scope:v("comm-company"),channel:v("comm-channel"),communication:v("comm-email-source"),confirmation:"CONFIRM_DEDICATED_MAILBOX_AND_MESSAGE_OWNERSHIP"},true,emailBase);await loadInbox();
 }));
 el("comm-attachment-source").addEventListener("change",controls);
 el("comm-attachment-submit").addEventListener("click",()=>perform(async()=>{
   const file=el("comm-attachment-file").files[0];if(!file||file.size<1||file.size>5*1024*1024)throw Error("Select a PDF, PNG or JPEG up to 5 MiB.");
   if(!window.confirm("Confirm this exact file belongs to the selected imported email and is authorized for private processing."))return;
   const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(",")[1]);reader.onerror=()=>reject(Error("Unable to read file"));reader.readAsDataURL(file);});
   await rpc("submit",{company_scope:v("comm-company"),email_import:v("comm-attachment-source"),filename:file.name,content_base64:encoded,confirmation:"CONFIRM_EXACT_AUTHORIZED_EMAIL_ATTACHMENT"},true,attachmentBase);
   el("comm-attachment-file").value="";await loadInbox();
 }));
 el("comm-delivery-prepare").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm this existing grant is for the intended authenticated portal recipient. No send."))return;
   await rpc("prepare",{company_scope:v("comm-company"),grant:v("comm-delivery-grant"),confirmation:"CONFIRM_AUTHENTICATED_PORTAL_RECIPIENT"},true,deliveryBase);await loadInbox();
 }));
 function clearExtended(){
   for(const id of ["comm-media-list","comm-call-list","comm-unified-rows","comm-license-rows"])el(id).replaceChildren();
   el("comm-license-status").textContent="";options("comm-call-member",[],r=>r.member);
 }
 function clearChannelDetails(){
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
       if(!window.confirm("Confirm authorized download of the signed media receipt. File must pass isolated screening."))return;
       await rpc("queue",{...scope,receipt:row.name,confirmation:row.provider==="Twilio WhatsApp"?"CONFIRM_AUTHORIZED_TWILIO_MEDIA":"CONFIRM_AUTHORIZED_META_MEDIA"},true,mediaBase);await loadInbox();
     }));p.append(" ",b);}el("comm-media-list").append(p);
   }
   for(const row of await rpc("history",scope,false,callBase)){const p=document.createElement("p");p.textContent=row.recipient_user+" · "+row.purpose+" · "+row.status;el("comm-call-list").append(p);}
   const history=await rpc("history",scope,false,controlBase);
   for(const row of history.items)cells("comm-unified-rows",[row.kind,row.status,row.at,row.reference]);
   const lic=await rpc("licensing",scope,false,controlBase);
   el("comm-license-status").textContent=lic.reason+" Server customer bound: "+(lic.server_customer_bound?"Yes":"No")+".";
   for(const row of lic.features)cells("comm-license-rows",[row.feature,row.granted?"Granted":"Not granted"]);
 }
 function showSchedule(result){el("comm-email-auto-request").checked=result.requested;el("comm-email-auto-result").textContent=result.status+" · "+(result.effective?"Effective":"Gated or disabled")+" · Cursor "+(result.cursor||"not set");}
 el("comm-email-auto-status").addEventListener("click",()=>perform(async()=>showSchedule(await rpc("status",selection(),false,autoBase))));
 el("comm-email-auto-save").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm dedicated mailbox ownership and prospective automatic received-text intake. No send."))return;
   showSchedule(await rpc("configure",{...selection(),requested:el("comm-email-auto-request").checked,confirmation:"CONFIRM_DEDICATED_MAILBOX_AUTOMATION"},true,autoBase));
 }));
 el("comm-media-configure").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm exact Meta account credential and operator-approved Graph version."))return;
   try{await rpc("configure",{...selection(),access_token:v("comm-media-token"),graph_version:v("comm-media-version"),confirmation:"CONFIRM_META_MEDIA_ACCOUNT"},true,mediaBase);}
   finally{el("comm-media-token").value="";}
 }));
 el("comm-call-member").addEventListener("change",controls);
 el("comm-call-prepare").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm the intended recipient and documented call consent. Local handoff only; no dial."))return;
   await rpc("prepare",{company_scope:v("comm-company"),membership:v("comm-call-member"),phone:v("comm-call-phone"),purpose:v("comm-call-purpose"),consent_reference:v("comm-call-consent"),confirmation:"CONFIRM_APPROVED_RECIPIENT_CALL_CONSENT"},true,callBase);
   await loadInbox();
 }));
 function clearBot(){
   knowledgeRevision=null;el("comm-ai-knowledge").value="";el("comm-ai-output").textContent="";
   botRevision=null;botState={opted_out:false,handed_over:false};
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
 function renderBot(result){botRevision=result.revision;const s=result.settings;
   for(const key of ["name","language","welcome","fallback","handover"])el("comm-bot-"+key).value=s[key];
   el("comm-bot-rules").replaceChildren();for(const rule of s.rules)addRule(rule);
   botState={opted_out:false,handed_over:false};el("comm-bot-status").textContent="Revision "+botRevision+" · Local only; live bot blocked.";
 }
 el("comm-bot-load").addEventListener("click",()=>perform(async()=>renderBot(await rpc("load",selection(),false,botBase))));
 el("comm-bot-add").addEventListener("click",()=>{try{addRule();controls();}catch(e){el("comm-bot-status").textContent=e.message;}});
 el("comm-bot-save").addEventListener("click",()=>perform(async()=>{
   const settings={};for(const key of ["name","language","welcome","fallback","handover"])settings[key]=v("comm-bot-"+key);
   settings.rules=Array.from(el("comm-bot-rules").children,article=>Object.fromEntries(Array.from(article.querySelectorAll("[data-bot-field]"),node=>[node.dataset.botField,node.value])));
   renderBot(await rpc("save",{...selection(),settings,expected_revision:botRevision},true,botBase));
 }));
 el("comm-bot-test").addEventListener("click",()=>perform(async()=>{
   const result=await rpc("simulate",{...selection(),message:v("comm-bot-input"),...botState},true,botBase);
   botState={opted_out:result.opted_out,handed_over:result.handed_over};el("comm-bot-output").textContent=result.action+"\n"+result.reply+"\nLocal preview — nothing sent.";
 }));
 el("comm-bot-reset").addEventListener("click",()=>{botState={opted_out:false,handed_over:false};el("comm-bot-output").textContent="Local conversation reset.";});
 el("comm-twilio-media-save").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm the exact Twilio account and API key."))return;
   try{await rpc("configure_twilio",{...selection(),api_key_sid:v("comm-twilio-media-key"),api_key_secret:v("comm-twilio-media-secret"),confirmation:"CONFIRM_TWILIO_MEDIA_ACCOUNT"},true,mediaBase);}
   finally{el("comm-twilio-media-secret").value="";}
 }));
 function renderTwilioWindow(row){
   el("comm-twilio-window-url").value=row.callback_url||"";
   if(row.recipient)el("comm-twilio-window-recipient").value=row.recipient;
   el("comm-twilio-window-result").textContent=row.enabled?"Window enabled · "+Math.ceil(row.expires_in/60)+" min remaining. Provider verification pending.":"Live window disabled.";
 }
 el("comm-twilio-window-arm").addEventListener("click",()=>perform(async()=>{
   const recipient=v("comm-twilio-window-recipient").trim();
   if(!window.confirm("Enable signed live WhatsApp intake and individual approved replies for "+recipient+" for one hour?"))return;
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
   if(!window.confirm("Import this one real incoming WhatsApp text into the selected company?"))return;
   const result=await rpc("import_message",{...selection(),sender:v("comm-twilio-live-sender").trim(),message_sid:v("comm-twilio-live-sid").trim(),confirmation:"AUTHORIZE_ONE_REAL_INBOUND_TWILIO_TEXT"},true,"/api/method/abenext_connect.communications.live_twilio.");
   el("comm-twilio-live-status").textContent=result.provider_verified&&result.imported?"Twilio message verified and saved. No reply sent.":"Import not verified.";
   await loadInbox();
 }));
 function renderKnowledge(result){knowledgeRevision=result.revision;el("comm-ai-knowledge").value=JSON.stringify(result.knowledge,null,2);el("comm-ai-output").textContent=result.reason;}
 el("comm-ai-load").addEventListener("click",()=>perform(async()=>renderKnowledge(await rpc("load",selection(),false,aiBase))));
 el("comm-ai-save").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm FAQ contains public business information only."))return;
   renderKnowledge(await rpc("save",{...selection(),knowledge:JSON.parse(v("comm-ai-knowledge")),expected_revision:knowledgeRevision,confirmation:"CONFIRM_PUBLIC_FAQ_ONLY"},true,aiBase));
 }));
 el("comm-ai-test").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm fictional test question only."))return;
   const r=await rpc("preview",{...selection(),message:v("comm-bot-input"),...botState,confirmation:"FICTIONAL_LOCAL_BOT_TEST"},true,aiBase);
   el("comm-ai-output").textContent=r.action+"\n"+r.reply+"\nNo AI invocation or send.";
 }));
 function clearExtra(){clearExtraCallback();extraGeneration=null;extraConfigured=false;el("comm-extra-fields").replaceChildren();el("comm-extra-secret").value="";el("comm-extra-status").textContent="";}
 function showExtra(result){extraGeneration=result.generation;extraConfigured=result.configured;el("comm-extra-fields").replaceChildren();
   for(const field of result.fields){const label=document.createElement("label"),input=document.createElement("input");label.textContent=field.label;input.dataset.providerField=field.name;input.maxLength=140;input.value=result.settings[field.name]||"";label.append(input);el("comm-extra-fields").append(label);}
   el("comm-extra-secret").value="";el("comm-extra-status").textContent=(result.last_check||"Not tested")+(result.checked_at?" · "+result.checked_at:"")+" · Live send and receive remain unavailable.";
 }
 el("comm-extra-load").addEventListener("click",()=>perform(async()=>showExtra(await rpc("load",selection(),false,extraBase))));
 el("comm-extra-save").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm this provider account belongs to the selected company."))return;
   const settings=Object.fromEntries(Array.from(el("comm-extra-fields").querySelectorAll("[data-provider-field]"),node=>[node.dataset.providerField,node.value.trim()]));
   try{showExtra(await rpc("save",{...selection(),settings,credential:v("comm-extra-secret"),expected_generation:extraGeneration,confirmation:"CONFIRM_PROVIDER_ACCOUNT_OWNERSHIP"},true,extraBase));}
   finally{el("comm-extra-secret").value="";}
 }));
 el("comm-extra-test").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Authorize one read-only API access check? No message will be sent."))return;
   showExtra(await rpc("test_connection",{...selection(),confirmation:"AUTHORIZE_READ_ONLY_PROVIDER_CHECK"},true,extraBase));
 }));
 el("comm-interactive-preview").addEventListener("click",()=>perform(async()=>{
   const r=await rpc("preview_buttons",{...selection(),body:v("comm-interactive-body"),options:JSON.parse(v("comm-interactive-options"))},true,interactiveBase);
   el("comm-interactive-result").textContent=JSON.stringify(r,null,2);
 }));
 el("comm-template-check").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Check one provider template? No message sent."))return;
   const r=await rpc("check_template",{...selection(),name:v("comm-template-name"),language:v("comm-template-language"),confirmation:"AUTHORIZE_META_TEMPLATE_LOOKUP"},true,interactiveBase);
   el("comm-interactive-result").textContent=JSON.stringify(r,null,2);
 }));
 function clearExtraCallback(){callbackGeneration=null;for(const id of ["comm-extra-callback-url","comm-extra-callback-user","comm-extra-callback-secret"])el(id).value="";el("comm-extra-callback-requested").checked=false;el("comm-extra-callback-status").textContent="";}
 function showExtraCallback(result){callbackGeneration=result.generation;el("comm-extra-callback-url").value=result.callback_url;el("comm-extra-callback-user").value=result.callback_user;el("comm-extra-callback-secret").value="";el("comm-extra-callback-requested").checked=result.requested;el("comm-extra-callback-status").textContent=(result.configured?"Configuration saved":"Not configured")+" · Live provider verification pending.";}
 el("comm-extra-callback-load").addEventListener("click",()=>perform(async()=>showExtraCallback(await rpc("status",selection(),false,extraCallbackBase))));
 el("comm-extra-callback-save").addEventListener("click",()=>perform(async()=>{
   if(!window.confirm("Confirm exact callback ownership and provider authentication configuration."))return;
   try{showExtraCallback(await rpc("configure",{...selection(),callback_user:v("comm-extra-callback-user"),signing_secret:v("comm-extra-callback-secret"),requested:el("comm-extra-callback-requested").checked,expected_generation:callbackGeneration,confirmation:"CONFIRM_PROVIDER_CALLBACK_OWNERSHIP"},true,extraCallbackBase));}
   finally{el("comm-extra-callback-secret").value="";}
 }));
 el("comm-refresh").addEventListener("click",()=>perform(loadInbox));
 perform(async()=>{options("comm-customer",await rpc("customers",{},false,customerBase),r=>r.customer_name+" · "+r.customer_code);options("comm-company",[],r=>r.company_name);options("comm-email",await rpc("email_accounts"),r=>r.email_id+" · "+r.name);await loadChannels();});
})();
