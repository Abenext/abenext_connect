# Connect brand alignment

Use the exact existing Abenext PNG from Abenext/abenext_engage
commit 5882737f34635c8e66df95741ed4d69bcfee57c6
(blob 324c50699f645a2b641165f3a8228af08a779ef3).
Bundled locally in Connect, no dependency on Engage or external image URL.
Shared brand header on all standalone Connect routes, including the
restricted/sign-in screen and client workspace. Navy navigation and pink
active item aligned with Engage. Existing access checks, login endpoints,
entitlements and provider operations unchanged. Frappe's general /login
page is outside this change. Browser verification required after build.
