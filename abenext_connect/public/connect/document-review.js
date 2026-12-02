(() => {
  "use strict";
  const app = document.getElementById("review-app");
  if (!app) return;
  const el = id => document.getElementById(id);
  const fields = ["category", "kind", "confidence", "reason", "ref", "date"];
  el("review-form").addEventListener("submit", async event => {
    event.preventDefault();
    const button = el("review-submit");
    if (button.disabled) return;
    button.disabled = true;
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
      el("review-notice").textContent = "Suggestions ready. No transaction posted.";
    } catch (error) { el("review-notice").textContent = error.message; }
    finally { button.disabled = false; }
  });
})();
