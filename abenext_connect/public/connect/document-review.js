(() => {
  "use strict";
  const app = document.getElementById("review-app");
  if (!app) return;
  const el = id => document.getElementById(id);
  const base = "/api/method/abenext_connect.intelligence.draft_api.";
  let active = null, busy = false, dirty = false, originalBlob = null, previewUrl = null, ocrResult = null, workerEnabled = false;
  let ocrState = "", ocrTimer = null, previewTimer = null, previewPending = false, previewGeneration = 0, pageUrl = null, pageNumber = 1, pageCount = 1, appliedResult = null, appliedSnapshot = null;
  let initialOCRSaved = false, sheetReviews=[];
  function spreadsheetDocument(){return !!active&&["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","application/vnd.ms-excel","text/csv"].includes(active.media_type);}
  function imageDocument(doc){return ["image/jpeg","image/png"].includes(doc.media_type);}
  function initialMappingDraft(){return !!active&&active.status==="Draft"&&(active.revision===0||(active.revision===1&&initialOCRSaved));}
  const ocrBase = "/api/method/abenext_connect.intelligence.ocr_jobs.";
  const assistBase = "/api/method/abenext_connect.intelligence.assist_api.";
  const statementBase = "/api/method/abenext_connect.finance.statement_check_api.";
  const desktopBankBase="/api/method/abenext_connect.finance.desktop_probe.";
  let desktopBankSession=null;
  const approvalBase = "/api/method/abenext_connect.intelligence.approval_api.";
  const folderBase="/api/method/abenext_connect.intelligence.folder_api.";
  const libraryBase="/api/method/abenext_connect.intelligence.library_api.";
  const copyBase="/api/method/abenext_connect.intelligence.copy_api.";
  const shareBase="/api/method/abenext_connect.intelligence.library_share_api.";
  const historyBase="/api/method/abenext_connect.intelligence.history_api.";
  let shareDocuments=[],shareDone=false;
  let currentFolder="",folders=[],folderMode="create",moveDocument=null;
  const masterBase = "/api/method/abenext_connect.intelligence.master_lookup.";
  let batchFinished=false,autoOCRRetries=0;
  const companyNames=new Map(),companyProviders=new Map();
  const actions = ["doc-company", "doc-saved", "doc-file", "doc-consent", "doc-upload", "doc-upload-company", "doc-upload-dismiss", "doc-upload-cancel",
    "doc-refresh", "doc-remove", "doc-download", "review-text", "review-use-type", "review-submit",
    "accounting-type", "accounting-add-row", "doc-save", "doc-ready", "ocr-language", "ocr-mode", "ocr-run", "ocr-check", "ocr-apply", "mapping-suggest", "ai-readiness", "master-snapshot", "master-kind", "master-query", "master-search", "approval-validate", "approval-submit", "statement-balance", "statement-compare", "statement-online", "statement-refresh", "statement-history", "statement-account", "statement-register"];
  // Hover opens the original without resizing the accounting form. Touch and
  // keyboard users can toggle the same panel. Leaving it closes mouse previews.
  const sourcePanel=el("doc-source-panel"),sourceToggle=el("doc-source-toggle"),sourceContent=el("doc-source-content");
  let sourceMouseInside=false,qcMode=false,qcFingerprint="",qcBalanceFingerprint="",qcBalanceMessage="";
  function setSourceOpen(open){
    open=qcMode||open;
    sourceContent.hidden=!open;
    sourceToggle.setAttribute("aria-expanded",String(open));
  }
  function setQCMode(enabled){
    qcMode=!!enabled;
    el("doc-workspace").classList.toggle("review-qc-mode",qcMode);
    el("doc-qc-toggle").setAttribute("aria-pressed",String(qcMode));
    el("doc-qc-toggle").textContent=qcMode?"Exit QC":"QC Review";
    el("qc-summary").hidden=!qcMode;
    setSourceOpen(qcMode);
    if(qcMode&&active)updateQC();
  }
  el("doc-qc-toggle").addEventListener("click",()=>{if(active)setQCMode(!qcMode);});
  el("doc-source-zoom").addEventListener("change",()=>{
    const zoom=el("doc-source-zoom").value;
    if(["100","125","150","200"].includes(zoom))el("doc-preview").style.setProperty("--review-source-zoom",zoom+"%");
  });
  function updateQC(){
    if(!qcMode||!active||!active.catalog[el("accounting-type").value])return;
    const draft=payload(),fingerprint=JSON.stringify(draft);
    const rows=draft.rows.filter(row=>Object.values(row).some(value=>value.trim()));
    const statement=["Bank Statement","Credit Card Statement"].includes(draft.kind);
    const required=statement?["Institution","Account Last Four","Period Start","Period End","Currency","Opening Balance","Closing Balance"]:["Sales Invoice","Vendor Bill","Invoice (direction unverified)"].includes(draft.kind)?["Party","Reference","Date","Currency","Tax","Total"]:[];
    const missing=required.filter(field=>!draft.values[field]?.trim());
    const unmapped=rows.filter(row=>Object.hasOwn(row,"QuickBooks Account")&&!row["QuickBooks Account"]&&!row["QuickBooks Item/Account"]).length;
    if(fingerprint!==qcFingerprint){
      qcFingerprint=fingerprint;
      for(const check of el("qc-checklist").querySelectorAll("input"))check.checked=false;
      el("qc-invoice-result").textContent="";
    }
    el("qc-row-count").textContent=String(rows.length);
    el("qc-mapping-count").textContent=String(unmapped);
    el("qc-field-count").textContent=required.length?String(missing.length):"—";
    el("qc-missing-fields").textContent=missing.length?"Confirm: "+missing.join(", "):required.length?"Required header fields present; compare with original.":"Verify header fields against original.";
    el("qc-ocr-count").textContent=ocrResult?.row_candidates?String(ocrResult.row_candidates.skipped):"—";
    el("qc-check-balance").hidden=!statement;
    el("qc-check-balance").disabled=busy||!statement;
    const invoice=["Sales Invoice","Vendor Bill","Invoice (direction unverified)"].includes(draft.kind);
    el("qc-invoice-arithmetic").hidden=!invoice;
    el("qc-invoice-run").disabled=busy||!invoice;
    el("qc-balance-result").textContent=qcBalanceFingerprint===fingerprint?qcBalanceMessage:statement?"Check current statement amounts and closing balance.":"";
    const checks=Array.from(el("qc-checklist").querySelectorAll("input"));
    el("qc-check-progress").textContent=checks.filter(check=>check.checked).length+"/"+checks.length+" manual checks · recorded on approval submission";
  }
  function qcChecks(){
    return Object.fromEntries(Array.from(el("qc-checklist").querySelectorAll("input"),check=>[check.dataset.qcKey,check.checked]));
  }
  function invoiceAdjustments(){
    return {discount:el("qc-discount").value.trim(),freight:el("qc-freight").value.trim()};
  }
  for(const id of ["qc-discount","qc-freight"])el(id).addEventListener("input",()=>{
    el("qc-invoice-result").textContent="";
    for(const check of el("qc-checklist").querySelectorAll("input"))check.checked=false;
    updateQC();
  });
  el("qc-invoice-run").addEventListener("click",()=>perform(async()=>{
    if(!active)return;
    const adjustments=invoiceAdjustments();
    if(!adjustments.discount||!adjustments.freight)throw Error("Enter explicit discount and freight, including zero.");
    const result=await rpc("preview_invoice_arithmetic",{name:active.name,...payload(),...adjustments},true,approvalBase);
    el("qc-invoice-result").textContent=(result.balanced?"Arithmetic balanced":"Review required")+" · Lines "+result.line_total+" · Calculated total "+result.calculated_total+" · Difference "+result.difference+(result.review_only?" · Review only; no posting.":"");
  }));
  el("qc-checklist").addEventListener("change",updateQC);
  el("qc-check-balance").addEventListener("click",()=>perform(async()=>{
    if(!active||!qcMode)return;
    const draft=payload(),name=active.name,fingerprint=JSON.stringify(draft);
    if(!["Bank Statement","Credit Card Statement"].includes(draft.kind))return;
    let message;
    try{
      const result=await rpc("preview_balance",{name,...draft},true,statementBase);
      message=(result.balanced?"Arithmetic balanced":"Balance mismatch")+" · Opening "+result.opening+" · Increases "+result.increases+" · Decreases "+result.decreases+" · Calculated closing "+result.calculated_closing+" · Difference "+result.difference+" "+result.currency;
      if(result.running_balance_issues.length)message+=" · Running balance issues: "+result.running_balance_issues.join(", ");
    }catch(error){message="Balance check unavailable. Verify dates, currency, movement columns and opening/closing balances. "+error.message;}
    if(active?.name===name&&JSON.stringify(payload())===fingerprint){qcBalanceFingerprint=fingerprint;qcBalanceMessage=message;updateQC();}
  }));
  sourcePanel.addEventListener("pointerenter",event=>{
    if(event.pointerType==="mouse"&&active){sourceMouseInside=true;setSourceOpen(true);}
  });
  sourcePanel.addEventListener("pointerleave",event=>{
    if(event.pointerType==="mouse"){
      sourceMouseInside=false;
      if(!qcMode&&sourceContent.contains(document.activeElement))sourceToggle.focus({preventScroll:true});
      setSourceOpen(false);
    }
  });
  sourceToggle.addEventListener("click",event=>{
    if(!active)return;
    if(qcMode)return;
    if(sourceMouseInside&&event.detail>0){setSourceOpen(true);return;}
    setSourceOpen(sourceContent.hidden);
  });
  sourcePanel.addEventListener("focusout",event=>{
    if(!sourceMouseInside&&!sourcePanel.contains(event.relatedTarget))setSourceOpen(false);
  });
  sourcePanel.addEventListener("keydown",event=>{
    if(event.key==="Escape"&&!sourceContent.hidden&&!qcMode){event.preventDefault();sourceToggle.focus({preventScroll:true});setSourceOpen(false);}
  });
  document.addEventListener("pointerdown",event=>{
    if(!sourceContent.hidden&&!sourcePanel.contains(event.target))setSourceOpen(false);
  });
  function controls() {
    for (const id of actions) el(id).disabled = busy;
    el("doc-download").disabled = busy || !active || !originalBlob;
    el("doc-back").disabled=busy;
    el("doc-new-folder").disabled=busy||!el("doc-company").value;
    el("doc-recycle-bin").disabled=busy||!el("doc-company").value;
    el("doc-share-folder").disabled=busy||!el("doc-company").value;
    for(const id of ["doc-recent","doc-search-all"])el(id).disabled=busy||!el("doc-company").value;
    el("doc-activity").disabled=busy||!active;
    for(const node of el("doc-history-dialog").querySelectorAll("button,input,select"))node.disabled=busy;
    for(const node of el("doc-share-dialog").querySelectorAll("input,select,button"))node.disabled=busy;
    el("doc-share-submit").disabled=busy||shareDone||!shareDocuments.length||!el("doc-share-member").value||!el("doc-share-name").value.trim()||!el("doc-share-consent").checked;
    el("doc-recycle-close").disabled=busy;
    for(const button of el("doc-recycle-rows").querySelectorAll("button"))button.disabled=busy;
    for(const node of el("doc-folder-dialog").querySelectorAll("input,select,button"))node.disabled=busy;
    for(const node of document.querySelectorAll("#doc-folder-path button"))node.disabled=busy;
    el("doc-upload").disabled = busy || batchFinished || !el("doc-upload-company").value || !el("doc-file").files.length || el("doc-file").files.length>10 || !el("doc-consent").checked;
    for (const id of ["doc-remove","review-submit","accounting-type","accounting-add-row","doc-save","doc-ready"]) el(id).disabled = busy || !active;
    for (const input of el("accounting-review").querySelectorAll("input, td button, [data-master-picker] select, [data-master-picker] button")) input.disabled = busy;
    el("ocr-run").disabled = busy || !active || !workerEnabled || ["Waiting for OCR","Queued","Processing"].includes(ocrState);
    el("ocr-check").disabled = busy || !active;
    el("worksheet-load").disabled=busy||!active||["Pending Approval","Approved for review"].includes(active.status);
    el("ocr-apply").disabled = busy || !active || !ocrResult;
    el("mapping-suggest").disabled = busy || !active || dirty || !el("master-snapshot").value;
    el("ai-readiness").disabled = busy || !active;
    el("master-search").disabled = busy || !active || !el("master-snapshot").value;
    const locked = active && ["Pending Approval","Approved for review"].includes(active.status);
    for (const id of ["doc-save","doc-ready","doc-remove","ocr-run","ocr-apply","review-submit","accounting-type","accounting-add-row"]) if (locked) el(id).disabled = true;
    for(const picker of el("accounting-review").querySelectorAll("[data-master-picker]")){
      // Keep the search action available so missing prerequisites can be
      // explained instead of silently greying out every mapping field.
      const disabled=busy||!!locked;
      for(const node of picker.querySelectorAll("input,button"))node.disabled=disabled;
      const select=picker.querySelector("select");
      select.disabled=disabled||!el("master-snapshot").value||!picker.dataset.masterPicker;
      picker.syncMaster?.();
    }
    el("review-refresh-masters").disabled=busy||!active;
    for(const id of ["review-choose-sale","review-choose-bill"])el(id).disabled=busy||!!locked||!active;
    for(const node of el("review-new-party").querySelectorAll("input,select,button"))node.disabled=busy||!!locked||!active;
    el("review-new-party-submit").disabled=busy||!!locked||!active||!el("master-snapshot").value||el("review-new-party-status").dataset.success==="1";
    if(active){
      const hasSnapshot=!!el("master-snapshot").value;
      el("review-master-status").textContent=hasSnapshot?"Saved masters available":"No saved masters. Refresh or capture QuickBooks masters.";
      el("review-master-capture").hidden=hasSnapshot;
    }
    if (locked) for (const input of el("accounting-review").querySelectorAll("input, td button, [data-master-picker] select, [data-master-picker] button")) input.disabled = true;
    el("approval-validate").disabled = busy || !active || dirty || locked;
    const ocrPending=["Waiting","Waiting for OCR","Queued","Processing"].includes(ocrState);
    const screeningRejected=ocrState==="Screening rejected";
    el("approval-submit").disabled = busy || !active || dirty || ocrPending || screeningRejected || active.status !== "Ready for review";
    if(ocrPending){for(const id of ["doc-save","doc-ready"])el(id).disabled=true;}
    if(screeningRejected)el("doc-ready").disabled=true;
    const issues=active&&active.catalog[el("accounting-type").value]?invoiceIssues(payload()):[];
    el("invoice-readiness").textContent=issues.length?"Needs Review · "+issues.join(" · "):"";
    if(issues.length){el("doc-ready").disabled=true;el("approval-submit").disabled=true;}
    el("statement-check").hidden = !active || !["Bank Statement","Credit Card Statement"].includes(el("accounting-type").value);
    el("statement-online").hidden=!active||companyProviders.get(active.configuration)!=="Online"||el("accounting-type").value!=="Bank Statement";
    const desktopStatement=!!active&&companyProviders.get(active.configuration)==="Desktop"&&el("accounting-type").value==="Bank Statement";
    const captureActive=desktopStatement&&!!desktopBankSession&&desktopBankSession.name===active.name&&desktopBankSession.revision===active.revision;
    el("statement-desktop-tools").hidden=!desktopStatement;
    el("statement-desktop-start").hidden=!desktopStatement;
    el("statement-extended-setting").hidden=!desktopStatement;
    el("statement-desktop-start").disabled=busy||!active||dirty||captureActive||!el("master-snapshot").value||!el("statement-account").value;
    el("statement-apply-accounts").hidden=!desktopStatement||!el("statement-history").value;
    el("statement-apply-accounts").disabled=busy||!active||dirty||!!locked||!el("statement-history").value||!el("master-snapshot").value||!el("statement-account").value;
    el("statement-desktop-finish").hidden=!captureActive;
    el("statement-desktop-finish").disabled=busy||dirty||!captureActive;
    el("statement-online").disabled=busy||!active||dirty||!el("master-snapshot").value||!el("statement-account").value;
    for(const id of ["statement-balance","statement-compare","statement-refresh","statement-history"]) el(id).disabled=busy||!active||dirty;
    el("statement-compare").disabled=busy||!active||dirty||!el("master-snapshot").value||!el("statement-account").value;
    el("statement-account").disabled=busy||!active||!el("master-snapshot").value;
    el("doc-qc-toggle").disabled=!active;
    updateQC();
  }
  async function rpc(method, data = {}, post = false, endpoint = base) {
    const options = {method: post ? "POST" : "GET", credentials:"same-origin", cache:"no-store", headers:{Accept:"application/json"}};
    let url = endpoint + method;
    if (post) {
      options.headers["Content-Type"] = "application/json";
      options.headers["X-Frappe-CSRF-Token"] = app.dataset.csrf;
      options.body = JSON.stringify(data);
    } else url += "?" + new URLSearchParams(data);
    const response = await window.ConnectUI.request(url, options);
    if (!response.ok) {
      if(endpoint===desktopBankBase||endpoint===statementBase){
        const known=["Confirm the read-only diagnostic scope first.","Choose QuickBooks Desktop first.","Select a saved statement and snapshot.","Exact draft revision required.","Statement belongs to another company or revision.","Save a balanced Bank Statement first.","Desktop bank capture supports up to 93 days.","Select an exact active bank account.","Company file must match the selected master snapshot.","Verified company file required.","Invalid period or currency.","Institution and account last four digits required.","Use YYYY-MM-DD dates.","Use exact decimal amounts, without currency symbols or commas.","At least one statement row required.","Rows must have descriptions and dates within the statement period.","Rows with running balances must be chronological.","Another Desktop read or posting window is active. Finish or close it first.","Disable the scheduled test before starting a manual test.","Persistent Desktop session is active.","Close the active Desktop session before starting a bank comparison.","Company configuration changed.","Snapshot company or configuration revision differs.","Snapshot integrity check failed.","Complete the authorized Desktop bank capture first.","Complete every selected query first.","Open an editable current draft.","Select the same saved comparison, snapshot and account.","Live Desktop comparison evidence required.","Comparison revision changed.","Snapshot changed.","Draft changed. Reopen it before saving.","Select at least one master type."];
        let messages=[];try{const body=await response.json();messages=JSON.parse(body._server_messages||"[]").map(item=>JSON.parse(item).message);}catch(_){}
        throw Error(known.find(message=>messages.includes(message))||"QuickBooks comparison failed (HTTP "+response.status+"). Check saved statement, connection and server logs.");
      }
      if(endpoint===libraryBase||endpoint===base){
        const known=["Wait for automatic OCR to finish before saving or submitting.","Screening rejected this original. It cannot be submitted for approval.","Only drafts without active OCR can be recycled.","Review history must be retained.","Document is in the recycle bin. Restore it first.","Document is not in the recycle bin.","Draft changed. Reopen it before saving.","Favorite limit reached.","Document belongs to another company.","Folder is outside the selected company."];
        let messages=[];try{const body=await response.json();messages=JSON.parse(body._server_messages||"[]").map(item=>JSON.parse(item).message);}catch(_){}
        throw Error(known.find(message=>messages.includes(message))||"Document request failed. Check permissions, document limits and server logs.");
      }
      if(endpoint===shareBase){
        const known=["Share up to 25 approved originals per folder snapshot.","Confirm sharing these exact approved originals.","Invalid document selection.","Company configuration changed. Reload first.","Recipient is outside the selected company.","Folder snapshot changed. Preview again before sharing.","Document is no longer eligible for sharing.","Document and recipient scope differs.","Choose a new portal folder name."];
        let messages=[];try{const body=await response.json();messages=JSON.parse(body._server_messages||"[]").map(item=>JSON.parse(item).message);}catch(_){}
        throw Error(known.find(message=>messages.includes(message))||"Sharing request failed. Check membership and approved document scope.");
      }
      if(endpoint===copyBase){
        const known=["Company configuration changed. Reload first.","Original is outside the current company configuration.","Invalid copy reference.","Copy is outside the selected folder.","Company copy limit reached.","Document folder changed. Refresh files first.","Choose a different folder without the original.","Folder changed. Refresh files first.","Folder tree is invalid.","Copy up to 30 folders at a time.","Cannot copy a folder into itself or its descendants.","Company folder limit reached.","Folder depth limit reached.","Copy up to 100 file references at a time.","A folder with this name already exists here.","Document is in the recycle bin. Restore it first."];
        let messages=[];try{const body=await response.json();messages=JSON.parse(body._server_messages||"[]").map(item=>JSON.parse(item).message);}catch(_){}
        throw Error(known.find(message=>messages.includes(message))||"Copy request failed. Check the selected folder and server logs.");
      }
      if(endpoint===folderBase){
        const known=["Enter a folder name.","Use a folder name of 1–80 characters without path separators or special characters.","Invalid folder.","Folder is outside the selected company.","Company configuration changed. Reload first.","Folder depth limit reached.","A folder with this name already exists here.","Company folder limit reached.","Document belongs to another company.","Document folder changed. Refresh files first.","Folder changed. Refresh files first.","Document changed. Refresh files first.","Keep the original file extension.","Filename must not exceed 140 characters.","Invalid filename","Unsafe filename","Reserved filename"];
        let messages=[];try{const body=await response.json();messages=JSON.parse(body._server_messages||"[]").map(item=>JSON.parse(item).message);}catch(_){}
        throw Error(known.find(message=>messages.includes(message))||"Folder request failed. Refresh files and check server logs.");
      }
      if(endpoint===approvalBase){
        const known=["Wait for automatic OCR to finish before saving or submitting.","Screening rejected this original. It cannot be submitted for approval.","Save and mark ready using the current configuration first."];
        let messages=[];try{const body=await response.json();messages=JSON.parse(body._server_messages||"[]").map(item=>JSON.parse(item).message);}catch(_){}
        throw Error(known.find(message=>messages.includes(message))||"Approval request failed. Check the review and server logs.");
      }
      if(endpoint === ocrBase) {
        const known = ["Confirm authorized local OCR test and supported language.","Invalid OCR mode.","Full-document scanner and worker are not verified.","Isolated OCR worker is not enabled by the server operator.","Draft changed. Reopen it before saving.","Submitted or approved review is locked.","Company configuration changed.","Another OCR test is active.","OCR queue unavailable.","Complete screened OCR before viewing PDF pages.","Document changed. Rerun screened OCR before preview.","PDF preview page is outside the screened range.","PDF preview queue unavailable.","Verified OCR worker is required for PDF preview."];
        let messages=[];
        try { const body=await response.json(); messages=JSON.parse(body._server_messages||"[]").map(item=>JSON.parse(item).message); } catch (_) {}
        throw Error(known.find(message=>messages.includes(message)) || "OCR request failed (HTTP "+response.status+"). Refresh OCR status before retrying.");
      }
      throw Error("Request failed. Check permissions, document limits and server logs.");
    }
    const result = await response.json();
    if (!("message" in result)) throw Error("Unexpected server response.");
    return result.message;
  }
  async function perform(fn) {
    if (busy) return;
    busy=true;const finish=window.ConnectUI.begin(); controls();
    try { await fn(); }
    catch(error){if(el("doc-history-dialog").open){el("doc-history-note").textContent=error.message;}else if(el("doc-share-dialog").open){el("doc-share-status").textContent=error.message;}else if(el("doc-recycle-dialog").open){el("doc-recycle-status").textContent=error.message;}else if(el("doc-folder-dialog").open){el("doc-folder-status").textContent=error.message;}else if(el("doc-upload-panel").open){el("doc-upload-status").textContent=error.message;}else if(el("review-new-party").open){el("review-new-party-status").textContent=error.message;delete el("review-new-party-status").dataset.success;}else window.ConnectUI.notify(error.message); el("doc-status").textContent = error.message; }
    finally{finish(); busy = false; controls(); }
  }
  function discard() { return !dirty || window.ConnectUI.confirm("Discard unsaved accounting changes?"); }
  function reset() {
    openMasterPicker?.close();
    desktopBankSession=null;el("statement-advanced").open=false;el("accounting-review").querySelector(".review-extra-tools").open=false;el("statement-desktop-extended").checked=false;el("statement-desktop-password").value="";el("statement-desktop-credentials").hidden=true;el("statement-desktop-status").textContent="";
    sourceMouseInside=false;setQCMode(false);setSourceOpen(false);el("doc-source-status").textContent="";
    el("printed-review-fields").hidden=true;el("printed-review-grid").replaceChildren();
    el("qc-discount").value="";el("qc-freight").value="";el("qc-invoice-result").textContent="";
    qcFingerprint="";qcBalanceFingerprint="";qcBalanceMessage="";el("doc-source-zoom").value="100";el("doc-preview").style.removeProperty("--review-source-zoom");
    for(const check of el("qc-checklist").querySelectorAll("input"))check.checked=false;
    clearTimeout(ocrTimer); clearTimeout(previewTimer); previewTimer=null; previewPending=false; previewGeneration++;
    el("master-snapshot").replaceChildren(new Option("Select snapshot",""));
    if(el("review-new-party").open)el("review-new-party").close();
    if(pageUrl) URL.revokeObjectURL(pageUrl);
    pageUrl=null; pageNumber=1; pageCount=1; appliedResult=null; appliedSnapshot=null; initialOCRSaved=false; ocrState="";
    active = null; dirty = false; originalBlob = null; ocrResult = null; workerEnabled = false;autoOCRRetries=0;
    el("ocr-status").textContent = "Not run"; el("master-results").replaceChildren(); el("master-status").textContent = ""; el("mapping-results").replaceChildren(); el("mapping-status").textContent="";
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null; el("doc-preview").replaceChildren();
    el("doc-library").hidden=false;el("doc-detail-bar").hidden=true;
    el("doc-workspace").hidden = true; el("review-text").value = "";el("review-use-type").checked=false;
    el("review-notice").textContent = ""; el("review-classification").textContent = "";
    sheetReviews=[];el("worksheet-review").hidden=true;el("worksheet-select").replaceChildren();
    el("doc-save-status").textContent = ""; el("approval-status").textContent = ""; el("statement-summary").textContent=""; el("statement-results").replaceChildren(); el("statement-register").value=""; el("statement-account").replaceChildren(new Option("Select account",""));el("statement-account-status").textContent=""; el("statement-history").replaceChildren(new Option("Select comparison",""));
  }
  async function companies() {
    const rows = await rpc("list_configurations", {}, false, "/api/method/abenext_connect.finance.setup_api.");
    companyNames.clear();companyProviders.clear();for(const row of rows){companyNames.set(row.name,[row.business_name,row.company_hint]);companyProviders.set(row.name,row.provider);}
    el("doc-company").replaceChildren(new Option("Select a saved configuration", ""),
      ...rows.map(row => new Option(row.business_name + " · " + row.company_hint, row.name)));
    const params=new URLSearchParams(location.hash.slice(1));
    const target=params.get("document"),configuration=params.get("configuration");
    if(target&&configuration&&/^[a-f0-9]{64}$/.test(target)&&rows.some(row=>row.name===configuration)){
      history.replaceState(null,"",location.pathname+location.search);
      const doc=await rpc("open_document",{name:target});
      if(doc.configuration!==configuration)throw Error("Document belongs to another company.");
      el("doc-company").value=configuration;currentFolder=doc.library_folder||"";await refresh(target);await show(doc);
    }else if(rows.length===1){el("doc-company").value=rows[0].name;await refresh();}
  }
  function folderChain(id){
    const chain=[],seen=new Set();
    while(id&&chain.length<8&&!seen.has(id)){
      const row=folders.find(f=>f.name===id);if(!row)break;
      seen.add(id);chain.unshift(row);id=row.parent_folder||"";
    }
    return chain;
  }
  function folderLabel(id){return ["Files",...folderChain(id).map(f=>f.folder_name)].join(" / ");}
  function browseFolder(id){
    if(busy)return;
    perform(async()=>{if(!await discard())return;reset();currentFolder=id;await refresh();el("doc-status").textContent="";});
  }
  function renderFolders(){
    const path=el("doc-folder-path");
    path.replaceChildren();path.hidden=!currentFolder;
    const company=el("doc-company").selectedOptions[0]?.textContent||"";
    const chain=[{name:"",folder_name:"Documents"},...folderChain(currentFolder)];
    for(const [index,row] of (currentFolder?chain:[]).entries()){
      if(index){const sep=document.createElement("span");sep.textContent="›";sep.setAttribute("aria-hidden","true");path.append(sep);}
      const button=document.createElement("button");button.type="button";button.textContent=row.folder_name;
      if(row.name===currentFolder)button.setAttribute("aria-current","location");
      button.addEventListener("click",()=>browseFolder(row.name));path.append(button);
    }
    el("doc-saved").dataset.folderTitle=chain.length>1?chain[chain.length-1].folder_name:(el("doc-company").value?company.split(" · ")[0]:"Files");
    el("doc-saved").dataset.folderContext=el("doc-company").value+":"+currentFolder;
    controls();
  }
  el("doc-saved").connectBrowseFolder=id=>{
    if(folders.some(f=>f.name===id&&(f.parent_folder||"")===currentFolder))browseFolder(id);
  };
  async function refresh(selected = "") {
    const cfg=el("doc-company").value,select=el("doc-saved");
    // Clear stale data before navigating to another scope. If any read fails,
    // the previous company's rows must not remain actionable in the new folder.
    if(select.dataset.folderContext!==cfg+":"+currentFolder){
      select.replaceChildren(new Option("Select a saved document",""));
      select.dataset.favorites="[]";
    }
    const [nextFolders,favorites]=cfg?await Promise.all([
      rpc("list_folders",{configuration:cfg},false,folderBase),
      rpc("favorites",{configuration:cfg},false,libraryBase)
    ]):[[],[]];
    if(el("doc-company").value!==cfg)return;
    folders=nextFolders;
    if(currentFolder&&!folders.some(f=>f.name===currentFolder))currentFolder="";
    const folder=currentFolder;
    if(select.dataset.folderContext!==cfg+":"+folder)select.replaceChildren(new Option("Select a saved document",""));
    renderFolders();
    const [rows,copies]=cfg?await Promise.all([
      rpc("list_documents",{configuration:cfg,folder}),
      rpc("list_copies",{configuration:cfg,folder},false,copyBase)
    ]):[[],[]];
    if(el("doc-company").value!==cfg||currentFolder!==folder)return;
    const subfolders=folders.filter(row=>(row.parent_folder||"")===folder);
    el("doc-saved").dataset.favorites=JSON.stringify(favorites);
    el("doc-saved").replaceChildren(new Option("Select a saved document", ""),
      ...subfolders.map(row=>{
        const option=new Option(row.folder_name,"folder:"+row.name);
        option.dataset.itemKind="folder";option.dataset.folderId=row.name;
        option.dataset.listFields=JSON.stringify({original_name:row.folder_name,document_type:"Folder",name:row.name,size_label:"—",modified:String(row.modified||"").slice(0,16),owner:row.owner||"",ocr_status:"",review_status:""});
        return option;
      }),
      ...rows.map(row=>{
        const option=new Option((row.library_name||row.original_name)+" · "+row.review_status,row.name);
        const bytes=Number(row.byte_count)||0;
        const size=bytes>=1048576?(bytes/1048576).toFixed(1)+" MB":bytes>=1024?Math.round(bytes/1024)+" KB":bytes+" B";
        option.dataset.byteCount=String(bytes);option.dataset.itemKind="file";
        option.dataset.listFields=JSON.stringify({original_name:row.library_name||row.original_name,source_name:row.original_name,document_type:row.document_type,creation:row.creation,review_revision:row.review_revision,media_type:row.media_type,name:row.name,size_label:size,modified:String(row.modified||"").slice(0,16),owner:row.owner||"",ocr_status:row.ocr_status||"Not run",review_status:row.review_status});
        return option;
      }),...copies.map(row=>{
        const option=new Option(row.display_name+" · Linked copy","copy:"+row.name);
        option.dataset.itemKind="copy";option.dataset.copyId=row.name;option.dataset.byteCount=String(row.byte_count||0);
        const bytes=Number(row.byte_count)||0,size=bytes>=1048576?(bytes/1048576).toFixed(1)+" MB":bytes>=1024?Math.round(bytes/1024)+" KB":bytes+" B";
        option.dataset.listFields=JSON.stringify({original_name:row.display_name,document_type:"Linked copy",name:row.source_draft,size_label:size,modified:String(row.modified||"").slice(0,16),owner:row.owner||"",ocr_status:row.ocr_status||"Not run",review_status:row.review_status+" · Linked copy"});
        return option;
      }));
    el("doc-saved").value = selected;
  }
  function partyKind(kind){
    if(kind==="Sales Invoice"||kind==="Sales Receipt")return "Customer";
    if(kind==="Vendor Bill"||kind==="Utility Bill")return "Vendor";
    return "";
  }
  function printedParty(){
    const values=(ocrResult||appliedResult)?.field_review_notes?.["Printed party (verify direction and master ID)"];
    return Array.isArray(values)?values.join(" / "):"";
  }
  function partySearchName(kind="Customer",strict=false){
    const notes=(ocrResult||appliedResult)?.field_review_notes||{};
    const values=notes[kind==="Vendor"?"Printed vendor":"Printed customer"]||(!strict&&kind==="Customer"?notes["Printed party (verify direction and master ID)"]:null);
    return Array.isArray(values)&&values.length===1?values[0].slice(0,140):"";
  }
  function openPartyProposal(kind){
    if(!active||["Pending Approval","Approved for review"].includes(active.status))return;
    el("review-new-party-kind").value=kind;
    el("review-new-party-name").value=partySearchName(kind);
    el("review-new-party-email").value="";
    el("review-new-party-phone").value="";
    el("review-new-party-status").textContent="";
    delete el("review-new-party-status").dataset.success;
    el("review-new-party-title").textContent="New "+kind.toLowerCase();
    controls();
    if(!el("review-new-party").open)el("review-new-party").showModal();
    el("review-new-party-name").focus();
  }
  async function suggestPartyOptions(){
    if(!active||!el("master-snapshot").value)return;
    const snapshot=el("master-snapshot").value,name=active.name;
    const picker=el("accounting-fields").querySelector("[data-party-picker]");
    if(!picker)return;
    const kind=picker.dataset.masterPicker;
    const kinds=kind==="Vendor"?["Vendor"]:kind?[kind]:["Customer","Vendor"];
    const hints=[];
    for(const k of kinds){
      const printed=partySearchName(k);
      if(printed.length<2)continue;
      const data=await rpc("search",{name,snapshot,kind:k,query:printed},false,masterBase);
      if(active?.name!==name||el("master-snapshot").value!==snapshot||!picker.isConnected)return;
      const exact=data.matches.filter(r=>r.exact);
      if(exact.length===1&&!data.more){
        hints.push(k+" match: "+exact[0].name);
        // Matching a name does not establish buyer/seller direction. Only
        // select an exact candidate after an operator selects the type.
        if(kind===k&&partySearchName(k,true)===printed){
          const select=picker.querySelector("select");
          if(!select.value&&initialMappingDraft()&&appliedSnapshot!==null&&JSON.stringify(payload())===appliedSnapshot){
            if(!Array.from(select.options).some(o=>o.value===exact[0].list_id))select.append(new Option(exact[0].name,exact[0].list_id));
            const wasAutomatic=appliedSnapshot!==null&&JSON.stringify(payload())===appliedSnapshot;
            select.value=exact[0].list_id;dirty=true;
            if(wasAutomatic)appliedSnapshot=JSON.stringify(payload());
          }
        }
      }else if(exact.length>1)hints.push(k+": multiple exact matches; select manually");
      else if(k==="Customer"){
        // A spelling variation must never be treated as an exact identity.
        // Offer a narrow token search as a manual suggestion only.
        const words=printed.match(/[\p{L}\p{N}]{5,}/gu)||[];
        const token=words[words.length-1];
        if(token&&token.toLowerCase()!==printed.toLowerCase()){
          const near=await rpc("search",{name,snapshot,kind:k,query:token},false,masterBase);
          if(active?.name!==name||el("master-snapshot").value!==snapshot||!picker.isConnected)return;
          if(near.matches.length){
            hints.push("Possible customer: "+near.matches.slice(0,5).map(r=>r.name).join(" / ")+" (confirm manually)");
            if(kind===k){
              const select=picker.querySelector("select");
              for(const r of near.matches)if(!Array.from(select.options).some(o=>o.value===r.list_id))select.append(new Option(r.name,r.list_id));
            }
          }
        }
      }
    }
    const printed=kind?partySearchName(kind):printedParty();
    if(!printed)return;
    picker.querySelector(".connect-review-picker-hint").textContent=(hints.length?hints.join(" · "):"No unique exact match. Search or add a party.")+(!kind?" · Choose Sales Invoice or Vendor Bill above.":"");
    controls();
  }
  let openMasterPicker=null,masterPickerSequence=0;
  function masterPicker(kind, field, value="", id=""){
    const box=document.createElement("div");box.dataset.masterPicker=kind;
    box.className="connect-review-master-picker compact-master-picker";
    if(field==="Party")box.dataset.partyPicker="1";
    const select=document.createElement("select");select.dataset.reviewValue="1";
    if(id)select.id=id;select.setAttribute("aria-label",field);
    select.classList.add("desk-link-native");select.tabIndex=-1;select.setAttribute("aria-hidden","true");
    const placeholder=()=>new Option(kind?"Select "+kind.toLowerCase():"Confirm transaction direction","");
    select.append(placeholder());if(value)select.append(new Option("Previously selected ID: "+value,value));select.value=value;
    const wrap=document.createElement("div");wrap.className="desk-link-field";
    const input=document.createElement("input");input.type="search";input.maxLength=140;input.autocomplete="off";input.spellcheck=false;
    input.className="desk-link-input";input.id=id?id+"-link":"review-master-"+(++masterPickerSequence);
    input.setAttribute("role","combobox");input.setAttribute("aria-label",field);input.setAttribute("aria-autocomplete","list");input.setAttribute("aria-expanded","false");
    const arrow=document.createElement("span");arrow.className="desk-link-arrow";arrow.setAttribute("aria-hidden","true");
    const list=document.createElement("div");list.className="desk-link-options review-master-options";list.id=input.id+"-options";list.setAttribute("role","listbox");list.hidden=true;input.setAttribute("aria-controls",list.id);
    const hint=document.createElement("small");hint.className="connect-review-picker-hint";
    if(field==="Party"&&printedParty())hint.textContent="Printed party: "+printedParty();
    else if(!kind)hint.textContent="Confirm Sales Invoice or Vendor Bill first.";
    let timer=null,generation=0,highlight=-1,options=[];
    const selectedText=()=>select.value?(select.selectedOptions[0]?.textContent||""):"";
    function sync(){
      input.disabled=select.disabled||!kind;
      input.placeholder=select.options[0]?.textContent||"Select "+kind.toLowerCase();
      if(input.disabled)close();
      if(list.hidden)input.value=selectedText();
      input.title=selectedText();
    }
    box.syncMaster=sync;
    function close(){
      clearTimeout(timer);generation++;list.hidden=true;input.setAttribute("aria-expanded","false");
      input.removeAttribute("aria-activedescendant");input.value=selectedText();highlight=-1;
      if(openMasterPicker?.box===box)openMasterPicker=null;
    }
    function choose(option){
      if(select.disabled||!option)return;
      if(!Array.from(select.options).some(o=>o.value===option.value))select.append(new Option(option.text,option.value));
      select.value=option.value;close();sync();
      select.dispatchEvent(new Event("change",{bubbles:true}));
    }
    function showOptions(items,message=""){
      options=items;highlight=-1;input.removeAttribute("aria-activedescendant");list.replaceChildren();
      items.forEach((option,index)=>{
        const row=document.createElement("div");row.className="desk-link-option";row.id=list.id+"-"+index;row.setAttribute("role","option");row.setAttribute("aria-selected",String(option.value===select.value));row.textContent=option.text;
        row.addEventListener("pointerdown",event=>event.preventDefault());row.addEventListener("click",()=>choose(option));list.append(row);
      });
      if(message){const note=document.createElement("div");note.className="desk-link-empty";note.textContent=message;list.append(note);}
    }
    function place(){
      const rect=input.getBoundingClientRect(),width=Math.min(Math.max(rect.width,220),window.innerWidth-16);
      list.style.left=Math.max(8,Math.min(rect.left,window.innerWidth-width-8))+"px";
      list.style.width=width+"px";
      const below=window.innerHeight-rect.bottom;
      list.style.maxHeight=Math.max(90,Math.min(240,below>150?below-8:rect.top-8))+"px";
      list.style.top=below>150?rect.bottom+3+"px":"auto";
      list.style.bottom=below>150?"auto":window.innerHeight-rect.top+3+"px";
    }
    function open(){
      if(input.disabled||!active)return;
      if(openMasterPicker?.box!==box)openMasterPicker?.close();
      openMasterPicker={box,close,place};list.hidden=false;input.setAttribute("aria-expanded","true");
      place();showOptions(Array.from(select.options).map(o=>({value:o.value,text:o.textContent})),kind?"Type to search saved masters":"");
    }
    async function search(query,serial){
      const name=active?.name,snapshot=el("master-snapshot").value;
      if(!name||!snapshot||!kind||list.hidden)return;
      if(query.length===1){showOptions([], "Type at least 2 characters");return;}
      try{
        const data=await rpc("search",{name,snapshot,kind,query},false,masterBase);
        if(serial!==generation||list.hidden||!box.isConnected||active?.name!==name||el("master-snapshot").value!==snapshot)return;
        const items=data.matches.map(r=>({value:r.list_id,text:r.name+(r.subtype?" · "+r.subtype:"")}));
        if(!query)items.unshift({value:"",text:placeholder().textContent});
        showOptions(items,data.more?"Type to narrow results":items.some(o=>o.value)?"":"No matching master");
      }catch(error){if(serial===generation&&!list.hidden)showOptions([],"Master lookup unavailable");}
    }
    input.addEventListener("focus",()=>{open();input.select();});
    input.addEventListener("click",()=>{if(list.hidden)open();});
    input.addEventListener("input",()=>{
      if(list.hidden)open();
      const query=input.value.trim(),serial=++generation;clearTimeout(timer);
      showOptions([],query.length===1?"Type at least 2 characters":"Searching…");
      timer=setTimeout(()=>search(query,serial),220);
    });
    input.addEventListener("keydown",event=>{
      if(["ArrowDown","ArrowUp"].includes(event.key)){
        event.preventDefault();if(list.hidden)open();if(!options.length)return;
        highlight=highlight<0?(event.key==="ArrowDown"?0:options.length-1):(highlight+(event.key==="ArrowDown"?1:-1)+options.length)%options.length;
        Array.from(list.querySelectorAll('[role="option"]')).forEach((row,index)=>row.classList.toggle("is-highlighted",index===highlight));
        const row=list.querySelectorAll('[role="option"]')[highlight];if(row){input.setAttribute("aria-activedescendant",row.id);row.scrollIntoView({block:"nearest"});}
      }else if(event.key==="Enter"&&!list.hidden){event.preventDefault();if(options[highlight])choose(options[highlight]);else if(options.length===1)choose(options[0]);}
      else if(event.key==="Escape"||event.key==="Tab")close();
    });
    input.addEventListener("blur",close);
    select.addEventListener("change",()=>{close();sync();dirty=true;updateLineView();controls();});
    // The hidden select remains the sole persisted value. Never save typed
    // search text or guess an ID. Existing auto-mapping handlers use it too.
    new MutationObserver(sync).observe(select,{subtree:true,childList:true,attributes:true,attributeFilter:["disabled","selected","value","label"]});
    wrap.append(input,arrow,list);box.append(select,wrap,hint);
    if(field==="Party"){
      const evidence=document.createElement("div");evidence.className="review-party-evidence";
      const title=document.createElement("span");title.textContent="Detected on document";
      const printed=document.createElement("strong");printed.textContent=partySearchName(kind||"Customer")||printedParty()||"Not detected";
      evidence.append(title,printed);box.prepend(evidence);
      if(!kind)wrap.hidden=true;
      const buttons=document.createElement("div");buttons.className="review-party-actions";
      for(const k of (kind?[kind]:["Customer","Vendor"])){
        const create=document.createElement("button");create.type="button";create.textContent="+ New "+k;create.className="connect-new-party-action";
        create.addEventListener("click",()=>openPartyProposal(k));buttons.append(create);
      }
      box.append(buttons);
    }
    sync();return box;
  }
  document.addEventListener("pointerdown",event=>{if(openMasterPicker&&!openMasterPicker.box.contains(event.target))openMasterPicker.close();});
  window.addEventListener("resize",()=>openMasterPicker?.place());
  window.addEventListener("scroll",event=>{if(openMasterPicker&&!openMasterPicker.box.contains(event.target))openMasterPicker.close();},true);
  const transactionLayouts={
    "Bank Statement":{title:"Bank Statement",lines:"Bank transactions",theme:"bank"},
    "Credit Card Statement":{title:"Credit Card Statement",lines:"Card charges / payments",theme:"card"},
    "Sales Invoice":{title:"Create Invoice",party:"Customer / Job",reference:"Invoice #",date:"Invoice date",lines:"Invoice items",theme:"invoice"},
    "Invoice (direction unverified)":{title:"Invoice review",party:"Party",reference:"Invoice #",date:"Invoice date",lines:"Invoice items",theme:"invoice"},
    "Vendor Bill":{title:"Enter Bills",party:"Vendor",reference:"Ref. no.",date:"Bill date",due:"Bill due",lines:"Expenses / Items",theme:"bill"},
    "Utility Bill":{title:"Enter Bills",party:"Vendor",reference:"Ref. no.",date:"Bill date",due:"Bill due",lines:"Expenses / Items",theme:"bill"},
    "Sales Receipt":{title:"Sales Receipt",party:"Customer / Job",reference:"Receipt #",date:"Date",lines:"Receipt items",theme:"invoice"},
    "Cheque":{title:"Write Checks",party:"Pay to the order of",reference:"Check no.",date:"Check date",lines:"Expense allocations",theme:"check"},
    "Deposit Slip":{title:"Make Deposits",party:"Received from",reference:"Reference",date:"Deposit date",lines:"Deposit allocations",theme:"deposit"}
  };
  let lineView="all",showExtraColumns=false;
  function transactionLayout(kind){return transactionLayouts[kind]||{title:kind,lines:"Transaction / statement rows",theme:"generic"};}
  function displayField(field,kind){
    const l=transactionLayout(kind);
    if(l.theme==="card")return ({"Institution":"Card issuer","Account Last Four":"Card last four","Opening Balance":"Previous balance","Closing Balance":"New balance"})[field]||field;
    if(l.theme==="bank")return ({"Institution":"Bank name","Account Last Four":"Account last four","Period Start":"Statement from","Period End":"Statement to"})[field]||field;
    return ({"Party":l.party,"Reference":l.reference,"Date":l.date,"Due Date":l.due,"Total":l.theme==="bill"?"Amount due":l.theme==="deposit"?"Deposit total":l.theme==="check"?"Check amount":"Total"})[field]||field;
  }
  function orderedFields(schema,kind){
    const theme=transactionLayout(kind).theme;
    const preferred=["invoice","bill"].includes(theme)?["Party","Date","Reference","Due Date","Currency","Subtotal","Tax","Total"]:["check","deposit"].includes(theme)?["QuickBooks Account","Date","Reference","Party","Payment Method","Currency","Total"]:["bank","card"].includes(theme)?["Institution","Account Last Four","Currency","Period Start","Period End","Opening Balance","Closing Balance"]:[];
    return [...preferred.filter(f=>schema.fields.includes(f)),...schema.fields.filter(f=>!preferred.includes(f))];
  }
  function orderedColumns(schema,kind){
    const theme=transactionLayout(kind).theme;
    const preferred=["invoice","bill"].includes(theme)?["QuickBooks Item/Account","Quantity","Description","Rate","Amount","QuickBooks Account"]:["check","deposit"].includes(theme)?["QuickBooks Account","Description","Amount","Linked Transaction"]:[];
    return [...preferred.filter(f=>schema.columns.includes(f)),...schema.columns.filter(f=>!preferred.includes(f))];
  }
  function displayColumn(column,kind){
    const theme=transactionLayout(kind).theme;
    if(column==="QuickBooks Item/Account")return "Item";
    if(column==="QuickBooks Account")return "Account";
    if(column==="Description"&&["check","deposit"].includes(theme))return "Memo / Description";
    return column;
  }
  function rowValue(row,column){
    const cell=Array.from(row.cells).find(td=>td.dataset.column===column);
    return (cell?.querySelector("[data-review-value]")||cell?.querySelector("input"))?.value||"";
  }
  function renderPrintedFields(){
    const panel=el("printed-review-fields"),grid=el("printed-review-grid");
    grid.replaceChildren();
    const kind=el("accounting-type").value;
    const evidence=ocrResult?.suggested_type===kind?ocrResult:appliedResult?.suggested_type===kind?appliedResult:null;
    const invoiceKinds=["Sales Invoice","Vendor Bill","Invoice (direction unverified)","Utility Bill","Sales Receipt","Credit Note","Debit Note"];
    const source=invoiceKinds.includes(kind)&&invoiceKinds.includes(ocrResult?.suggested_type)?ocrResult:evidence;
    const groups=source?.printed_fields||{};
    for(const [field,values] of Object.entries(groups)){
      if(!Array.isArray(values)||!values.length)continue;
      const item=document.createElement("div"),label=document.createElement("span"),value=document.createElement("strong");
      label.textContent=field;value.textContent=values.join(" / ");
      if(values.length>1){item.className="printed-conflict";value.title="Conflicting printed values; verify the original.";}
      item.append(label,value);grid.append(item);
    }
    panel.hidden=!grid.children.length;
  }
  function updateLineView(){
    if(!active)return;
    const kind=el("accounting-type").value,theme=transactionLayout(kind).theme;
    const rows=Array.from(el("accounting-rows").rows);
    const tabs=el("qb-line-tabs");tabs.hidden=theme!=="bill";
    for(const button of tabs.querySelectorAll("button"))button.setAttribute("aria-pressed",String(button.dataset.lineView===lineView));
    if(theme==="bill"){
      const schema=active.catalog[kind];
      const order=lineView==="expenses"?["QuickBooks Account","Amount","Description","QuickBooks Item/Account","Quantity","Rate"]:orderedColumns(schema,kind);
      for(const row of [el("accounting-head").rows[0],...rows]){
        const cells=Array.from(row.cells);
        for(const column of [...order,"Action"]){
          const cell=cells.find(td=>td.dataset.column===column||(column==="Action"&&!td.dataset.column));
          if(cell)row.append(cell);
        }
      }
    }
    const optional=["Bank Statement","Credit Card Statement","Loan Statement"].includes(kind)?["Reference","Balance","Match Status"]:["Sales Invoice","Sales Receipt","Invoice (direction unverified)"].includes(kind)?["QuickBooks Account"]:theme==="bill"?(lineView==="expenses"?["QuickBooks Item/Account","Quantity","Rate"]:lineView==="items"?["QuickBooks Account"]:[]):[];
    const hiddenColumns=optional.filter(column=>!showExtraColumns&&!rows.some(row=>rowValue(row,column).trim()));
    const toggle=el("qb-extra-columns");
    toggle.hidden=!optional.some(column=>!rows.some(row=>rowValue(row,column).trim()));
    toggle.textContent=showExtraColumns?"Hide empty columns":"More columns";
    toggle.setAttribute("aria-expanded",String(showExtraColumns));
    for(const row of [el("accounting-head").rows[0],...rows])for(const cell of row.cells)cell.hidden=hiddenColumns.includes(cell.dataset.column);
    let shown=0;
    for(const row of rows){
      const item=rowValue(row,"QuickBooks Item/Account"),account=rowValue(row,"QuickBooks Account");
      const group=account&&!item?"expenses":item&&!account?"items":row.dataset.lineGroup||"items";
      // Mixed mappings remain visible in both tabs, and all rows are saved.
      row.hidden=theme==="bill"&&lineView!=="all"&&group!==lineView&&!(item&&account);
      if(!row.hidden)shown++;
    }
    el("qb-lines-empty").hidden=shown>0;
    el("qb-lines-empty").textContent=theme==="bill"&&lineView!=="all"?"No lines in this view. Add a row or select All lines.":"No lines yet. Add a row to continue.";
    el("accounting-add-row").textContent=theme==="bill"&&lineView!=="all"?"+ Add "+(lineView==="expenses"?"expense":"item"):"+ Add row";
    const totals=el("qb-review-totals");totals.replaceChildren();
    renderPrintedFields();
    const schema=active.catalog[kind];
    for(const field of ["Subtotal","Tax","Total"]){
      if(!schema.fields.includes(field))continue;
      const value=el("accounting-field-"+schema.fields.indexOf(field))?.value||"";
      const line=document.createElement("div"),label=document.createElement("span"),amount=document.createElement("strong");
      line.dataset.total=field;label.textContent=displayField(field,kind);amount.textContent=value||"—";line.append(label,amount);totals.append(line);
    }
    totals.hidden=!totals.children.length;
  }
  el("qb-extra-columns").addEventListener("click",()=>{showExtraColumns=!showExtraColumns;updateLineView();});
  el("qb-line-tabs").addEventListener("click",event=>{
    const button=event.target.closest("[data-line-view]");
    if(!button||!active||busy)return;lineView=button.dataset.lineView;updateLineView();
  });
  function appendRow(schema, rowData = {}) {
    const body = el("accounting-rows");
    if (body.children.length >= 200) return;
    const row = document.createElement("tr"),kind=el("accounting-type").value;
    row.dataset.lineGroup=rowData["QuickBooks Account"]&&!rowData["QuickBooks Item/Account"]?"expenses":lineView==="expenses"?"expenses":"items";
    for (const column of orderedColumns(schema,kind)) {
      const td = document.createElement("td");td.dataset.column=column;
      if(column==="QuickBooks Item/Account"||column==="QuickBooks Account"){
        td.append(masterPicker(column==="QuickBooks Item/Account"?"Item":"Account",column==="QuickBooks Item/Account"?"QuickBooks Item":column,rowData[column]||""));row.append(td);continue;
      }
      const input = document.createElement("input");
      input.type = "text"; input.maxLength = 256; input.autocomplete = "off";
      input.setAttribute("aria-label", column); input.value = rowData[column] || "";
      if(column==="Date")input.classList.add("review-row-date");
      if(column==="Description"){input.classList.add("review-row-description");input.title=input.value;input.addEventListener("input",()=>input.title=input.value);}
      td.append(input); row.append(td);
    }
    const td = document.createElement("td"), remove = document.createElement("button");
    remove.type = "button"; remove.textContent = "×";remove.className="review-row-remove";remove.title="Remove row";remove.setAttribute("aria-label","Remove row");
    remove.addEventListener("click", () => { row.remove(); dirty = true;updateLineView();controls(); });
    td.append(remove); row.append(td); body.append(row);
  }
  function render(kind, values = {}, rows = []) {
    if(el("accounting-type").dataset.current!==kind){el("qc-discount").value="";el("qc-freight").value="";}
    const schema = active.catalog[kind];
    el("accounting-type").value = kind;
    el("accounting-type").dataset.current = kind;
    el("review-direction-actions").hidden=kind!=="Invoice (direction unverified)";
    el("accounting-route").textContent = "QuickBooks review: " + schema.quickbooks_review;
    const layout=transactionLayout(kind);lineView="all";showExtraColumns=false;
    el("accounting-review").dataset.transactionLayout=layout.theme;
    el("qb-form-title").textContent=layout.title;
    el("qb-lines-title").textContent=layout.lines;
    el("qb-lines-help").textContent=layout.theme==="bill"?"Expenses use account mappings; Items use item mappings. All lines are retained when switching tabs. Account-based posting is not yet supported.":layout.theme==="check"||layout.theme==="deposit"?"Review account mappings and amounts against the source. This is a draft, not a bank transaction.":["generic","bank","card"].includes(layout.theme)?"Review suggested rows and enter missing values. Match existing transactions before posting.":"Confirm item, quantity, rate and amount against the original."; 
    el("accounting-fields").replaceChildren(...orderedFields(schema,kind).map(field => {
      const i=schema.fields.indexOf(field),label = document.createElement("label");label.dataset.field=field;
      if(field==="Party"&&schema.columns.includes("QuickBooks Item/Account")){
        const group=document.createElement("div");group.className="review-party-group";
        group.dataset.field=field;label.textContent=displayField(field,kind);label.htmlFor="accounting-field-"+i;
        group.append(label,masterPicker(partyKind(kind),field,values[field]||"","accounting-field-"+i));return group;
      }
      if(field==="QuickBooks Account"){
        label.textContent="QuickBooks account";label.htmlFor="accounting-field-"+i;
        const group=document.createElement("div");group.dataset.field=field;group.className="qb-header-account";group.append(label,masterPicker("Account",field,values[field]||"","accounting-field-"+i));return group;
      }
      const input = document.createElement("input");
      input.id = "accounting-field-" + i; input.type = "text"; input.maxLength = 256; input.autocomplete = "off";
      input.value = values[field] || ""; label.htmlFor = input.id; label.textContent = displayField(field,kind); label.append(input); return label;
    }));
    const row = document.createElement("tr");
    for (const column of [...orderedColumns(schema,kind), "Action"]) {
      const th = document.createElement("th"); th.scope = "col";th.dataset.column=column; th.textContent = displayColumn(column,kind); row.append(th);
    }
    el("accounting-head").replaceChildren(row); el("accounting-rows").replaceChildren();
    for (const item of rows) appendRow(schema, item);
    updateLineView();
  }
  async function show(doc) {
    reset(); active = doc; el("doc-filename").textContent = doc.original_name;
    el("review-state").textContent = doc.status;
    el("accounting-type").replaceChildren(...Object.keys(doc.catalog).map(kind => new Option(kind,kind)));
    render(doc.review.kind, doc.review.fields, doc.review.rows);
    el("doc-library").hidden=true;el("doc-detail-bar").hidden=false;
    el("doc-detail-name").textContent=doc.original_name;
    el("doc-workspace").hidden = false;
    el("doc-workspace").scrollIntoView({block:"start",behavior:"auto"});
    // Status and field suggestions must remain available even if the original
    // download response or native browser viewer is unavailable.
    const holder=el("doc-preview");
    holder.textContent=doc.media_type==="application/pdf"?"PDF preview is available after screened OCR.":imageDocument(doc)?"Loading original image…":"Spreadsheet original · Download to view all cells. Extracted accounting data appears below.";
    el("doc-status").textContent="";
    try { await refreshOCR(true); } catch(error) { el("ocr-status").textContent=error.message; }
    try {
      const response=await window.ConnectUI.request(base+"original?"+new URLSearchParams({name:doc.name}),{credentials:"same-origin",cache:"no-store"});
      if(!response.ok)throw Error("Original download unavailable.");
      const blob=await response.blob();
      if(blob.type.split(";")[0]!==doc.media_type || blob.size!==Number(doc.size))throw Error("Original download response could not be verified.");
      originalBlob=blob;
      if(imageDocument(doc)){
        previewUrl=URL.createObjectURL(blob);
        const img=document.createElement("img");img.alt="Original document";img.src=previewUrl;holder.replaceChildren(img);
      }
    } catch(error) {
      el("doc-status").textContent=error.message;
      if(doc.media_type!=="application/pdf")holder.textContent=error.message;
    }
    try { await refreshMasters(); } catch(error) { el("master-status").textContent=error.message; }
    try { await refreshInvoiceDuplicates(); } catch(error) { el("approval-status").textContent="Local duplicate check unavailable."; }
    try { await rpc("remember",{configuration:doc.configuration,name:doc.name},true,historyBase); } catch(error) { console.warn("Recent file preference could not be saved."); }
  }
  function requestPage(page=1) {
    clearTimeout(previewTimer);
    const generation=++previewGeneration, name=active?.name;
    if(!name||active.media_type!=="application/pdf")return;
    const holder=el("doc-preview");
    if(pageUrl){URL.revokeObjectURL(pageUrl);pageUrl=null;}
    pageNumber=page;holder.textContent="Preparing screened PDF page "+page+"…";
    let attempts=0;
    previewPending=true;
    const poll=async()=>{
      if(generation!==previewGeneration||active?.name!==name)return;
      try{
        const result=await rpc("preview_page",{name,page},true,ocrBase);
        if(generation!==previewGeneration||active?.name!==name)return;
        if(result.status==="Queued"){
          if(++attempts>=100)throw Error("PDF preview is still queued. Refresh OCR status to retry.");
          previewTimer=setTimeout(poll,3000);return;
        }
        if(result.status!=="Ready"||typeof result.image!=="string")throw Error("PDF preview unavailable. Download the original or refresh OCR status.");
        previewTimer=null;previewPending=false;pageCount=result.pages;
        const bytes=Uint8Array.from(atob(result.image),c=>c.charCodeAt(0));
        pageUrl=URL.createObjectURL(new Blob([bytes],{type:"image/png"}));
        const img=document.createElement("img");img.alt="Original PDF page "+page;img.src=pageUrl;
        const nav=document.createElement("div");nav.className="doc-actions";
        const previous=document.createElement("button"),next=document.createElement("button"),label=document.createElement("span");
        previous.type=next.type="button";previous.textContent="Previous";next.textContent="Next";
        previous.disabled=page<=1;next.disabled=page>=pageCount;label.textContent="Page "+page+" of "+pageCount;
        previous.addEventListener("click",()=>requestPage(page-1));next.addEventListener("click",()=>requestPage(page+1));
        nav.append(previous,label,next);holder.replaceChildren(nav,img);
      }catch(error){
        if(generation!==previewGeneration||active?.name!==name)return;
        previewTimer=null;previewPending=false;holder.textContent=error.message;
        const retry=document.createElement("button");retry.type="button";retry.textContent="Retry preview";retry.addEventListener("click",()=>requestPage(page));holder.append(retry);
      }
    };
    void poll();
  }
  function encoded(file) {
    return new Promise((resolve,reject) => {
      const reader = new FileReader(); reader.onerror = () => reject(Error("File could not be read."));
      reader.onload = () => resolve(String(reader.result).split(",")[1]); reader.readAsDataURL(file);
    });
  }
  el("doc-company").addEventListener("change", async () => {
    if (!(await discard())) { el("doc-company").value = active ? active.configuration : ""; return; }
    perform(async () => { reset();currentFolder=""; await refresh(); });
  });
  async function resolveCopy(name){return rpc("resolve",{configuration:el("doc-company").value,name,folder:currentFolder},false,copyBase);}
  el("doc-saved").connectOpenCopy=name=>perform(async()=>{
    if(!await discard())return;
    const ref=await resolveCopy(name),doc=await rpc("open_document",{name:ref.name});
    if(doc.configuration!==el("doc-company").value)throw Error("Document company differs.");
    await show(doc);el("doc-detail-name").textContent=ref.display_name+" · Linked copy";el("doc-status").textContent="Linked copy opened. Changes affect the same original accounting draft.";
  });
  el("doc-saved").connectRemoveCopy=(name,label)=>perform(async()=>{
    if(!await window.ConnectUI.confirm("Remove linked copy "+label+"? The original is retained."))return;
    await rpc("remove_copy",{configuration:el("doc-company").value,name,folder:currentFolder},true,copyBase);
    await refresh();window.ConnectUI.notify("Linked copy removed.","success");
  });
  el("doc-saved").connectFavorite=(reference,enabled)=>perform(async()=>{
    const values=await rpc("set_favorite",{configuration:el("doc-company").value,reference,enabled},true,libraryBase);
    el("doc-saved").dataset.favorites=JSON.stringify(values);
  });
  async function recycleFile(name,revision){
    await rpc("recycle",{configuration:el("doc-company").value,name,expected_revision:revision},true,libraryBase);
  }
  el("doc-saved").connectDelete=(name,label,report)=>perform(async()=>{
    if(dirty){report("Save or discard unsaved changes first.");return;}
    const doc=await rpc("open_document",{name});
    if(doc.configuration!==el("doc-company").value)throw Error("Document company differs.");
    if(!await window.ConnectUI.confirm("Move "+label+" to Recycle Bin? You can restore it later."))return;
    await recycleFile(name,doc.revision);await refresh();report("Moved to Recycle Bin.");
  });
  const historyDialog=el("doc-history-dialog");
  function historyMode(title,search=false){
    el("doc-history-title").textContent=title;el("doc-global-search").hidden=!search;
    el("doc-history-note").textContent="";el("doc-history-results").replaceChildren();el("doc-history-results").hidden=false;
    el("doc-version-detail").hidden=true;el("doc-version-content").replaceChildren();
    if(!historyDialog.open)historyDialog.showModal();
  }
  function historyRow(title,detail,action,handler){
    const row=document.createElement("div"),info=document.createElement("div"),name=document.createElement("strong"),meta=document.createElement("p");
    row.className="review-history-row";name.textContent=title;meta.textContent=detail;info.append(name,meta);row.append(info);
    if(handler){const button=document.createElement("button");button.type="button";button.textContent=action;button.addEventListener("click",()=>perform(handler));row.append(button);}
    el("doc-history-results").append(row);
  }
  function renderFound(rows){
    el("doc-history-results").replaceChildren();
    for(const row of rows)historyRow(row.library_name||row.original_name,[folderLabel(row.library_folder||""),row.review_status,row.document_type].filter(Boolean).join(" · "),"Open",async()=>{
      if(!await discard())return;
      const doc=await rpc("open_document",{name:row.name});
      if(doc.configuration!==el("doc-company").value)throw Error("Document company differs.");
      historyDialog.close();currentFolder=doc.library_folder||"";await show(doc);
    });
    controls();
  }
  el("doc-history-close").addEventListener("click",()=>{if(!busy)historyDialog.close();});
  historyDialog.addEventListener("cancel",event=>{if(busy)event.preventDefault();});
  el("doc-recent").addEventListener("click",()=>perform(async()=>{
    historyMode("Recent files");const rows=await rpc("recent",{configuration:el("doc-company").value},false,historyBase);
    renderFound(rows);el("doc-history-note").textContent=rows.length?rows.length+" recently opened originals":"No recently opened files yet.";
  }));
  async function searchAll(){
    const query=el("doc-global-query").value.trim();
    if(/[%_\\]/.test(query))throw Error("Search without wildcard characters.");
    const result=await rpc("search",{configuration:el("doc-company").value,query,status:el("doc-global-status").value},false,historyBase);
    renderFound(result.items);el("doc-history-note").textContent=result.more?"First 50 matches. Refine your search.":result.items.length+" matching originals";
  }
  el("doc-search-all").addEventListener("click",()=>perform(async()=>{
    historyMode("Search all folders",true);el("doc-global-query").value="";el("doc-global-status").value="";await searchAll();
  }));
  el("doc-global-search").addEventListener("submit",event=>{event.preventDefault();perform(searchAll);});
  el("doc-activity").addEventListener("click",()=>perform(async()=>{
    if(!active)return;historyMode("History & activity");const name=active.name,configuration=active.configuration;
    const data=await rpc("timeline",{configuration,name},false,historyBase),current=data.current;
    historyRow("Current saved revision "+current.revision,current.status+" · "+current.ocr_status+" · Last updated "+current.modified+" by "+current.modified_by);
    historyRow("Original created",current.created+" · "+current.owner);
    for(const row of data.events)historyRow(row.event+(row.event==="Review version"?" "+row.revision:""),[row.creation,row.actor,row.detail].filter(Boolean).join(" · "), "View version",row.event==="Review version"?async()=>{
      const version=await rpc("version",{configuration,name,reference:row.name},false,historyBase);
      const holder=el("doc-version-content");holder.replaceChildren();
      const heading=document.createElement("h3");heading.textContent="Review revision "+version.revision;holder.append(heading);
      const caption=document.createElement("p");caption.textContent=version.review.kind+" · "+version.creation+" · Recorded by "+version.actor;holder.append(caption);
      const fields=document.createElement("dl");fields.className="review-version-fields";
      for(const [key,value] of Object.entries(version.review.fields||{})){const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=key;dd.textContent=value||"—";fields.append(dt,dd);}holder.append(fields);
      const rows=version.review.rows||[];
      if(rows.length){
        const wrap=document.createElement("div"),table=document.createElement("table"),head=table.createTHead().insertRow(),body=table.createTBody(),keys=[...new Set(rows.flatMap(row=>Object.keys(row)))];
        wrap.className="accounting-table-wrap";table.className="accounting-table";
        for(const key of keys){const th=document.createElement("th");th.textContent=key;head.append(th);}
        for(const row of rows){const tr=body.insertRow();for(const key of keys)tr.insertCell().textContent=row[key]||"—";}
        wrap.append(table);holder.append(wrap);
      }
      el("doc-history-results").hidden=true;el("doc-version-detail").hidden=false;
    }:null);
    for(const row of data.approvals)historyRow("Approval · "+row.status,"Revision "+row.draft_revision+" · Submitted "+row.submitted_at+" by "+row.submitted_by+(row.decided_at?" · Decided "+row.decided_at+" by "+row.decided_by:""));
    el("doc-history-note").textContent="Read-only saved review versions and recorded activity. Earlier overwritten versions cannot be recovered."+(data.more?" Showing latest 100 events.":"");
    controls();
  }));
  el("doc-version-back").addEventListener("click",()=>{el("doc-version-detail").hidden=true;el("doc-history-results").hidden=false;});
  const shareDialog=el("doc-share-dialog");
  el("doc-share-folder").addEventListener("click",()=>perform(async()=>{
    const data=await rpc("preview",{configuration:el("doc-company").value,folder:currentFolder},false,shareBase);
    shareDocuments=data.documents;shareDone=false;
    el("doc-share-source").textContent=folderLabel(currentFolder);
    el("doc-share-member").replaceChildren(new Option("Select member",""),...data.members.map(row=>new Option(row.user,row.name)));
    el("doc-share-name").value=(folderChain(currentFolder).at(-1)?.folder_name||"Shared documents")+" - Approved";
    el("doc-share-consent").checked=false;
    const list=el("doc-share-files");list.replaceChildren();
    for(const row of shareDocuments){const p=document.createElement("div");p.className="review-upload-queue-row";p.textContent=row.library_name||row.original_name;list.append(p);}
    el("doc-share-status").textContent=!shareDocuments.length?"No approved originals in this folder.":!data.members.length?"No enabled customer member for this company. Assign one in Customers first.":shareDocuments.length+" approved original(s) eligible. Previously assigned grants will be left unchanged.";
    shareDialog.showModal();controls();
  }));
  el("doc-share-close").addEventListener("click",()=>{if(!busy)shareDialog.close();});
  shareDialog.addEventListener("cancel",event=>{if(busy)event.preventDefault();});
  for(const id of ["doc-share-member","doc-share-name","doc-share-consent"])el(id).addEventListener("input",controls);
  el("doc-share-submit").addEventListener("click",()=>perform(async()=>{
    if(!shareDialog.open||shareDone||!shareDocuments.length||!el("doc-share-consent").checked)return;
    const result=await rpc("share",{configuration:el("doc-company").value,folder:currentFolder,membership:el("doc-share-member").value,portal_folder_name:el("doc-share-name").value.trim(),documents:shareDocuments.map(row=>row.name),confirmation:"EXPLICIT_APPROVED_FOLDER_SNAPSHOT"},true,shareBase);
    shareDone=true;el("doc-share-status").textContent=result.created+" new read-only grant(s) prepared · "+result.existing+" existing grant(s) unchanged. Portal licensing remains required.";controls();
  }));
  const recycleDialog=el("doc-recycle-dialog");
  async function loadRecycleBin(){
    const rows=await rpc("recycled",{configuration:el("doc-company").value},false,libraryBase);
    const list=el("doc-recycle-rows");list.replaceChildren();
    if(!rows.length){list.textContent="Recycle Bin is empty.";return;}
    for(const row of rows){
      const item=document.createElement("div"),info=document.createElement("div"),label=document.createElement("strong"),meta=document.createElement("p"),restore=document.createElement("button");
      item.className="review-upload-queue-row";label.textContent=row.library_name||row.original_name;
      meta.textContent=folderLabel(row.library_folder||"")+" · "+String(row.library_recycled_at||"").slice(0,16);
      restore.type="button";restore.textContent="Restore";info.append(label,meta);item.append(info,restore);list.append(item);
      restore.addEventListener("click",()=>perform(async()=>{
        await rpc("restore",{configuration:el("doc-company").value,name:row.name,expected_revision:Number(row.review_revision||0)},true,libraryBase);
        await loadRecycleBin();await refresh();el("doc-recycle-status").textContent="File restored to its original folder.";
      }));
    }
    controls();
  }
  el("doc-recycle-bin").addEventListener("click",()=>perform(async()=>{
    el("doc-recycle-status").textContent="";await loadRecycleBin();recycleDialog.showModal();
  }));
  el("doc-recycle-close").addEventListener("click",()=>{if(!busy)recycleDialog.close();});
  recycleDialog.addEventListener("cancel",event=>{if(busy)event.preventDefault();});
  el("doc-saved").connectDownload=(name,label,shortcut=false)=>perform(async()=>{
    if(shortcut){const ref=await resolveCopy(name);name=ref.name;label=ref.display_name;}
    // Read through the same private, integrity-checked original endpoint.
    // Never navigate to a public file URL or render an untrusted download.
    const doc=await rpc("open_document",{name});
    if(doc.configuration!==el("doc-company").value)throw Error("Document company differs. Refresh files.");
    const response=await window.ConnectUI.request(base+"original?"+new URLSearchParams({name}),{credentials:"same-origin",cache:"no-store"});
    if(!response.ok)throw Error("Download unavailable.");
    const blob=await response.blob();
    if(blob.type.split(";")[0]!==doc.media_type||blob.size!==Number(doc.size))throw Error("Original download response could not be verified.");
    downloadBlob(blob,shortcut?label:doc.library_name||doc.original_name||label);
  });
  el("doc-saved").connectBulkDownload=names=>perform(async()=>{
    if(!Array.isArray(names)||names.length<1||names.length>10)throw Error("Select 1–10 files.");
    const response=await window.ConnectUI.request(base+"download_archive",{method:"POST",credentials:"same-origin",cache:"no-store",headers:{"Content-Type":"application/json","X-Frappe-CSRF-Token":app.dataset.csrf},body:JSON.stringify({configuration:el("doc-company").value,folder:currentFolder,names})});
    if(!response.ok)throw Error("ZIP download failed. Select up to 25 MiB of files from this folder and refresh if needed.");
    const blob=await response.blob();
    if(blob.type.split(";")[0]!=="application/zip"||blob.size>26*1024*1024||blob.size<22)throw Error("Unexpected ZIP response.");
    const signature=new Uint8Array(await blob.slice(0,4).arrayBuffer());
    if(signature.join(",")!=="80,75,3,4")throw Error("Invalid ZIP response.");
    downloadBlob(blob,"documents.zip");
  });
  el("doc-back").addEventListener("click",()=>perform(async()=>{
    if(!await discard())return;
    reset();el("doc-saved").value="";await refresh();el("doc-library").scrollIntoView({block:"start",behavior:"auto"});
  }));
  const folderDialog=el("doc-folder-dialog");
  function openFolderDialog(mode,name="",label="",shortcut=false){
    if(busy||!el("doc-company").value||folderDialog.open)return;
    const rename=mode==="rename-file"||mode==="rename-folder",copy=mode==="copy-file"||mode==="copy-folder";
    folderMode=mode;moveDocument=mode==="create"?null:{name,label,source:currentFolder,shortcut};
    el("doc-folder-title").textContent=copy?(mode==="copy-folder"?"Copy folder":"Copy file"):rename?(mode==="rename-file"?"Rename file":"Rename folder"):mode==="move"?"Move file":"New folder";
    el("doc-folder-context").textContent=copy?"Create linked copies of "+label+". No duplicate accounting drafts will be created.":rename?"Change the library name only. Original evidence is retained.":mode==="move"?label:"Create in "+folderLabel(currentFolder);
    el("doc-folder-create-fields").hidden=mode==="move"||mode==="copy-file";el("doc-folder-move-fields").hidden=mode!=="move"&&!copy;
    el("doc-folder-name").labels[0].textContent=mode==="rename-file"?"File name":"Folder name";
    el("doc-folder-name").maxLength=mode==="rename-file"?140:80;
    el("doc-folder-name").value=rename?label:mode==="copy-folder"?label.slice(0,73)+" - Copy":"";el("doc-folder-status").textContent="";
    el("doc-folder-target").replaceChildren(new Option("Files (root)",""),...folders.map(f=>new Option(folderLabel(f.name),f.name)));
    el("doc-folder-target").value=currentFolder;
    el("doc-folder-submit").textContent=copy?"Copy":rename?"Rename":mode==="move"?"Move file":"Create folder";
    controls();folderDialog.showModal();(mode==="move"||mode==="copy-file"?el("doc-folder-target"):el("doc-folder-name")).focus();
  }
  el("doc-new-folder").addEventListener("click",()=>openFolderDialog("create"));
  el("doc-saved").connectMove=(name,label)=>openFolderDialog("move",name,label);
  el("doc-saved").connectCopy=(name,label,isFolder,shortcut)=>openFolderDialog(isFolder?"copy-folder":"copy-file",name,label,shortcut);
  el("doc-saved").connectRename=(name,label,isFolder)=>openFolderDialog(isFolder?"rename-folder":"rename-file",name,label);
  for(const id of ["doc-folder-cancel","doc-folder-dismiss"])el(id).addEventListener("click",()=>{if(!busy)folderDialog.close();});
  folderDialog.addEventListener("cancel",event=>{if(busy)event.preventDefault();});
  el("doc-folder-name").addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();el("doc-folder-submit").click();}});
  el("doc-folder-submit").addEventListener("click",()=>perform(async()=>{
    if(!folderDialog.open)return;
    const configuration=el("doc-company").value;
    if(folderMode==="create"){
      const name=el("doc-folder-name").value.trim();
      if(!name)throw Error("Enter a folder name.");
      await rpc("create",{configuration,folder_name:name,parent:currentFolder},true,folderBase);
    }else if(folderMode==="copy-file"||folderMode==="copy-folder"){
      if(!moveDocument)return;
      const target=el("doc-folder-target").value;
      if(folderMode==="copy-folder")await rpc("copy_folder",{configuration,name:moveDocument.name,target,expected_parent:moveDocument.source,new_name:el("doc-folder-name").value.trim()},true,copyBase);
      else{const result=await rpc("copy_file",{configuration,name:moveDocument.name,target,expected_folder:moveDocument.source,shortcut:moveDocument.shortcut},true,copyBase);if(!result.created)throw Error("A linked copy already exists in the destination.");}
    }else if(folderMode==="rename-file"||folderMode==="rename-folder"){
      if(!moveDocument)return;
      const new_name=el("doc-folder-name").value.trim();if(!new_name)throw Error("Enter a name.");
      const args={configuration,name:moveDocument.name,new_name,expected_name:moveDocument.label};
      if(folderMode==="rename-folder")await rpc("rename_folder",{...args,expected_parent:moveDocument.source},true,folderBase);
      else await rpc("rename_file",{...args,expected_folder:moveDocument.source},true,folderBase);
    }else{
      if(!moveDocument)return;
      const target=el("doc-folder-target").value;
      if(target===moveDocument.source)throw Error("Choose a different destination.");
      await rpc("move",{configuration,name:moveDocument.name,target,expected_folder:moveDocument.source},true,folderBase);
    }
    folderDialog.close();await refresh();
    window.ConnectUI.notify(folderMode.startsWith("copy-")?"Linked copy created.":folderMode==="create"?"Folder created.":folderMode==="move"?"File moved.":"Name updated.","success");
  }));
  el("doc-saved").connectBeforeChoose = discard;
  el("doc-saved").addEventListener("change", async () => {
    if (!el("doc-saved").connectSelectionApproved && !(await discard())) { el("doc-saved").value = active ? active.name : ""; return; }
    perform(async () => { const name = el("doc-saved").value; if(name.startsWith("folder:")){el("doc-saved").value="";return;} if (name) await show(await rpc("open_document", {name})); else reset(); });
  });
  const uploadDialog=el("doc-upload-panel");
  function uploadDestination(){el("doc-upload-destination").textContent="Upload to: "+(el("doc-upload-company").value===el("doc-company").value?folderLabel(currentFolder):"Files (root)");}
  el("doc-upload-company").addEventListener("change",uploadDestination);
  el("doc-saved").connectOpenCreate=()=>{
    if(busy||uploadDialog.open)return;
    const company=el("doc-company"), choice=el("doc-upload-company");
    choice.replaceChildren(...Array.from(company.options,o=>new Option(o.textContent,o.value)));
    choice.value=company.value;
    if(!choice.value&&choice.options.length===2)choice.selectedIndex=1;
    batchFinished=false;el("doc-upload-queue").replaceChildren();el("doc-upload-progress").hidden=true;
    el("doc-upload-cancel").textContent="Cancel";
    el("doc-upload-status").textContent="";
    uploadDestination();controls();
    uploadDialog.showModal();
    (choice.value?el("doc-file"):choice).focus();
  };
  for(const id of ["doc-upload-dismiss","doc-upload-cancel"])el(id).addEventListener("click",()=>{if(!busy)uploadDialog.close();});
  uploadDialog.addEventListener("cancel",event=>{if(busy)event.preventDefault();});
  uploadDialog.addEventListener("close",()=>{
    el("doc-file").value="";el("doc-consent").checked=false;el("doc-upload-status").textContent="";
    batchFinished=false;el("doc-upload-queue").replaceChildren();el("doc-upload-progress").hidden=true;
    controls();
  });
  const dropZone=el("doc-drop-zone");
  for(const type of ["dragenter","dragover"])dropZone.addEventListener(type,event=>{
    event.preventDefault();if(!busy){event.dataTransfer.dropEffect="copy";dropZone.classList.add("is-dragging");}
  });
  dropZone.addEventListener("dragleave",event=>{if(!dropZone.contains(event.relatedTarget))dropZone.classList.remove("is-dragging");});
  dropZone.addEventListener("drop",event=>{
    event.preventDefault();dropZone.classList.remove("is-dragging");
    if(busy)return;
    const files=event.dataTransfer.files;
    if(!files.length||files.length>10){el("doc-upload-status").textContent="Choose up to 10 documents.";return;}
    try{el("doc-file").files=files;prepareUploadQueue();}
    catch(error){el("doc-upload-status").textContent="Use Choose File in this browser.";}
  });
  function validUploadFile(file){return /\.(pdf|png|jpe?g|xlsx|xls|csv)$/i.test(file.name)&&file.size>0&&file.size<=5*1024*1024;}
  function prepareUploadQueue(){
    batchFinished=false;el("doc-upload-cancel").textContent="Cancel";el("doc-upload-progress").hidden=true;
    const queue=el("doc-upload-queue");queue.replaceChildren();
    for(const file of Array.from(el("doc-file").files).slice(0,10)){
      const row=document.createElement("div"),label=document.createElement("span"),state=document.createElement("span");
      row.className="review-upload-queue-row";label.textContent=file.name;state.textContent=validUploadFile(file)?"Ready":"Invalid type or size";
      state.dataset.state=validUploadFile(file)?"waiting":"error";row.append(label,state);queue.append(row);
    }
    el("doc-upload-status").textContent=el("doc-file").files.length>10?"Choose up to 10 files.":"";
    controls();
  }
  el("doc-file").addEventListener("change",prepareUploadQueue);
  for (const id of ["doc-consent","doc-upload-company"]) el(id).addEventListener("change", controls);
  el("doc-refresh").addEventListener("click", () => perform(() => refresh(active ? active.name : "")));
  el("doc-upload").addEventListener("click", () => perform(async () => {
    if(!uploadDialog.open||batchFinished)return;
    if (!(await discard())) return;
    const files=Array.from(el("doc-file").files),configuration=el("doc-upload-company").value;
    if(!configuration)throw Error("Select a QuickBooks configuration.");
    if(!files.length||files.length>10||!el("doc-consent").checked)throw Error("Select up to 10 authorized files.");
    const folder=configuration===el("doc-company").value?currentFolder:"";
    const progress=el("doc-upload-progress"),states=Array.from(el("doc-upload-queue").children);
    const mark=(index,message,state)=>{const node=states[index]?.lastElementChild;if(node){node.textContent=message;node.dataset.state=state;}};
    const fresh=[];let uploaded=0,existing=0,failed=0,ocrReady=0,ocrPending=0,ocrOther=0;
    progress.max=files.length;progress.value=0;progress.hidden=false;
    for(const [index,file] of files.entries()){
      el("doc-upload-status").textContent="Uploading "+(index+1)+" of "+files.length+"…";
      if(!validUploadFile(file)){failed++;mark(index,"Invalid type or size","error");progress.value=index+1;continue;}
      mark(index,"Uploading…","running");
      try{
        const doc=await rpc("upload",{configuration,folder,filename:file.name,content_base64:await encoded(file),confirmation:"AUTHORIZED_TEST_DOCUMENT"},true);
        if(doc.created===true){uploaded++;fresh.push({index,doc});mark(index,"Uploaded","success");}
        else{existing++;mark(index,doc.library_folder===folder?"Already exists":"Already exists in another folder","waiting");}
      }catch(error){failed++;mark(index,"Upload failed: "+error.message,"error");}
      progress.value=index+1;
    }
    batchFinished=true;el("doc-upload-cancel").textContent="Close";
    reset();el("doc-company").value=configuration;currentFolder=folder;
    // Refresh once after all uploads, even when one fails.
    try{await refresh();}catch(error){el("doc-status").textContent="Files may be saved; refresh the list to confirm.";}
    if(fresh.length){
      for(const {index,doc} of fresh){
        let status=doc.ocr_status||"Not run";
        try{status=(await rpc("status",{name:doc.name},false,ocrBase)).status;}catch(error){}
        if(status==="Suggestions ready"){ocrReady++;mark(index,"OCR suggestions ready","success");}
        else if(["Waiting for OCR","Queued","Processing"].includes(status)){ocrPending++;mark(index,"Saved · OCR "+status,"waiting");}
        else{ocrOther++;mark(index,"Saved · OCR "+status,"waiting");}
      }
      try{await refresh();}catch(error){el("doc-status").textContent="Refresh files to see current OCR status.";}
    }
    const message=uploaded+" uploaded · "+existing+" already existed · "+failed+" failed · "+ocrReady+" OCR ready · "+ocrPending+" queued for automatic OCR · "+ocrOther+" need attention";
    el("doc-upload-status").textContent=message;el("doc-status").textContent=message;
    controls();
  }));
  function downloadBlob(blob,filename){
    const url=URL.createObjectURL(blob),link=document.createElement("a");
    link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  el("doc-download").addEventListener("click", () => {
    if (!active || !originalBlob) return;
    downloadBlob(originalBlob,active.library_name||active.original_name);
  });
  for(const [id,kind] of [["review-choose-sale","Sales Invoice"],["review-choose-bill","Vendor Bill"]])el(id).addEventListener("click",()=>{
    const select=el("accounting-type");select.value=kind;select.dispatchEvent(new Event("change"));
  });
  el("accounting-type").addEventListener("change", async () => {
    const next=el("accounting-type").value,previous=el("accounting-type").dataset.current;
    const oldSchema=active.catalog[previous],newSchema=active.catalog[next];
    const sameInvoice=oldSchema.columns.includes("QuickBooks Item/Account")&&newSchema.columns.includes("QuickBooks Item/Account");
    el("accounting-type").value=previous;
    if (!await window.ConnectUI.confirm(sameInvoice?"Change invoice direction? Keep extracted amounts and rows; reselect the party.":"Changing document type clears editable fields and rows. Continue?"))return;
    const old=payload();
    const fromOCR=appliedSnapshot!==null&&JSON.stringify(old)===appliedSnapshot;
    if(sameInvoice){old.values.Party="";render(next,old.values,old.rows);}else render(next);
    if(fromOCR&&sameInvoice)appliedSnapshot=JSON.stringify(payload());
    dirty=true;controls();
    if(el("master-snapshot").value)perform(populateMasterOptions);
  });
  el("accounting-add-row").addEventListener("click", () => {
    if (!active) return;
    appendRow(active.catalog[el("accounting-type").value]); dirty=true;updateLineView();controls();
    if(el("master-snapshot").value)perform(populateMasterOptions);
  });
  el("accounting-review").addEventListener("input", event => { if (event.target.type==="search"&&event.target.closest("[data-master-picker]"))return;if (event.target.closest("#accounting-fields, #accounting-rows")) {dirty=true;updateLineView();controls();} });
  el("review-submit").addEventListener("click", () => perform(async () => {
    if (!active) return;
    if (!el("review-text").value.trim()) {
      if(!ocrResult){await refreshOCR();}
      if(ocrResult){if(await window.ConnectUI.confirm("Use available OCR suggestions? Current editable fields will be replaced."))applyOCR();return;}
      throw Error("No OCR suggestions yet. Run OCR, or enter optional manual text.");
    }
    if (!await window.ConnectUI.confirm("Replace current editable fields with OCR text suggestions?")) return;
    const result=await rpc("suggest",{name:active.name,text:el("review-text").value,selected_kind:el("review-use-type").checked?el("accounting-type").value:""},true);
    render(result.suggested_type,result.field_candidates,result.row_candidates?.rows || []);
    el("review-classification").textContent=result.classification.category+" · "+result.classification.reason;
    el("review-notice").textContent="Suggestions ready. " + (result.row_candidates?.rows.length || 0) + " candidate rows; " + (result.row_candidates?.skipped || 0) + " skipped. Confirm against original.";
    dirty=true;
  }));
  function payload() {
    const kind=el("accounting-type").value, schema=active.catalog[kind];
    const values=Object.fromEntries(schema.fields.map((field,i)=>[field,el("accounting-field-"+i).value]));
    const rows=Array.from(el("accounting-rows").children,row=>Object.fromEntries(schema.columns.map(column=>[column,rowValue(row,column)])));
    return {kind,values,rows};
  }
  function invoiceIssues(draft){
    if(!["Sales Invoice","Vendor Bill","Invoice (direction unverified)"].includes(draft.kind))return [];
    const issues=[];
    if(draft.kind==="Invoice (direction unverified)")issues.push("Confirm Sales Invoice or Vendor Bill");
    for(const field of ["Party","Reference","Date","Currency","Tax","Total"])if(!draft.values[field]?.trim())issues.push("Confirm "+field);
    if(!draft.rows.some(row=>Object.values(row).some(value=>value.trim())))issues.push("Enter invoice lines");
    return issues;
  }
  function duplicateMessage(result){
    const parts=[];
    if(result.checked)parts.push(result.count?result.count+" possible same-party duplicate(s): "+result.matches.map(r=>r.filename+" ("+r.status+")").join(", "):"No matching local same-party draft found.");
    else parts.push("Exact duplicate check needs confirmed direction, party and invoice number.");
    if(result.reference_checked)parts.push(result.reference_count?result.reference_count+" reference-only candidate(s): "+result.reference_matches.map(r=>r.filename+" ("+r.status+")").join(", ")+". Verify party and direction.":"No other matching reference found in scanned drafts.");
    if(result.more)parts.push("Checked latest 200 invoice drafts only.");
    parts.push("Live QuickBooks transactions not checked.");
    return parts.join(" ");
  }
  async function refreshInvoiceDuplicates(){
    if(!active)return;
    const draft=payload(),name=active.name,before=JSON.stringify(draft);
    if(!["Sales Invoice","Vendor Bill","Invoice (direction unverified)"].includes(draft.kind)||!draft.values.Reference.trim())return;
    const result=await rpc("check_duplicates",{name,kind:draft.kind,values:draft.values},true,approvalBase);
    if(active?.name===name&&JSON.stringify(payload())===before)el("approval-status").textContent=duplicateMessage(result);
  }
  async function save(ready) {
    if (!active) return;
    if(["Waiting","Waiting for OCR","Queued","Processing"].includes(ocrState))throw Error("Wait for automatic OCR to finish before saving or submitting.");
    if(ready&&ocrState==="Screening rejected")throw Error("Screening rejected this original. It cannot be submitted for approval.");
    const draft=payload();
    if(ready&&invoiceIssues(draft).length)throw Error("Invoice needs review: "+invoiceIssues(draft).join("; ")+".");
    if(ready&&["Sales Invoice","Vendor Bill"].includes(draft.kind)){
      const result=await rpc("check_duplicates",{name:active.name,kind:draft.kind,values:draft.values},true,approvalBase);
      el("approval-status").textContent=duplicateMessage(result);
      if((result.count||result.reference_count)&&!await window.ConnectUI.confirm(duplicateMessage(result)+" Continue marking ready?"))return;
    }
    const doc=await rpc("save",{name:active.name,expected_revision:active.revision,...draft,ready},true);
    active=doc; dirty=false; ocrResult=null; initialOCRSaved=false; appliedSnapshot=null; appliedResult=null; el("review-state").textContent=doc.status;
    await refreshOCR();
    el("doc-save-status").textContent="Saved revision "+doc.revision+". No transaction posted.";
    await refresh(doc.name);
  }
  el("doc-save").addEventListener("click",()=>perform(()=>save(false)));
  el("doc-ready").addEventListener("click",()=>perform(()=>save(true)));
  el("doc-remove").addEventListener("click",()=>perform(async()=>{
    if(!active||!await discard()||!await window.ConnectUI.confirm("Move this draft to Recycle Bin?"))return;
    await recycleFile(active.name,active.revision);
    reset();await refresh();el("doc-status").textContent="Moved to Recycle Bin.";window.ConnectUI.notify("Moved to Recycle Bin.","success");
  }));
  function applyOCR() {
    if(!active||!ocrResult||["Pending Approval","Approved for review"].includes(active.status))return;
    render(ocrResult.suggested_type,ocrResult.field_candidates,ocrResult.row_candidates?.rows || []);
    el("review-classification").textContent=ocrResult.classification.category+" · "+ocrResult.classification.reason;
    const hints=Object.entries(ocrResult.field_review_notes||{}).map(([field,values])=>field+": "+values.join(" / "));
    const fields=Object.values(ocrResult.field_candidates||{}).filter(Boolean).length;
    const rows=ocrResult.row_candidates?.rows?.length||0;
    el("review-notice").textContent=(fields||rows ? fields+" fields and "+rows+" rows suggested. Verify against the original and save manually." : "Document classified, but no reliable field values were extracted. Review the original or rerun OCR.")+(hints.length?" Confirm printed values: "+hints.join(" · "):"");
    if(!rows&&fields)el("review-notice").textContent+=" No reliable item rows found; check the printed table. Missing values were not guessed.";
    appliedResult=ocrResult;appliedSnapshot=JSON.stringify(payload());dirty=true;renderPrintedFields();controls();
  }
  async function refreshOCR(autoStart=false) {
    clearTimeout(ocrTimer);
    if (!active) return;
    const name=active.name;
    const data = await rpc("status",{name},false,ocrBase);
    if(active?.name!==name)return;
    workerEnabled=data.worker_enabled===true&&data.full_enabled===true;
    ocrState=data.status;
    el("doc-source-status").textContent="OCR: "+data.status;
    ocrResult=data.result?.review || null;
    sheetReviews=Array.isArray(data.result?.sheet_reviews)?data.result.sheet_reviews:[];
    const multi=sheetReviews.length>1;
    const sheetSelect=el("worksheet-select"),chosen=sheetSelect.value;
    el("worksheet-review").hidden=!multi;
    if(multi){
      sheetSelect.replaceChildren(new Option("Select worksheet",""),...sheetReviews.map((s,i)=>new Option(s.sheet,String(i))));
      if(sheetReviews[Number(chosen)]&&chosen!=="")sheetSelect.value=chosen;
      ocrResult=null; // No combined worksheet suggestion.
      el("review-notice").textContent="Multiple worksheets read separately. Select a worksheet to load its suggestions. For multiple accounting documents, upload each sheet separately.";
    }
    const autoRevision=data.result?.auto_saved_revision;
    initialOCRSaved=autoRevision===1&&data.result?.revision===1;
    // A background save advances the revision. Reload only an untouched
    // browser draft; retain local operator edits and let the revision fence
    // prevent a stale save.
    if(initialOCRSaved&&active.revision===0&&active.status==="Draft"){
      if(dirty&&!(appliedSnapshot!==null&&JSON.stringify(payload())===appliedSnapshot)){
        el("review-notice").textContent="OCR saved a newer draft. Your local edits are unchanged; reopen before saving.";
      }else{
        const latest=await rpc("open_document",{name});
        if(active?.name!==name)return;
        if(latest.revision===autoRevision&&latest.status==="Draft"){
          active=latest;dirty=false;appliedResult=null;appliedSnapshot=null;
          render(latest.review.kind,latest.review.fields,latest.review.rows);
          el("review-state").textContent=latest.status;
        }
      }
    }
    const counts=ocrResult?.row_candidates;
    const extractedCount=Object.values(ocrResult?.field_candidates||{}).filter(Boolean).length;
    el("ocr-status").textContent=(data.status==="Suggestions ready"&&ocrResult?"Suggestions ready · "+extractedCount+" fields":data.status)+(data.result?.preview_only===false ? " · "+data.result.processed_pages+"/"+data.result.page_count+(spreadsheetDocument()?" worksheets processed · ":" pages processed · ")+(data.result.all_pages_readable?"All content readable":"Manual review required")+" · "+data.result.screening : "")+(counts ? " · "+counts.rows.length+" candidate rows · "+counts.skipped+" skipped" : "")+(workerEnabled ? "" : " · Verified OCR worker disabled");
    if(data.status==="Failed")el("ocr-status").textContent+=spreadsheetDocument()?" · Check Excel/CSV format, encryption, workbook limits and installed spreadsheet readers.":" · Check file readability, encryption, size/page limits and OCR worker dependencies.";
    // Auto-load only a new empty, editable draft, never overwrite saved or dirty data.
    const pristine=active.revision===0&&active.status==="Draft"&&!dirty&&!appliedResult
      &&!Object.values(active.review.fields||{}).some(Boolean)&&!(active.review.rows||[]).length;
    if(autoStart&&pristine&&workerEnabled&&ocrState==="Not run"){
      try{
        await rpc("start",{name,expected_revision:active.revision,language:"eng",mode:"full",confirmation:"TRUSTED_LOCAL_OCR_TEST"},true,ocrBase);
        return refreshOCR();
      }catch(error){
        if(error.message==="Another OCR test is active."&&autoOCRRetries++<60){
          el("ocr-status").textContent="Waiting for the current OCR job to finish…";
          ocrState="Waiting";
          const retry=()=>{if(active?.name!==name)return;if(busy){ocrTimer=setTimeout(retry,1500);return;}perform(()=>refreshOCR(true));};
          ocrTimer=setTimeout(retry,5000);
        }else el("ocr-status").textContent="Automatic OCR not started · "+error.message;
        controls();return;
      }
    }
    const unchangedSuggestion=active.revision===0&&active.status==="Draft"&&appliedSnapshot!==null&&JSON.stringify(payload())===appliedSnapshot&&JSON.stringify(ocrResult)!==JSON.stringify(appliedResult);
    if(initialOCRSaved&&active.revision===1&&active.status==="Draft"&&!dirty&&!appliedResult&&ocrResult){
      appliedResult=ocrResult;appliedSnapshot=JSON.stringify(payload());
      el("review-classification").textContent=ocrResult.classification.category+" · "+ocrResult.classification.reason;
      const hints=Object.entries(ocrResult.field_review_notes||{}).map(([field,values])=>field+": "+values.join(" / "));
      el("review-notice").textContent="OCR suggestions saved automatically as a draft. Verify all values and "+(counts?.skipped||0)+" skipped rows before approval."+(hints.length?" Confirm printed values: "+hints.join(" · "):"");
      el("doc-save-status").textContent="OCR draft saved · Revision "+active.revision+". No transaction posted.";
      if(el("master-snapshot").value)await populateMasterOptions();
      try{await refreshInvoiceDuplicates();}catch(error){el("approval-status").textContent="Local duplicate check unavailable.";}
    }else if(ocrResult&&(pristine||unchangedSuggestion)){
      applyOCR();
      if(el("master-snapshot").value)await populateMasterOptions();
    }
    if(data.result?.screening==="No threat reported by local scanner"&&active.media_type==="application/pdf"&&!pageUrl&&!previewPending)requestPage(pageNumber);
    if(["Waiting for OCR","Queued","Processing"].includes(ocrState)){
      const poll=()=>{if(active?.name!==name)return;if(busy){ocrTimer=setTimeout(poll,1500);return;}perform(refreshOCR);};
      ocrTimer=setTimeout(poll,3000);
    }
    renderPrintedFields();
    controls();
  }
  el("worksheet-load").addEventListener("click",()=>perform(async()=>{
    if(!active||["Pending Approval","Approved for review"].includes(active.status))return;
    const value=el("worksheet-select").value;
    if(value===""||!sheetReviews[Number(value)])return;
    if(!await window.ConnectUI.confirm("Load this worksheet as editable suggestions? This replaces current form fields, not the original workbook."))return;
    ocrResult=sheetReviews[Number(value)].review;
    applyOCR();
    if(el("master-snapshot").value)await populateMasterOptions();
  }));
  el("ocr-run").addEventListener("click",()=>perform(async()=>{
    if (!active || !workerEnabled) return;
    if (!await window.ConnectUI.confirm("Run screened OCR on this trusted test document?")) return;
    try { await rpc("start",{name:active.name,expected_revision:active.revision,language:el("ocr-language").value,mode:spreadsheetDocument()?"full":el("ocr-mode").value,confirmation:"TRUSTED_LOCAL_OCR_TEST"},true,ocrBase); }
    catch(error) { await refreshOCR(); if(!["Queued","Processing","Suggestions ready"].includes(ocrState))throw error; return; }
    await refreshOCR();
  }));
  el("ocr-check").addEventListener("click",()=>perform(refreshOCR));
  el("ocr-apply").addEventListener("click",()=>perform(async()=>{
    if(!active||!ocrResult)return;
    if(!await window.ConnectUI.confirm("Replace current editable fields and rows with OCR suggestions? Review them before saving."))return;
    applyOCR();
    if(el("master-snapshot").value)await populateMasterOptions();
  }));
  async function refreshMasters() {
    if (!active) return;
    const rows=await rpc("list_available",{name:active.name},false,masterBase);
    const previous=el("master-snapshot").value;
    el("master-snapshot").replaceChildren(new Option("Select snapshot",""),...rows.map(r=>new Option(String(r.captured_at).slice(0,16)+" · "+r.row_count+" masters",r.name)));
    if(rows.some(r=>r.name===previous))el("master-snapshot").value=previous;
    else if(rows.length)el("master-snapshot").value=rows[0].name;
    controls();
    if(el("master-snapshot").value)await populateMasterOptions();
  }
  function normalizedPartyName(value){return String(value||"").normalize("NFC").replace(/[\u2018\u2019\u0092]/g,"\x27").trim().toLowerCase().replace(/\s+/g," ");}
  async function autoResolveInvoiceDirection(){
    if(!initialMappingDraft()||el("accounting-type").value!=="Invoice (direction unverified)"||appliedSnapshot===null||JSON.stringify(payload())!==appliedSnapshot)return;
    const customer=partySearchName("Customer",true),vendor=partySearchName("Vendor",true);
    if(customer.length<2||vendor.length<2)return;
    const own=new Set((companyNames.get(active.configuration)||[]).map(normalizedPartyName).filter(Boolean));
    const customerIsOwn=own.has(normalizedPartyName(customer)),vendorIsOwn=own.has(normalizedPartyName(vendor));
    if(customerIsOwn===vendorIsOwn)return; // No direction guess from a master name alone.
    const kind=customerIsOwn?"Vendor":"Customer",printed=customerIsOwn?vendor:customer;
    const name=active.name,snapshot=el("master-snapshot").value,before=JSON.stringify(payload());
    const result=await rpc("search",{name,snapshot,kind,query:printed},false,masterBase);
    if(active?.name!==name||el("master-snapshot").value!==snapshot||JSON.stringify(payload())!==before)return;
    const exact=result.matches.filter(r=>r.exact);
    if(exact.length!==1||result.more)return;
    const old=payload(),next=customerIsOwn?"Vendor Bill":"Sales Invoice";
    old.values.Party=exact[0].list_id;
    render(next,old.values,old.rows);
    const select=el("accounting-fields").querySelector("[data-party-picker] select");
    select.replaceChildren(new Option("Select "+kind.toLowerCase(),""),new Option(exact[0].name,exact[0].list_id));select.value=exact[0].list_id;
    appliedSnapshot=JSON.stringify(payload());dirty=true;
    el("review-notice").textContent+=" · "+kind+" matched automatically: "+exact[0].name+". Verify company direction and party before saving.";
  }
  async function populateMasterOptions(){
    if(!active||!el("master-snapshot").value)return;
    const snapshot=el("master-snapshot").value,name=active.name;
    await autoResolveInvoiceDirection();
    if(active?.name!==name||el("master-snapshot").value!==snapshot)return;
    const groups=new Map();
    for(const picker of el("accounting-review").querySelectorAll("[data-master-picker]")){
      const kind=picker.dataset.masterPicker;if(!kind)continue;
      if(!groups.has(kind))groups.set(kind,[]);groups.get(kind).push(picker);
    }
    for(const [kind,pickers] of groups){
      const data=await rpc("search",{name,snapshot,kind,query:""},false,masterBase);
      if(active?.name!==name||el("master-snapshot").value!==snapshot)return;
      for(const picker of pickers){
        if(!picker.isConnected)continue;
        const select=picker.querySelector("select"),value=select.value;
        select.replaceChildren(new Option("Select "+kind.toLowerCase(),""),...data.matches.map(r=>new Option(r.name+(r.subtype?" · "+r.subtype:""),r.list_id)));
        if(value&&!Array.from(select.options).some(o=>o.value===value)){
          let label="Previously selected ID: "+value;
          if(["Customer","Vendor","Account","Item"].includes(kind)){
            try{
              const resolved=await rpc("search",{name,snapshot,kind,query:"",exact_id:value},false,masterBase);
              if(active?.name!==name||el("master-snapshot").value!==snapshot||!picker.isConnected)return;
              const exact=resolved.matches.filter(r=>r.exact&&r.list_id===value);
              if(exact.length===1&&!resolved.more)label=exact[0].name;
            }catch(error){console.warn("Saved master name could not be resolved.");}
          }
          select.append(new Option(label,value));
        }
        select.value=value;
        const hint=picker.querySelector(".connect-review-picker-hint");
        hint.textContent=picker.dataset.partyPicker&&printedParty()?"Printed party: "+printedParty():"";
        picker.syncMaster?.();
      }
    }
    await suggestPartyOptions();
    await suggestExactItems();
    await suggestStatementAccounts();
    await loadStatementAccounts();
  }
  async function loadStatementAccounts(){
    const select=el("statement-account"),previous=select.value;
    select.replaceChildren(new Option("Select account",""));
    el("statement-account-status").textContent="";
    if(!active||!["Bank Statement","Credit Card Statement"].includes(el("accounting-type").value)||!el("master-snapshot").value)return;
    const name=active.name,snapshot=el("master-snapshot").value,kind=el("accounting-type").value;
    const data=await rpc("accounts",{name,snapshot,kind},false,statementBase);
    if(active?.name!==name||el("master-snapshot").value!==snapshot||el("accounting-type").value!==kind)return;
    for(const account of data.accounts)select.append(new Option(account.name,account.id));
    if(data.accounts.some(account=>account.id===previous))select.value=previous;
    el("statement-account-status").textContent=data.accounts.length?data.accounts.length+" active "+data.provider+" account"+(data.accounts.length===1?"":"s")+" available.":"No matching active accounts in this snapshot.";
    controls();
  }
  async function suggestStatementAccounts(){
    if(!active||!["Bank Statement","Credit Card Statement"].includes(el("accounting-type").value))return;
    const before=JSON.stringify(payload()),name=active.name,snapshot=el("master-snapshot").value;
    if(!snapshot)return;
    const allowAutomatic=initialMappingDraft()&&appliedSnapshot!==null&&before===appliedSnapshot;
    const result=await rpc("statement_accounts",{name,snapshot,...payload()},true,masterBase);
    if(active?.name!==name||el("master-snapshot").value!==snapshot||JSON.stringify(payload())!==before)return;
    for(const candidate of result.transaction_candidates||[]){
      const row=el("accounting-rows").rows[candidate.row],cell=row?.querySelector('td[data-column="Description"]');
      if(!cell)continue;
      cell.querySelector(".review-transaction-candidate")?.remove();
      const label=document.createElement("small");label.className="review-transaction-candidate";
      const party=candidate.party_count===1?candidate.party_candidates[0].kind+": "+candidate.party_candidates[0].name:candidate.party_count>1?"Multiple party candidates":"";
      label.textContent=candidate.transaction_type+(party?" · "+party:"");label.title="Review suggestion only; does not assign an account or confirm a QuickBooks transaction.";cell.append(label);
    }
    if(!allowAutomatic)return;
    let count=0;
    for(const match of result.matches){
      const row=el("accounting-rows").rows[match.row];
      const select=row?.querySelector('td[data-column="QuickBooks Account"] select');
      if(!select||select.value)continue;
      if(!Array.from(select.options).some(o=>o.value===match.list_id))select.append(new Option(match.name,match.list_id));
      select.value=match.list_id;count++;
    }
    if(count){dirty=true;appliedSnapshot=JSON.stringify(payload());el("review-notice").textContent+=" · "+count+" account suggestions from approved history or exact bank-fee evidence. Verify before saving.";controls();}
  }
  async function suggestExactItems(){
    if(!initialMappingDraft()||!el("master-snapshot").value||!["Sales Invoice","Vendor Bill"].includes(el("accounting-type").value))return;
    const snapshot=el("master-snapshot").value,name=active.name,kind=el("accounting-type").value;
    const pending=Array.from(el("accounting-rows").rows).map(row=>({row,description:rowValue(row,"Description").trim(),select:row.querySelector('td[data-column="QuickBooks Item/Account"] select')})).filter(r=>r.description.length>0&&r.description.length<=140&&r.select&&!r.select.value&&!rowValue(r.row,"QuickBooks Account"));
    if(!pending.length)return;
    const before=JSON.stringify(payload()),automatic=appliedSnapshot!==null&&before===appliedSnapshot;
    if(!automatic)return; // Never modify operator-edited or previously saved rows.
    const result=await rpc("exact_items",{name,snapshot,descriptions:[...new Set(pending.map(r=>r.description))]},true,masterBase);
    if(active?.name!==name||el("master-snapshot").value!==snapshot||el("accounting-type").value!==kind||JSON.stringify(payload())!==before)return;
    const matches=new Map(result.matches.map(r=>[r.description,r]));
    let count=0;
    for(const p of pending){
      const match=matches.get(p.description);
      if(!match||!p.select.isConnected||p.select.value)continue;
      if(!Array.from(p.select.options).some(o=>o.value===match.list_id))p.select.append(new Option(match.name,match.list_id));
      p.select.value=match.list_id;count++;
    }
    if(count){dirty=true;appliedSnapshot=JSON.stringify(payload());el("review-notice").textContent+=" · "+count+" exact service-item matches from the saved company snapshot; confirm before saving.";updateLineView();controls();}
  }
  el("review-new-party-kind").addEventListener("change",()=>{
    const kind=el("review-new-party-kind").value;
    el("review-new-party-name").value=partySearchName(kind);
    el("review-new-party-title").textContent="New "+kind.toLowerCase();
  });
  for(const id of ["review-new-party-close","review-new-party-dismiss"])el(id).addEventListener("click",()=>el("review-new-party").close());
  el("review-new-party").addEventListener("cancel",event=>{if(busy)event.preventDefault();});
  el("review-new-party-submit").addEventListener("click",()=>perform(async()=>{
    if(!active||["Pending Approval","Approved for review"].includes(active.status))return;
    const kind=el("review-new-party-kind").value,name=el("review-new-party-name").value.trim();
    if(!["Customer","Vendor"].includes(kind)||!name)throw Error("Enter a confirmed customer or vendor name.");
    if(!el("master-snapshot").value)throw Error("Select a current master snapshot first.");
    if(!await window.ConnectUI.confirm("Submit new "+kind+" '"+name+"' for independent approval? No QuickBooks write."))return;
    const result=await rpc("submit",{configuration:active.configuration,snapshot:el("master-snapshot").value,kind,operation:"Add",name,email:el("review-new-party-email").value.trim(),phone:el("review-new-party-phone").value.trim()},true,"/api/method/abenext_connect.finance.master_request_api.");
    el("review-new-party-status").textContent=result.status+" · "+name+". Open Master Data to review the proposal. Refresh masters after creation in QuickBooks.";
    el("review-new-party-status").dataset.success="1";
  }));
  el("review-refresh-masters").addEventListener("click",()=>perform(refreshMasters));
  el("master-snapshot").addEventListener("change",()=>{
    el("statement-account").replaceChildren(new Option("Select account",""));el("statement-account-status").textContent="";
    for(const select of el("accounting-review").querySelectorAll("[data-master-picker] select")){
      const value=select.value;const label=select.selectedOptions[0]?.textContent||"";
      select.replaceChildren(new Option("Select master",""));if(value)select.append(new Option("Verify previous selection: "+label,value));select.value=value;
    }
    el("mapping-results").replaceChildren();el("mapping-status").textContent="";controls();
    if(el("master-snapshot").value)perform(populateMasterOptions);
  });
  el("mapping-suggest").addEventListener("click",()=>perform(async()=>{
    if(!active||dirty||!el("master-snapshot").value)throw Error("Save review and select snapshot first.");
    const data=await rpc("suggest_mapping",{name:active.name,snapshot:el("master-snapshot").value},false,assistBase);
    if(data.revision!==active.revision||data.source_digest!==active.digest)throw Error("Review changed. Reload.");
    const box=el("mapping-results");box.replaceChildren();
    for(const row of data.suggestions){
      const line=document.createElement("p");
      line.textContent=row.location+" · "+row.master_kind+" · "+row.status+(row.matches.length?" · "+row.matches.map(x=>x.name+" ["+x.id+"]").join("; "):"");
      box.append(line);
    }
    el("mapping-status").textContent=data.suggestions.length+" mapping checks · "+data.provider+" · Local only; select IDs manually.";
  }));
  el("ai-readiness").addEventListener("click",()=>perform(async()=>{
    const data=await rpc("readiness",{configuration:active.configuration},false,assistBase);
    el("mapping-status").textContent=data.provider_mode+" · External AI not active. "+data.blockers.join(" ");
  }));
  el("master-search").addEventListener("click",()=>perform(async()=>{
    if (!active || !el("master-snapshot").value) return;
    const data=await rpc("search",{name:active.name,snapshot:el("master-snapshot").value,kind:el("master-kind").value,query:el("master-query").value},false,masterBase);
    const output=el("master-results"); output.replaceChildren();
    el("master-status").textContent=data.matches.length+" snapshot matches"+(data.more?" (first 25)":"")+" · Not live verified";
    for(const item of data.matches) {
      const p=document.createElement("p");
      p.textContent=item.name+" · "+item.subtype+" · "+item.list_id+(item.account_type?" · "+item.account_type:"");
      output.append(p);
    }
  }));
  el("approval-validate").addEventListener("click",()=>perform(async()=>{
    const result=await rpc("validate_online",{name:active.name,expected_revision:active.revision,snapshot:el("master-snapshot").value},true,approvalBase);
    el("approval-status").textContent=result.mode+(result.local_duplicate?" · Duplicate local review found (submission blocked)":"")+". "+result.warnings.join(" ")+(result.draft_duplicates?.checked?" "+duplicateMessage(result.draft_duplicates):"");
    const live=result.online_transaction_check;
    if(live)el("approval-status").textContent+=" · Online: "+live.outcome+(live.details.length?" · "+live.details.map(r=>"ID "+r.id+(r.same_party?" (same party)":" (different party)")+" · "+(r.exact_candidate?"exact candidate":"review differences")+" · linked payments: "+r.linked_payments.map(p=>p.type+" "+p.id).join(", ")).join("; "):"")+" · Read-only; no posting.";
  }));
  el("approval-submit").addEventListener("click",()=>perform(async()=>{
    if(!active||dirty)return;
    if(!qcMode){setQCMode(true);throw Error("Complete QC Review before submitting.");}
    updateQC();
    const qc=qcChecks();
    if(!Object.values(qc).every(Boolean))throw Error("Complete all three QC checks.");
    const invoice=["Sales Invoice","Vendor Bill","Invoice (direction unverified)"].includes(el("accounting-type").value);
    const adjustments=invoice?invoiceAdjustments():null;
    if(invoice&&(!adjustments.discount||!adjustments.freight))throw Error("Enter explicit discount and freight, including zero.");
    if(!await window.ConnectUI.confirm("Submit this saved revision and QC attestations to the assigned independent reviewer? Editing will be locked."))return;
    const result=await rpc("submit",{name:active.name,expected_revision:active.revision,snapshot:el("master-snapshot").value,qc,invoice_adjustments:adjustments},true,approvalBase);
    active.status=result.status; el("review-state").textContent=result.status; el("approval-status").textContent="Submitted to "+result.reviewer+". No QuickBooks posting.";
    await refreshOCR();await refresh(active.name);
  }));
  function showBalance(result) {
    el("statement-summary").textContent=result.currency+" · Opening "+result.opening+" · Increases "+result.increases+" · Decreases "+result.decreases+" · Calculated closing "+result.calculated_closing+" · Statement closing "+result.closing+" · Difference "+result.difference+(result.running_balance_issues.length?" · Running balance mismatch at rows "+result.running_balance_issues.join(", "):"")+(result.balanced?" · Arithmetic balanced":" · Review required");
  }
  function renderComparison(result){
    showBalance(result.balance);
    const box=el("statement-results"),table=document.createElement("table");table.className="accounting-table";
    const head=document.createElement("tr");
    for(const label of ["Row","Date","Description","Amount","Candidate status","Register IDs","Account candidate"]){const th=document.createElement("th");th.textContent=label;head.append(th);}table.append(head);
    for(const row of result.comparison.rows){const tr=document.createElement("tr");for(const value of [row.row,row.date,row.description,row.amount,row.status,row.candidate_ids.join(", "),row.counter_account_candidate?.name||"—"]){const td=document.createElement("td");td.textContent=value;tr.append(td);}table.append(tr);}
    const p=document.createElement("p");p.textContent=result.evidence+" · "+Object.entries(result.comparison.counts).map(([k,v])=>k+": "+v).join(" · ");box.replaceChildren(p,table);
  }
  async function refreshStatementHistory(selected=""){
    const rows=await rpc("history",{name:active.name},false,statementBase);
    el("statement-history").replaceChildren(new Option("Select comparison",""),...rows.map(r=>new Option(r.checked_at+" · "+r.account_id,r.name)));
    el("statement-history").value=selected;
  }
  el("statement-balance").addEventListener("click",()=>perform(async()=>{
    if(!active||dirty)return;
    showBalance(await rpc("balance",{name:active.name},false,statementBase));el("statement-results").replaceChildren();
  }));
  el("statement-account").addEventListener("change",controls);
  el("statement-compare").addEventListener("click",()=>perform(async()=>{
    if(!active||dirty||!el("master-snapshot").value)throw Error("Save statement and select an account snapshot first.");
    if(!await window.ConnectUI.confirm("Confirm CSV belongs to this company, account and currency. Compare only; no posting."))return;
    const row=await rpc("check",{name:active.name,expected_revision:active.revision,snapshot:el("master-snapshot").value,account:el("statement-account").value.trim(),register_csv:el("statement-register").value,confirmation:"AUTHORIZED_REGISTER_COMPARISON"},true,statementBase);
    renderComparison(row.result);await refreshStatementHistory(row.name);
  }));
  el("statement-online").addEventListener("click",()=>perform(async()=>{
    if(!active||dirty||!el("master-snapshot").value)throw Error("Save statement and select a snapshot first.");
    if(!await window.ConnectUI.confirm("Compare this saved statement with the selected Online bank account? Purchase and Deposit candidates only; no posting."))return;
    const row=await rpc("check_online",{name:active.name,expected_revision:active.revision,snapshot:el("master-snapshot").value,account:el("statement-account").value.trim(),confirmation:"AUTHORIZED_ONLINE_BANK_COMPARISON"},true,statementBase);
    renderComparison(row.result);await refreshStatementHistory(row.name);
  }));
  el("statement-desktop-start").addEventListener("click",()=>perform(async()=>{
    if(!active||dirty||!el("master-snapshot").value||!el("statement-account").value)return;
    const extended=el("statement-desktop-extended").checked;
    if(!await window.ConnectUI.confirm("Match existing read-only Desktop bank and payment transactions"+(extended?" plus transfers and simple journals":"")+" for this statement period? No transaction will be posted."))return;
    el("statement-desktop-status").textContent="Checking saved statement and connection…";
    let data;
    try{
      data=await rpc("prepare",{name:active.configuration,confirmation:"READ_ONLY_QUICKBOOKS_TEST",mode:"bank_check",draft:active.name,revision:active.revision,snapshot:el("master-snapshot").value,account:el("statement-account").value,include_extended:extended},true,desktopBankBase);
    }catch(error){
      el("statement-desktop-status").textContent=error.message;
      throw error;
    }
    desktopBankSession={name:active.name,revision:active.revision,configuration:active.configuration,username:data.username};
    el("statement-desktop-password").value=data.password||"";el("statement-desktop-credentials").hidden=!!data.reused;
    if(data.reused){
      el("statement-desktop-status").textContent="Existing authorized Web Connector reused. Run Update Selected in Windows QuickBooks Web Connector (or allow its authorized schedule to run), then check capture. No new QWC needed.";
    }else{
      const url=URL.createObjectURL(new Blob([data.qwc],{type:"application/xml"})),link=document.createElement("a");
      link.href=url;link.download="abenext-bank-comparison.qwc";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
      el("statement-desktop-status").textContent="No reusable authorized connector is active. Open the temporary QWC in Windows Web Connector, enter its password and run Update Selected. The opened company file will be checked against the saved snapshot automatically.";
    }
  }));
  el("statement-desktop-finish").addEventListener("click",()=>perform(async()=>{
    const session=desktopBankSession;
    if(!session||!active||active.name!==session.name||active.revision!==session.revision||dirty)return;
    const status=await rpc("status",{name:session.configuration,username:session.username},false,desktopBankBase);
    el("statement-desktop-status").textContent=status.status+(status.bank_progress?" · "+status.bank_progress.completed+"/"+status.bank_progress.total+" query types":"")+(status.error?" · "+status.error:"");
    if(["Expired or unavailable","Failed"].includes(status.status)){desktopBankSession=null;el("statement-desktop-password").value="";el("statement-desktop-credentials").hidden=true;return;}
    if(status.status!=="Bank check complete")return;
    const row=await rpc("finish_desktop",{name:active.name,username:session.username,confirmation:"AUTHORIZED_DESKTOP_BANK_COMPARISON"},true,statementBase);
    renderComparison(row.result);await refreshStatementHistory(row.name);
    el("statement-desktop-password").value="";el("statement-desktop-credentials").hidden=true;desktopBankSession=null;
    el("statement-desktop-status").textContent="Comparison saved. Excluded currency: "+row.result.excluded_currency+" · Excluded nonpositive/complex movements: "+row.result.excluded_zero+". No transaction posted.";
  }));
  el("statement-apply-accounts").addEventListener("click",()=>perform(async()=>{
    if(!active||dirty||["Pending Approval","Approved for review"].includes(active.status))return;
    const name=active.name,revision=active.revision,snapshot=el("master-snapshot").value,account=el("statement-account").value,check_name=el("statement-history").value,before=JSON.stringify(payload());
    const result=await rpc("desktop_account_candidates",{name,expected_revision:revision,check_name,snapshot,account},true,statementBase);
    if(!result.matches.length){el("statement-desktop-status").textContent="No exact live counter-account suggestions for blank rows.";return;}
    if(!await window.ConnectUI.confirm("Apply "+result.matches.length+" exact live counter-account suggestions to blank rows? Review and save the draft manually. No posting."))return;
    if(active?.name!==name||active.revision!==revision||JSON.stringify(payload())!==before||el("master-snapshot").value!==snapshot||el("statement-account").value!==account||el("statement-history").value!==check_name)return;
    const rows=Array.from(el("accounting-rows").rows).filter(row=>active.catalog[el("accounting-type").value].columns.some(column=>rowValue(row,column).trim()));
    let applied=0;
    for(const match of result.matches){
      const picker=rows[match.row]?.querySelector('td[data-column="QuickBooks Account"] [data-master-picker]'),select=picker?.querySelector("select");
      if(!select||select.value)continue;
      if(!Array.from(select.options).some(option=>option.value===match.list_id))select.append(new Option(match.name,match.list_id));
      select.value=match.list_id;picker.syncMaster?.();applied++;
    }
    if(applied){dirty=true;appliedSnapshot=null;el("review-notice").textContent=applied+" live comparison account candidates applied to blanks. Verify and save before approval.";controls();}
    el("statement-desktop-status").textContent=applied+" account suggestions applied; not posted.";
  }));
  el("statement-refresh").addEventListener("click",()=>perform(()=>refreshStatementHistory()));
  el("statement-history").addEventListener("change",()=>perform(async()=>{
    if(!el("statement-history").value)return;
    const row=await rpc("open_check",{name:active.name,check_name:el("statement-history").value},false,statementBase);renderComparison(row.result);
  }));
  window.addEventListener("beforeunload", event=>{if(dirty){event.preventDefault();event.returnValue="";}});
  perform(companies);
})();
