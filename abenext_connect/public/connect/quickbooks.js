(() => {
  "use strict";
  const app = document.getElementById("qb-app");
  if (!app) return;
  const el = id => document.getElementById(id);
  const fields = ["business_name", "provider", "company_hint", "frequency",
    "sync_customers", "sync_vendors", "sync_accounts", "sync_items"];
  const endpoint = "/api/method/abenext_connect.finance.setup_api.";
  let current = null, busy = false, dirty = false;
  function message(value, blockers = []) {
    el("qb-message").textContent = value;
    el("qb-blockers").replaceChildren(...blockers.map(text => {
      const li = document.createElement("li"); li.textContent = text; return li;
    }));
  }
  function controls() {
    el("saved").disabled = busy;
    el("save").disabled = busy;
    el("check").disabled = busy || !current || dirty;
    for (const field of fields) el(field).disabled = busy;
  }
  async function request(method, data = {}, post = false) {
    const headers = {Accept: "application/json"};
    const options = {method: post ? "POST" : "GET", credentials: "same-origin", headers};
    let url = endpoint + method;
    if (post) {
      headers["Content-Type"] = "application/json";
      headers["X-Frappe-CSRF-Token"] = app.dataset.csrf;
      options.body = JSON.stringify(data);
    } else {
      url += "?" + new URLSearchParams(data);
    }
    const response = await fetch(url, options);
    if (!response.ok) throw new Error("Request failed. Check your session, permissions and configuration, then reload if needed.");
    const result = await response.json();
    if (!("message" in result)) throw new Error("Unexpected response. Reload and try again.");
    return result.message;
  }
  function providerHelp() {
    el("provider-help").textContent = el("provider").value === "Desktop"
      ? "Enter a recognizable company name. Web Connector identity verification is pending."
      : "Enter a recognizable company name. Intuit OAuth company verification is pending.";
  }
  function populate(doc) {
    el("qb-form").reset();
    current = doc;
    if (doc) for (const field of fields) {
      const input = el(field);
      if (input.type === "checkbox") input.checked = Boolean(doc[field]);
      else input.value = doc[field];
    }
    dirty = false; providerHelp(); controls();
  }
  async function refresh(selected = "") {
    const rows = await request("list_configurations");
    const select = el("saved");
    select.replaceChildren(new Option("New configuration", ""),
      ...rows.map(row => new Option(row.business_name + " — " + row.provider + " — " + row.company_hint, row.name)));
    if (selected && !rows.some(row => row.name === selected)) {
      select.add(new Option("Current configuration", selected));
    }
    select.value = selected;
  }
  async function perform(action) {
    if (busy) return;
    busy = true; controls();
    try { await action(); }
    catch (error) { message(error.message); }
    finally { busy = false; controls(); }
  }
  el("saved").addEventListener("change", () => {
    const name = el("saved").value;
    if (dirty && !window.confirm("Discard unsaved changes?")) {
      el("saved").value = current ? current.name : ""; return;
    }
    perform(async () => {
      try { populate(name ? await request("get_configuration", {name}) : null); message(""); }
      catch (error) { el("saved").value = current ? current.name : ""; throw error; }
    });
  });
  el("qb-form").addEventListener("input", () => { dirty = true; providerHelp(); controls(); message("Unsaved changes."); });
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
      populate(doc); await refresh(doc.name);
      message("Configuration saved. Provider connection has not been verified.");
    });
  });
  el("check").addEventListener("click", () => perform(async () => {
    if (!current || dirty) return;
    const result = await request("check_configuration", {name: current.name});
    message(result.configuration_valid ? "Configuration valid. Live connection unavailable." : "Configuration invalid.", result.blockers || []);
  }));
  providerHelp(); perform(() => refresh());
})();
