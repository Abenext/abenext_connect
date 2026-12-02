(() => {
  "use strict";
  const app = document.getElementById("review-app");
  if (!app) return;
  const el = id => document.getElementById(id);
  const fields = ["category", "kind", "confidence", "reason", "ref", "date"];
  let catalog = {}, candidates = {}, suggested = "";
  const workspace = el("accounting-review");
  function renderSchema() {
    const kind = el("accounting-type").value;
    const schema = catalog[kind];
    if (!schema) return;
    el("accounting-route").textContent = "QuickBooks review: " + schema.quickbooks_review;
    const inputs = schema.fields.map((field, index) => {
      const label = document.createElement("label"), input = document.createElement("input");
      input.id = "accounting-field-" + index; input.type = "text"; input.maxLength = 256;
      input.autocomplete = "off"; label.htmlFor = input.id; label.textContent = field;
      if (kind === suggested) input.value = candidates[field] || "";
      label.append(input); return label;
    });
    el("accounting-fields").replaceChildren(...inputs);
    const row = document.createElement("tr");
    for (const column of [...schema.columns, "Action"]) {
      const th = document.createElement("th"); th.scope = "col"; th.textContent = column; row.append(th);
    }
    el("accounting-head").replaceChildren(row);
    el("accounting-rows").replaceChildren();
  }
  el("accounting-type").addEventListener("change", () => {
    if (!window.confirm("Changing document type clears temporary field and row edits. Continue?")) {
      el("accounting-type").value = el("accounting-type").dataset.current; return;
    }
    el("accounting-type").dataset.current = el("accounting-type").value; renderSchema();
  });
  el("accounting-add-row").addEventListener("click", () => {
    const schema = catalog[el("accounting-type").value];
    const body = el("accounting-rows");
    if (!schema || body.children.length >= 200) return;
    const row = document.createElement("tr");
    for (const column of schema.columns) {
      const td = document.createElement("td"), input = document.createElement("input");
      input.type = "text"; input.maxLength = 256; input.autocomplete = "off"; input.setAttribute("aria-label", column);
      td.append(input); row.append(td);
    }
    const td = document.createElement("td"), remove = document.createElement("button");
    remove.type = "button"; remove.textContent = "Remove"; remove.addEventListener("click", () => row.remove());
    td.append(remove); row.append(td); body.append(row);
  });
  el("review-form").addEventListener("submit", async event => {
    event.preventDefault();
    const button = el("review-submit");
    if (button.disabled) return;
    if (!workspace.hidden && !window.confirm("Reclassifying clears temporary accounting edits. Continue?")) return;
    button.disabled = true; workspace.hidden = true;
    for (const field of fields) el("review-" + field).textContent = "—";
    el("review-notice").textContent = "Checking sample text…";
    try {
      const response = await fetch("/api/method/abenext_connect.intelligence.review_api.classify_sample", {
        method: "POST", credentials: "same-origin", cache: "no-store",
        headers: {"Content-Type": "application/json", "X-Frappe-CSRF-Token": app.dataset.csrf},
        body: JSON.stringify({text: el("review-text").value})
      });
      if (!response.ok) throw new Error("Classification failed. Check the sample or your session.");
      const result = (await response.json()).message;
      const cls = result.classification;
      el("review-category").textContent = cls.category;
      el("review-kind").textContent = cls.document_type || "Needs review";
      el("review-confidence").textContent = cls.confidence;
      el("review-reason").textContent = cls.reason;
      el("review-ref").textContent = result.reference_candidates.join(", ") || "None";
      el("review-date").textContent = result.date_candidates.join(", ") || "None";
      catalog = result.review_catalog || {}; candidates = result.field_candidates || {}; suggested = result.suggested_type;
      el("accounting-type").replaceChildren(...Object.keys(catalog).map(kind => new Option(kind, kind)));
      el("accounting-type").value = suggested; el("accounting-type").dataset.current = suggested;
      renderSchema(); workspace.hidden = false;
      el("review-notice").textContent = "Suggestions ready. No transaction posted.";
    } catch (error) { el("review-notice").textContent = error.message; }
    finally { button.disabled = false; }
  });
})();
