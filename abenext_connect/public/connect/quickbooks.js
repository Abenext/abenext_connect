(() => {
  "use strict";
  const app = document.getElementById("qb-app");
  if (!app) return;
  const el = id => document.getElementById(id);
  const fields = ["business_name", "provider", "company_hint", "frequency",
    "sync_customers", "sync_vendors", "sync_accounts", "sync_items"];
  const endpoint = "/api/method/abenext_connect.finance.setup_api.";
  const probeEndpoint = "/api/method/abenext_connect.finance.desktop_probe.";
  let current = null, busy = false, dirty = false, probe = null, completeSnapshot = false, offset = 0, snapshotTotal = 0;
  let scheduledQwc = null;
  let pollTimer=null, polling=false, probeSaved=false, probeTerminal=false;
  function stopPolling(){if(pollTimer!==null)clearTimeout(pollTimer);pollTimer=null;}
  const workflowStates=new Map();
  function openStep(id,index){
    const steps=el(id);
    for(const row of steps.children){
      const expanded=Number(row.dataset.stage)===index;
      const button=row.querySelector(".connect-service-jump");
      row.querySelector(".connect-workflow-content").hidden=!expanded;
      button.setAttribute("aria-expanded",String(expanded));
      row.querySelector(".connect-service-jump-arrow").textContent=expanded?"⌄":"›";
      row.classList.toggle("is-expanded",expanded);
    }
  }
  function paintSteps(id,states){
    const steps=el(id);
    Array.from(steps.children).forEach((row,i)=>{
      const state=states[i]||"pending";
      row.dataset.status=state;row.dataset.state=state;
      row.querySelector(".connect-process-marker").textContent=state==="done"?"✓":state==="error"?"!":state==="running"?"":String(i+1);
    });
    const next=states.findIndex(state=>state!=="done");
    const previous=workflowStates.get(id);
    workflowStates.set(id,next);
    // Follow a real change of stage, but never re-open a manually closed
    // row on every poll. An all-done process remains inspectable.
    if(previous!==next)openStep(id,next<0?states.length-1:next);
  }
  for(const id of ["probe-live-steps","schedule-live-steps"]){
    for(const row of el(id).children)row.querySelector(".connect-service-jump").addEventListener("click",event=>{
      openStep(id,event.currentTarget.getAttribute("aria-expanded")==="true"?-1:Number(row.dataset.stage));
    });
  }
  function sectionStatus(id,state,text){const node=el(id);node.dataset.state=state;node.textContent=text;}
  function live(state,title,detail,stage=0,meta="",counts=null){
    sectionStatus("qb-connection-state",state,state==="idle"?"Ready":title);
    const panel=el("probe-live");panel.dataset.state=state;
    el("probe-live-title").textContent=title;el("probe-live-detail").textContent=detail;
    el("probe-live-icon").textContent=state==="success"?"✓":state==="error"?"!":state==="running"?"":state==="waiting"?"↗":"○";
    el("probe-live-progress").hidden=state!=="running";
    el("probe-live-meta").textContent=meta;
    paintSteps("probe-live-steps",Array.from(el("probe-live-steps").children,(step,i)=>i<stage||stage===4?"done":i===stage?(state==="error"?"error":state==="running"?"running":"current"):"pending"));
    const list=el("probe-live-counts");list.replaceChildren();list.hidden=!counts;
    if(counts){for(const [key,value] of Object.entries(counts)){const card=document.createElement("div"),label=document.createElement("span"),number=document.createElement("strong");label.textContent=({Customer:"Customers",Vendor:"Vendors",Account:"Accounts",Item:"Items",ItemService:"Service items"})[key]||key;number.textContent=String(value);card.append(label,number);list.append(card);}}
  }
  function queuePoll(delay=2500){
    stopPolling();if(!probe||dirty||probeTerminal||probeSaved)return;
    pollTimer=setTimeout(async()=>{
      pollTimer=null;if(!probe||dirty||probeTerminal||probeSaved)return;
      if(busy||polling){queuePoll();return;}
      try{await refreshProbeStatus();}catch(e){if(probe&&!probeTerminal&&!probeSaved){el("probe-live-meta").textContent="Status check interrupted. Retrying automatically.";}}
      finally{queuePoll();}
    },delay);
  }
  const scheduleEndpoint = "/api/method/abenext_connect.finance.desktop_schedule.";
  const exportEndpoint = "/api/method/abenext_connect.finance.export_preview_api.";
  const checkEndpoint = "/api/method/abenext_connect.finance.transaction_check_api.";
  const snapshotEndpoint = "/api/method/abenext_connect.finance.snapshot_api.";
  function message(value, blockers = []) {
    el("qb-message").textContent = value;
    el("qb-blockers").replaceChildren(...blockers.map(text => {
      const li = document.createElement("li"); li.textContent = text; return li;
    }));
  }
  function controls() {
    el("saved").disabled = busy;
    el("save").disabled = busy;
    el("qb-connect-next").setAttribute("aria-disabled",String(busy||dirty||!current));
    el("qb-master-next").setAttribute("aria-disabled",String(busy||dirty||!current));
    el("check").disabled = busy || !current || dirty;
    for (const field of fields) el(field).disabled = busy;
    el("probe-company-file").disabled = busy; el("probe-mode").disabled = busy;
    el("probe-save-preferences").disabled=busy||dirty||!current||current.provider!=="Desktop"||!el("probe-company-file").value.trim();
    el("save-snapshot").disabled = busy || dirty || !probe || !completeSnapshot || probeSaved;
    el("saved-snapshot").disabled = busy || dirty || !current;
    el("snapshot-prev").disabled = busy || dirty || !el("saved-snapshot").value || offset === 0;
    el("snapshot-next").disabled = busy || dirty || !el("saved-snapshot").value || offset + 50 >= snapshotTotal;
    el("prepare-probe").disabled = busy || dirty || !current || current.provider !== "Desktop" || !el("probe-company-file").value.trim() || !el("probe-consent").checked;
    el("probe-consent").disabled = busy;
    el("check-review-holder").hidden = el("probe-mode").value !== "transaction_check";
    el("check-review").disabled = busy || dirty || !current;
    el("check-review-refresh").disabled = busy || dirty || !current;
    el("check-history").disabled = busy || dirty || !el("check-review").value;
    el("prepare-export-preview").disabled = busy || dirty || !el("check-review").value;
    el("export-preview-history").disabled = busy || dirty || !el("check-review").value;
    if (el("probe-mode").value === "transaction_check" && !el("check-review").value) el("prepare-probe").disabled = true;
    el("stop-probe").disabled = busy;
    el("schedule-enable").disabled = busy || dirty || !current || current.provider !== "Desktop" || !["15 minutes","30 minutes","Hourly"].includes(current.frequency) || !el("probe-company-file").value.trim() || !el("probe-consent").checked;
    el("schedule-disable").disabled = busy;
    el("schedule-refresh").disabled = busy;
    el("download-qwc").disabled = busy || dirty || !probe || probeTerminal;
    el("probe-status").disabled = busy || dirty || !probe;
  }
  async function request(method, data = {}, post = false, base = endpoint) {
    const headers = {Accept: "application/json"};
    const options = {method: post ? "POST" : "GET", credentials: "same-origin", cache: "no-store", headers};
    let url = base + method;
    if (post) {
      headers["Content-Type"] = "application/json";
      headers["X-Frappe-CSRF-Token"] = app.dataset.csrf;
      options.body = JSON.stringify(data);
    } else {
      url += "?" + new URLSearchParams(data);
    }
    const response = await window.ConnectUI.request(url, options);
    if (!response.ok) throw new Error("Request failed. Check your session, permissions and configuration, then reload if needed.");
    const result = await response.json();
    if (!("message" in result)) throw new Error("Unexpected response. Reload and try again.");
    return result.message;
  }
  function providerHelp() {
    el("provider-help").textContent = el("provider").value === "Desktop"
      ? "Use the company name shown in QuickBooks on your Windows computer."
      : "Use the company name shown in your QuickBooks Online account.";
  }
  function clearProbe() {
    stopPolling(); probe = null; completeSnapshot = false; probeSaved=false; probeTerminal=false; live("idle","",""); el("probe-password").value = ""; el("probe-credentials").hidden = true; el("probe-message").textContent = ""; el("master-preview").replaceChildren();
  }
  function populate(doc) {
    workflowStates.clear();
    clearProbe();
    resetSnapshots(); clearScheduleCredentials();
    el("check-review").replaceChildren(new Option("Select approved review","")); el("check-history-results").replaceChildren();
    el("probe-company-file").value = ""; el("probe-mode").value="preview"; el("probe-consent").checked = false;el("probe-preference-status").textContent="";
    el("qb-form").reset();
    current = doc;
    el("qb-desktop-tools").hidden=doc?.provider!=="Desktop";
    el("qb-company-section").open=true;
    el("qb-connection-section").open=false;
    el("qb-schedule-section").open=false;
    el("qb-history-section").open=false;
    sectionStatus("qb-company-state",doc?"success":"idle",doc?"Saved":"Not saved");
    sectionStatus("qb-history-state","idle","No snapshot selected");
    sectionStatus("qb-schedule-state","idle","Checking…");
    el("qb-next").hidden=!doc;
    const link=el("qb-connect-next");
    link.href=doc?(doc.provider==="Online"?"/connect-online":"/connect-desktop")+"?"+new URLSearchParams({configuration:doc.name}):"/connect-quickbooks";
    link.textContent=doc?.provider==="Online"?"Open Online connection":"Open Desktop connection";
    el("qb-master-next").href=doc?"/connect-masters?"+new URLSearchParams({configuration:doc.name}):"/connect-masters";
    if (doc) for (const field of fields) {
      const input = el(field);
      if (input.type === "checkbox") input.checked = Boolean(doc[field]);
      else input.value = doc[field];
    }
    dirty = false; providerHelp(); controls();
  }
  const preferenceBase="/api/method/abenext_connect.finance.desktop_preferences.";
  async function loadPreferences(){
    if(current?.provider!=="Desktop")return;
    try{
      const data=await request("load",{configuration:current.name},false,preferenceBase);
      el("probe-company-file").value=data.company_file||"";
      el("probe-mode").value=data.test_mode||"preview";
      el("probe-preference-status").textContent=data.company_file?"Saved company file restored · "+data.source:"Enter and save the company file once.";
    }catch(e){el("probe-preference-status").textContent="Saved connection settings could not be loaded. Refresh or check migration.";}
    controls();
  }
  async function savePreferences(){
    if(!current||dirty||current.provider!=="Desktop")throw Error("Save the company configuration first.");
    const result=await request("save",{configuration:current.name,expected_modified:current.modified,company_file:el("probe-company-file").value.trim(),test_mode:el("probe-mode").value},true,preferenceBase);
    el("probe-company-file").value=result.company_file;el("probe-preference-status").textContent="Company file and test mode saved.";
  }
  el("probe-save-preferences").addEventListener("click",()=>perform(savePreferences));
  function rememberConfiguration(){
    const url=new URL(location.href);if(current)url.searchParams.set("configuration",current.name);else url.searchParams.delete("configuration");
    history.replaceState(null,"",url.pathname+url.search+url.hash);
  }
  async function refresh(selected = "") {
    const rows = await request("list_configurations");
    const select = el("saved");
    select.replaceChildren(new Option("New configuration", ""),
      ...rows.map(row => {const option=new Option(row.business_name + " — " + row.provider + " — " + row.company_hint, row.name);option.dataset.listFields=JSON.stringify({...row,...Object.fromEntries(["sync_customers","sync_vendors","sync_accounts","sync_items"].map(key=>[key,row[key]?"Yes":"No"]))});return option;}));
    if (selected && !rows.some(row => row.name === selected)) {
      select.add(new Option("Current configuration", selected));
    }
    select.value = selected;
  }
  async function perform(action) {
    if (busy) return;
    busy=true;const finish=window.ConnectUI.begin(); controls();
    try { await action(); }
    catch(error){window.ConnectUI.notify(error.message); message(error.message); }
    finally{finish(); busy = false; controls(); }
  }
  el("saved").connectDelete = (name, label, report) => perform(async () => {
    if (dirty) { report("Save or discard unsaved changes first."); return; }
    try {
      const record = await request("get_configuration", {name});
      if (!await window.ConnectUI.confirm("Delete unused configuration: " + label + "?")) return;
      const result = await request("delete_configuration", {name, expected_modified:record.modified, confirmation:"DELETE_UNUSED_QB_CONFIGURATION"}, true);
      if (!result.deleted) { report(result.reason || "Deletion blocked."); return; }
      if (current && current.name === name) populate(null);
      await refresh(current ? current.name : "");
      report("Configuration deleted.");
    } catch (error) { report(error.message); }
  });
  for(const id of ["qb-connect-next","qb-master-next"])el(id).addEventListener("click",event=>{if(busy||dirty||!current){event.preventDefault();message("Save the company configuration before opening its connection or master records.");}});
  el("saved").connectBeforeChoose = () => !dirty || window.ConnectUI.confirm("Discard unsaved changes?");
  el("saved").addEventListener("change", async () => {
    const name = el("saved").value;
    if (dirty && !el("saved").connectSelectionApproved && !(await window.ConnectUI.confirm("Discard unsaved changes?"))) {
      el("saved").value = current ? current.name : ""; return;
    }
    perform(async () => {
      try { populate(name ? await request("get_configuration", {name}) : null); rememberConfiguration(); await loadPreferences(); await refreshSnapshots(); await refreshSchedule(); message(""); }
      catch (error) { el("saved").value = current ? current.name : ""; throw error; }
    });
  });
  el("qb-form").addEventListener("input", () => { dirty = true; clearProbe(); sectionStatus("qb-company-state","waiting","Unsaved changes"); providerHelp(); controls(); message("Unsaved changes."); });
  el("qb-form").addEventListener("submit", event => {
    event.preventDefault();
    perform(async () => {
      const values = Object.fromEntries(fields.map(field => [field, el(field).type === "checkbox" ? Number(el(field).checked) : el(field).value]));
      if (!fields.filter(field => field.startsWith("sync_")).some(field => values[field])) {
        message("Select at least one master type."); return;
      }
      const payload = {values};
      if (current) Object.assign(payload, {name: current.name, modified: current.modified});
      const doc = await request("save_configuration", payload, true);
      populate(doc); rememberConfiguration(); await refresh(doc.name); await loadPreferences(); await refreshSnapshots(); await refreshSchedule();
      message("Company saved. Assign it to a customer, then connect QuickBooks.");window.ConnectUI.notify("Company configuration saved.","success");
    });
  });
  el("check").addEventListener("click", () => perform(async () => {
    if (!current || dirty) return;
    const result = await request("check_configuration", {name: current.name});
    message(result.configuration_valid ? "Configuration valid. Live connection unavailable." : "Configuration invalid.", result.blockers || []);
  }));
  el("probe-mode").addEventListener("change", () => { clearProbe(); controls(); });
  el("probe-company-file").addEventListener("input", () => { clearProbe(); controls(); });
  el("probe-consent").addEventListener("change", controls);
  async function refreshWindow() {
    const result = await request("window_status", {}, false, probeEndpoint);
    el("window-message").textContent = result.enabled ? "Test window open (approximately " + Math.ceil(result.expires_in / 60) + " minutes remaining)." : "Test window closed.";
  }
  el("stop-probe").addEventListener("click", () => perform(async () => {
    await request("stop", {}, true, probeEndpoint); clearProbe(); el("probe-consent").checked = false; await refreshWindow(); live("idle","Test window closed","Start a new diagnostic when needed.");
  }));
  el("prepare-probe").addEventListener("click", () => perform(async () => {
    clearProbe();
    if (!current || dirty || current.provider !== "Desktop" || !el("probe-consent").checked) return;
    live("running","Preparing connection","Creating a temporary Web Connector registration.",0);
    let result;
    try { await savePreferences(); result = await request("prepare", {name: current.name, company_file: el("probe-company-file").value.trim(), confirmation: "READ_ONLY_QUICKBOOKS_TEST", mode: el("probe-mode").value, review: el("check-review").value || null}, true, probeEndpoint); } catch(error){live("error","Could not prepare connection",error.message);throw error;}
    probe = {username: result.username, qwc: result.qwc};
    live("waiting","Waiting for Web Connector","Download the QWC, add it on Windows, enter the password and select Update Selected.",1,"Automatic status check every 2.5 seconds");queuePoll(1000);
    el("probe-password").value = result.password;
    el("probe-credentials").hidden = false;
    el("probe-message").textContent = "Temporary diagnostic ready. Download the QWC and run Web Connector within 15 minutes."; await refreshWindow();
  }));
  el("download-qwc").addEventListener("click", () => {
    if (!probe || dirty) return;
    const url = URL.createObjectURL(new Blob([probe.qwc], {type: "application/xml"}));
    const link = document.createElement("a"); link.href = url; link.download = "Abenext-Connect-Diagnostic.qwc";
    document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  async function refreshProbeStatus(){
    if (!probe || !current || dirty || polling || probeSaved) return;
    const token=probe, configuration=current.name;
    polling=true;
    try {
    const result = await request("status", {name: configuration, username: token.username}, false, probeEndpoint);
    if(probe!==token||current?.name!==configuration||dirty||probeSaved)return;
    const status=result.status, progress=result.progress;
    const meta=progress?progress.completed_types+" of "+progress.types+" master types completed · "+progress.total+" records read · "+progress.pages+" pages":"";
    if(Number.isFinite(result.expires_in))el("window-message").textContent="Test window: "+Math.ceil(result.expires_in/60)+" min remaining.";
    if(result.connection_verified){probeTerminal=true;stopPolling();live("success",result.snapshot?"Snapshot complete":"Diagnostic complete",result.snapshot?"QuickBooks data read successfully. Save the snapshot below.":"The requested diagnostic finished successfully.",result.snapshot?3:4,meta,result.snapshot?.counts);}
    else if(status==="Failed"||status==="Expired or unavailable"){probeTerminal=true;stopPolling();live("error",status,result.error||"Start a new diagnostic if needed.",2,meta,progress?.counts);}
    else if(status==="Waiting for Web Connector"){live("waiting",status,"Run Update Selected in QuickBooks Web Connector on Windows.",1,"Checking automatically · "+Math.ceil((result.expires_in||0)/60)+" min remaining");}
    else{live("running",result.company_verified?"Reading QuickBooks data":"Verifying QuickBooks company",status+(progress?.current_type?" · "+progress.current_type:""),2,meta,progress?.counts);}
    el("probe-message").textContent = result.status + (result.error ? " — " + result.error : "");
    completeSnapshot = Boolean(result.snapshot);
    const output = el("master-preview");
    output.replaceChildren();
    for (const group of result.preview || []) {
      const heading = document.createElement("h3");
      heading.textContent = group.kind + ": " + group.count + " previewed, " + group.remaining + " remaining";
      const list = document.createElement("ul");
      for (const name of group.names) {
        const li = document.createElement("li"); li.textContent = name; list.append(li);
      }
      output.append(heading, list);
    }
    if (result.transaction_result) {
      const p = document.createElement("p"); p.textContent = result.transaction_result.outcome + " · " + result.transaction_result.matches.length + " same-party matches · " + result.transaction_result.other_party_count + " other-party matches. No posting authorized."; output.append(p);
    }

    if (result.connection_verified || result.status === "Failed" || result.status === "Expired or unavailable") {
      el("probe-password").value = ""; el("probe-credentials").hidden = true;
    }
    controls();
    }finally{polling=false;}
  }
  el("probe-status").addEventListener("click",()=>perform(refreshProbeStatus));
  function resetSnapshots() {
    offset = 0; snapshotTotal = 0;
    el("saved-snapshot").replaceChildren(new Option("Select a saved snapshot", ""));
    el("snapshot-results").replaceChildren();
  }
  async function refreshSnapshots(selected = "") {
    resetSnapshots();
    if (!current || current.provider!=="Desktop") return;
    const rows = await request("list_snapshots", {name: current.name}, false, snapshotEndpoint);
    sectionStatus("qb-history-state",rows.length?"success":"idle",rows.length?rows.length+" saved":"No snapshots");
    for (const row of rows) {const option=new Option(row.captured_at + " · " + row.total + " records · +" + row.changes.added + " / changed " + row.changes.changed, row.name);option.dataset.listFields=JSON.stringify({...row,added:row.changes.added,changed:row.changes.changed,removed:row.changes.removed});el("saved-snapshot").add(option);}
    if (selected) { el("saved-snapshot").value = selected; await loadSnapshot(0); }
  }
  async function loadSnapshot(nextOffset) {
    const name = el("saved-snapshot").value;
    const output = el("snapshot-results"); output.replaceChildren();
    if (!name || !current || dirty) { offset = 0; snapshotTotal = 0; return; }
    const data = await request("snapshot_rows", {name: current.name, snapshot: name, offset: nextOffset}, false, snapshotEndpoint);
    offset = data.offset; snapshotTotal = data.total;
    const count = document.createElement("p");
    count.textContent = data.total ? (offset+1) + "–" + (offset+data.rows.length) + " of " + data.total : "No records";
    const list = document.createElement("ul");
    for (const row of data.rows) { const li = document.createElement("li"); li.textContent = row.subtype + " · " + row.name + (row.active === false ? " (inactive)" : ""); list.append(li); }
    output.append(count, list);
  }
  el("save-snapshot").addEventListener("click", () => perform(async () => {
    if (!completeSnapshot || !probe || dirty || !current) return;
    live("running","Saving snapshot","Saving verified master identity records locally.",3);
    let row;
    try{row=await request("save_snapshot", {name: current.name, username: probe.username}, true, snapshotEndpoint);}catch(error){live("error","Snapshot not saved",error.message,3);throw error;}
    probeSaved=true;stopPolling();completeSnapshot=false;
    live("success","Snapshot saved",row.total+" master records saved locally. No accounting transactions posted.",4);
    el("probe-message").textContent = "Saved private master snapshot: " + row.total + " records.";window.ConnectUI.notify(row.total+" master records saved locally.","success");
    await refreshSnapshots(row.name);
  }));
  el("saved-snapshot").addEventListener("change", () => perform(() => loadSnapshot(0)));
  el("snapshot-prev").addEventListener("click", () => perform(() => loadSnapshot(Math.max(0, offset-50))));
  el("snapshot-next").addEventListener("click", () => perform(() => loadSnapshot(offset+50)));
  function clearScheduleCredentials() {
    scheduledQwc = null; el("schedule-password").value = ""; el("schedule-credentials").hidden = true;
  }
  let schedulePolling=false;
  function showSchedule(state,title,detail,states){
    sectionStatus("qb-schedule-state",state,title);
    el("schedule-live").dataset.state=state;
    el("schedule-live-title").textContent=title;
    el("schedule-live-icon").textContent=state==="success"?"✓":state==="error"?"!":state==="running"?"":"○";
    el("schedule-status").textContent=detail;
    paintSteps("schedule-live-steps",states);
  }
  async function refreshSchedule() {
    const selected=current?.name;
    const data = await request("status", {}, false, scheduleEndpoint);
    if(current?.name!==selected)return;
    if(!data.enabled){showSchedule("idle","Schedule inactive",data.status,["current","pending","pending"]);clearScheduleCredentials();return;}
    if(!selected||data.configuration!==selected){showSchedule("waiting","Another company has an active schedule","Select the company assigned to the active site-wide scheduled test.",["pending","pending","pending"]);return;}
    const detail=data.interval_minutes+" min · "+data.status;
    if(data.status==="Snapshot saved")showSchedule("success","Scheduled snapshot saved",detail,["done","done","done"]);
    else if(data.status==="Reading")showSchedule("running","Reading QuickBooks records",detail,["done","running","pending"]);
    else if(data.status==="Read failed or closed")showSchedule("error","Scheduled read needs attention",detail,["done","error","pending"]);
    else showSchedule("waiting","Waiting for Web Connector",detail,["done","current","pending"]);
  }
  setInterval(async()=>{
    if(document.hidden||busy||polling||schedulePolling||dirty||!current||current.provider!=="Desktop"||el("qb-desktop-tools").closest("[hidden]"))return;
    schedulePolling=true;
    try{await refreshSchedule();}catch(error){showSchedule("error","Unable to check schedule","Use Refresh status to retry.",["pending","error","pending"]);}
    finally{schedulePolling=false;}
  },10000);
  el("qb-open-connection").addEventListener("click",()=>{el("qb-connection-section").open=true;openStep("probe-live-steps",0);el("probe-company-file").focus();});
  el("qb-open-history").addEventListener("click",()=>{el("qb-history-section").open=true;el("qb-history-section").querySelector("summary").focus();});
  el("schedule-enable").addEventListener("click", () => perform(async () => {
    if (!current || dirty || !el("probe-consent").checked) return;
    if (!await window.ConnectUI.confirm("Authorize QuickBooks read/write permission for FileID registration and up to 24 hours of query-only scheduled snapshots? This replaces the previous scheduled test.")) return;
    clearScheduleCredentials(); clearProbe();
    await savePreferences();
    const data = await request("enable", {name: current.name, company_file: el("probe-company-file").value.trim(), confirmation: "SCHEDULED_READ_ONLY_TEST"}, true, scheduleEndpoint);
    scheduledQwc = data.qwc; el("schedule-password").value = data.password; el("schedule-credentials").hidden = false;
    await refreshSchedule(); openStep("schedule-live-steps",0);
  }));
  el("schedule-download").addEventListener("click", () => {
    if (!scheduledQwc) return;
    const url = URL.createObjectURL(new Blob([scheduledQwc], {type:"application/xml"}));
    const link = document.createElement("a"); link.href = url; link.download = "Abenext-Connect-Scheduled-Read.qwc";
    document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  el("schedule-disable").addEventListener("click", () => perform(async () => {
    await request("disable", {}, true, scheduleEndpoint); clearScheduleCredentials(); await refreshSchedule();
  }));
  el("schedule-refresh").addEventListener("click", () => perform(async () => {
    await refreshSchedule(); await refreshWindow(); if (current && !dirty) await refreshSnapshots();
  }));
  el("check-review").addEventListener("change",()=>{clearProbe();el("export-preview-results").replaceChildren();controls();});
  el("check-review-refresh").addEventListener("click",()=>perform(async()=>{
    if (!current || dirty) return;
    const rows=await request("available",{configuration:current.name},false,checkEndpoint);
    el("check-review").replaceChildren(new Option("Select approved review",""),...rows.map(row=>new Option(row.kind+" · "+row.reference,row.name)));
    clearProbe();
  }));
  el("check-history").addEventListener("click",()=>perform(async()=>{
    const rows=await request("history",{review:el("check-review").value},false,checkEndpoint);
    const output=el("check-history-results"); output.replaceChildren();
    for (const row of rows) {
      const p=document.createElement("p");p.textContent=row.checked_at+" · "+row.result.outcome+" · "+row.result.matches.length+" same-party matches";
      output.append(p);
    }
    if (!rows.length) output.textContent="No saved checks.";
  }));
  function renderExportPreviews(rows) {
    const output=el("export-preview-results"); output.replaceChildren();
    if(!rows.length){output.textContent="No prepared previews.";return;}
    for(const row of rows){
      const card=document.createElement("div"), title=document.createElement("strong"), meta=document.createElement("p"), list=document.createElement("ul");
      title.textContent=row.operation+" · "+row.reference+" · "+row.state;
      meta.textContent=row.prepared_at+" · "+row.currency+" "+row.total+" · "+row.line_count+" lines";
      for(const blocker of row.blockers){const li=document.createElement("li");li.textContent=blocker;list.append(li);}
      card.append(title,meta,list);output.append(card);
    }
  }
  el("prepare-export-preview").addEventListener("click",()=>perform(async()=>{
    if(!el("check-review").value || !await window.ConnectUI.confirm("Prepare a blocked dry-run candidate? No data will be posted."))return;
    const row=await request("prepare",{review:el("check-review").value,confirmation:"PREPARE_BLOCKED_DRY_RUN"},true,exportEndpoint);
    renderExportPreviews([row]);
  }));
  el("export-preview-history").addEventListener("click",()=>perform(async()=>{
    renderExportPreviews(await request("history",{review:el("check-review").value},false,exportEndpoint));
  }));
  providerHelp(); perform(async () => {
    const selected=new URLSearchParams(location.search).get("configuration");
    await refresh();
    if(selected&&/^[A-Za-z0-9_-]{1,140}$/.test(selected)){
      const doc=await request("get_configuration",{name:selected});
      await refresh(doc.name);populate(doc);el("saved").connectShowDetail?.(doc.name);await loadPreferences();await refreshSnapshots();
    }
    await refreshWindow(); await refreshSchedule();
  });
})();
