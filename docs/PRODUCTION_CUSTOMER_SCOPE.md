# Combined production workstream C2.5–C8

First live customer will be Abenext, created by the operator as normal data,
not embedded in code. Each customer can own multiple existing company
configurations; a configuration is permanently assigned to exactly one
customer. Explicit ownership confirmation required for attaching existing
data. Never infer ownership from labels. No auto adoption or transfer.
Existing diagnostic endpoints remain Administrator-only. Customer portal
membership is explicit per company, and original access requires a separate
per-user, per-document grant, current company revision, matching checksum,
approved review and enabled user/customer/company/membership/grant. Revoking
membership revokes old grants. No guest access or generic DocType permissions.
Public portal endpoints also require connect.portal entitlement, currently
deny-only. No local entitlement bypass. No customer-visible data released.

Master architecture central Server is source of entitlements, local settings
may only narrow grants. Published licensing-api-v1 contract is for Abenext AI;
no general Connect entitlement contract found. Do not invent one or change
Server from this repository. All production provider writes remain disabled.
This is a foundation, not verified tenant isolation of all existing routes;
database/browser permission and concurrency tests remain required. No automatic
customer signup, billing, production file storage, automatic provider sync,
or posting completed by this change. Legacy app and live site untouched.
