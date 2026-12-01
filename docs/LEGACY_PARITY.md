# Legacy parity intake (owner-supplied archive, 2026-12-01)

Source: abenext_client_portal.zip, SHA-256
8e163d8a2031045fda2362a1f6d71be7a94b6adf00e5960d2a00457875a52fbd.

The owner has requested reuse of this source and parity with existing functionality,
not new scope. This checkpoint is a partial source port, not a production release
or confirmation of distribution rights. Original archive and installed app are unchanged.

## Verified archive evidence

- 349 files overall; 335 in the Python package; 253 Python files; 32 JavaScript files.
- 13 legacy modules, 21 shipped DocType JSON definitions. Runtime-created
  schemas and server-side customizations are not covered by these 21.
- Three nonempty exact duplicate groups:
  - ShareFile explorer JS and JSON in both package-level and module page folders.
  - QuickBooks master2way/ui.js and deployed vfg_qb_master_sync.js.
    Source and generated output need a single build source, not arbitrary deletion.
- Eight repeated top-level function names across six files:
  bank_extract_api.extract_accounting_document; document_extract.extract_queue_document
  and _v6_structured; qcr_auto_ocr._eligible and queue_if_eligible;
  reverse_scheduler.run (three definitions); whatsapp_bot.get_preview;
  whatsapp_dynamic_menu.dynamic_preview. Some are wrappers; resolve call graphs
  before removing them.
- Legacy hooks register four on_update handlers for QB Approval Queue, multiple
  global dialer assets and ERP-specific Customer/Supplier/Account events.
  Multiple handlers are not proof of duplicate processing.
- Shipped schemas: 14 VFG DMS/client records, four Abenext 3CX records, three
  telephony records. Runtime schema builders for master sync, chat and approval
  forms need a read-only live inventory.
- Legacy package declares Twilio but some OCR and spreadsheet dependencies
  are optional imports. The legacy MIT notice has placeholder copyright fields.

## Parity work by approved feature

| Feature | Source evidence / migration target | Status |
|---|---|---|
| C01 Finance | quickbooks_integration, quickbooks_online, live_financial; master sync, QBWC, approval and extraction | Pending baseline and transaction tests |
| C02 Documents | document_management, DMS DocTypes, mapping and permissions | Pending isolated schema |
| C03 OCR Review | dms_content_classifier, document_extract, competing background hooks | Pure classification port started; extraction and review not implemented |
| C04 Files | sharefile, reverse scheduler, explorer, OAuth | Pending connector and sync tests |
| C05 WhatsApp | webhook, bot, menus, flows, verification, media | Pending consolidation and signature/replay checks |
| C06 Email | email_integration, email intake and approval queue panel | Pending permissions and attachment tests |
| C07 Inbox | abenext_chat and unread badge | Pending standalone chat schema and interface |
| C08 Calls | 3cx, threecx, telephony and abenext_telephony | Pending provider adapters and scoped interface |
| C09 Clients | legacy client portal, client mapping, tasks and reports | Pending independent portal authorization and schema |
| C10 Automation | doc_events, scheduler_events and background services | Pending idempotent dispatch |
| C11 Control Center | abenext_module_settings and current foundation | Foundation only; entitlement contract pending |

## Acceptance requirements

Do not install this branch on customer sites. Preserve legacy data and names on
existing sites; do not register overlapping DocTypes, routes, workspace names,
global hooks or workers. Inventory live schema and existing app collisions,
map dependencies (including ERP-specific records) to explicit adapters,
and obtain owner approval for distribution terms and any schema migration.
No credentials, customer-specific configuration or production records are copied.
All writes, scheduler activation, external messaging and financial posting remain
disabled. The new classifier is an internal pure function, not a public API,
and does not enable a feature or bypass licensing.

Classifier differences: ambiguous invoices and accounting reports explicitly
remain Needs Review; daily sales matching no longer requires named merchants;
input size is bounded before normalization. These differences require parity
review on synthetic and owner-authorized redacted fixtures. No live Frappe,
OCR, provider or migration tests have been run.
