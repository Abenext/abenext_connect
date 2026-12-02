# Proposed Connect Server contract v1 — REVIEW REQUIRED
Status: proposal only; not approved, published or implemented by Server.
Platform main b4ae956 and Server 9d0a4e6 currently have an AI-only v1 license.
This proposal does not change that contract, add a local grant, or guess a
production endpoint. Connect remains deny-only until Server maintainer
approval and coordinated implementation.

## Scope and authentication
Bind every request to registered installation/site ID, Server customer ID,
local customer and company scope IDs, exact frozen feature ID, action
(read/write/receive/send/schedule/ai_draft), operation ID and unique nonce.
Server owns installation-to-customer/company binding; no caller-supplied
scope may confer rights. Require mutually authenticated transport or
approved signed installation credentials; choose asymmetric algorithm,
trusted key distribution/rotation, issuer/audience, canonical bytes and
replay protection in the cross-product review. Never use unsigned JSON
or caller-supplied signature verification to authorize runtime work.

## Grant and usage reservation
Server returns exact bound tuple, decision, issued/expiry <=120 seconds,
grant ID, reservation ID and revocation epoch. Server checks plan, feature,
action, installation, scope, quota and current revocation. Reserve quota
atomically by operation; repeat same operation idempotently, reject
changed scope or payload. Check current grant/revocation immediately
before external action. Settle confirmed used/unused or unknown against
same reservation. Unknown retains reservation pending reconciliation;
no blind retry, no double usage. Fail closed on timeouts, expiry, mismatched
scope, invalid signature, missing meters, clock skew or revocation.

## AI WhatsApp bot task
Proposed task: connect.whatsapp.public_faq_draft.candidate.v1. Requires
both licensed WhatsApp operation and intelligence AI grant; only
explicitly authorized sanitized question plus public FAQ snippets.
No raw chat history, recipient addresses, credentials, private documents
or account balances. Output bounded structured draft/handover with FAQ
references; validate schema and human review. No model output can issue
a command, grant access, send messages, or override opt-out. Server selects
AI provider/model and owns consent, retention, usage pricing and meters.
Do not call existing AI-only v1 with an invented task.

## Acceptance
Approve versioned JSON schema and exact endpoint/auth design in platform
and Server repos; test positive/negative signed fixtures, tenant swapping,
replay, revoke during dispatch, quota race, lost response, idempotent
settlement and provider failure. Then implement signed client, central
adapter and isolated site tests. Candidate Python validators in this
repository are offline fixtures only, not security verification. No Server
or platform repository modified; no central calls or license issued.
