(() => {
 "use strict";
 const app=document.getElementById("communications-app");if(!app)return;
 const el=id=>document.getElementById(id),v=id=>el(id).value,base="/api/method/abenext_connect.communications.api.",customerBase="/api/method/abenext_connect.customer_api.";
 const webhookBase="/api/method/abenext_connect.communications.webhook_api.";
 const replyBase="/api/method/abenext_connect.communications.reply_api.",emailBase="/api/method/abenext_connect.communications.email_api.";
 const attachmentBase="/api/method/abenext_connect.communications.attachment_api.",deliveryBase="/api/method/abenext_connect.communications.delivery_api.";
 let busy=false,channels=[];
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
   const whatsapp=channels.some(r=>r.name===v("comm-channel")&&r.provider!=="Frappe Email");
   for(const id of ["comm-webhook-load","comm-webhook-save","comm-webhook-disable","comm-webhook-account","comm-webhook-secret","comm-webhook-token","comm-webhook-requested"])el(id).disabled=busy||!whatsapp;
   el("comm-attachment-submit").disabled=busy||!v("comm-company")||!v("comm-attachment-source");
   el("comm-delivery-prepare").disabled=busy||!v("comm-company");
   el("comm-email-import").disabled=busy||!channels.some(r=>r.name===v("comm-channel")&&r.provider==="Frappe Email");
   el("comm-email-label").hidden=v("comm-provider")!=="Frappe Email";
   el("comm-identity-label").hidden=v("comm-provider")==="Frappe Email";
 }
 async function perform(fn){if(busy)return;busy=true;controls();try{await fn();el("comm-status").textContent="Local workspace updated. No provider communication.";}catch(e){el("comm-status").textContent=e.message;}finally{busy=false;controls();}}
 async function loadInbox(){
   const target=el("comm-inbox"),live=el("comm-live-inbox"),outbox=el("comm-outbox"),emails=el("comm-imported-email");target.replaceChildren();live.replaceChildren();outbox.replaceChildren();emails.replaceChildren();
   el("comm-attachment-history").replaceChildren();el("comm-delivery-history").replaceChildren();options("comm-attachment-source",[],r=>r.subject);
   if(!v("comm-company"))return;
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
     }));article.append(reply,note,button);live.append(article);
   }
   for(const row of await rpc("outbox",{company_scope:v("comm-company")},false,replyBase)){
     const p=document.createElement("p");p.textContent=row.recipient+" · "+row.status+" · "+row.body;outbox.append(p);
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
 }
 async function loadChannels(){
   const rows=v("comm-company")?await rpc("channels",{company_scope:v("comm-company")}):[];
   channels=rows;options("comm-channel",rows,r=>r.provider+" · "+r.identity);clearWebhook();
   el("comm-channels").textContent=rows.length+" saved diagnostic channels; none connected.";
   await loadInbox();
 }
 el("comm-customer").addEventListener("change",()=>perform(async()=>{options("comm-company",v("comm-customer")?await rpc("companies",{customer:v("comm-customer")},false,customerBase):[],r=>r.company_name);await loadChannels();}));
 el("comm-company").addEventListener("change",()=>perform(loadChannels));
 el("comm-provider").addEventListener("change",controls);el("comm-channel").addEventListener("change",()=>{clearWebhook();controls();});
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
 el("comm-refresh").addEventListener("click",()=>perform(loadInbox));
 perform(async()=>{options("comm-customer",await rpc("customers",{},false,customerBase),r=>r.customer_name+" · "+r.customer_code);options("comm-company",[],r=>r.company_name);options("comm-email",await rpc("email_accounts"),r=>r.email_id+" · "+r.name);await loadChannels();});
})();
