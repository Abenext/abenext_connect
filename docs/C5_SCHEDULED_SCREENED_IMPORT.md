# ShareFile bounded scheduled import

The existing read scheduler now has an internal direct-file import path.
Requires active scoped central grants, requested Import only/Two-way policy,
matching schedule interval, folder scope, private storage, scanner and
operator-verified network/automatic import. Select at most three new
supported files from a complete bounded inventory; verify provider file
identity, parent, metadata stability, bounded download, local malware
screening and exact original checksum before persistence. Recheck scheduler
fence and customer/company scope after network and scan. No overwrite,
recursion, inferred deletion or remote upload. Already imported version IDs
are skipped; manual import verifies existing bytes. Partial batches are
durable but worker failure can stop the schedule for operator review.
Current entitlement adapter still denies scheduled execution. Actual
provider, Frappe, worker and network tests required. Upload dispatcher,
central contract and commercial activation remain pending.
Reference: https://api.sharefile.com/docs/resource?name=Items
