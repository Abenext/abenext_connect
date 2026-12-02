# Durable master name mapping and conflict history

New /connect-master-sync administrator route. Explicitly link exact active
Desktop/Online provider ID from latest validated capture; immutable local
mapping identity and acknowledged name/provider version. Name-only mirror
can be edited locally and compared to last acknowledged baseline. Remote-only
change may be adopted locally on explicit confirmation; both-side changes
require conflict review and explicit remote choice. No missing-record delete
or recreation. Direction settings constrain local adoption/editing. Persist
comparison and local adoption events; history latest 50, mappings latest 100.
No automatic link by name, no remote writes or automatic dispatch. Export
decision is a suggestion, not an executable master request. Scope/revision
changes block existing mappings until a future explicit rebind workflow.
Contact details, account type, pricing, inventory, read-back acknowledgements
and full two-way execution remain out of scope of this checkpoint. Only
captured snapshot data, not live provider state. Fixed Online frozen review
digest verification to use realm mapping rather than Desktop scope_key.
Offline tests added; previous master request CI passed, latest prior CI
was in progress. Frappe migration and runtime verification pending. No live
changes.