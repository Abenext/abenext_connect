# Connect Server contract handoff — proposal, not published API

The existing Abenext Server develop tree has AI License/AI Plan/AI Usage
Log only; the platform licensing-api-v1 contract is already used by AI
clients. Do not reinterpret v1 AI entitlements as Connect authorization.
The Server maintainer must publish and implement the next approved
contract alongside v1, without changing legacy wire behavior.

Required capabilities:
* authenticate installation/site and central customer identity; authorize
  exact local company binding and feature ID per action; no site-global
  grant may substitute for customer/company authorization;
* authoritative entitlement expiry, suspension, revocation, replay
  protection, atomic quota and usage metering with per-feature meters;
* separate authorization for read, write, scheduled automation, portal
  downloads, secure upload, and external AI tasks;
* AI extraction/mapping schema and documented consent, allowed fields,
  bounded size, retention, output validation, model routing and usage;
* exact error contract, versioning, signed request/response or equivalent
  authenticated transport, sandbox fixtures and backward compatibility.

No endpoint name, signing format, credentials or task identifier is assumed
here. This is a handoff requirement, not authorization to transmit any
customer data. Connect retains fail-closed behavior until the actual
approved Server implementation and contract are available.
