# Abenext Connect

Private, standalone Frappe application `abenext_connect`, governed by the approved Connect v1.1 handoff. The legacy `abenext_client_portal` remains unchanged. No ERPNext or sibling app dependency.

C1 foundation — in development, not a commercial release. See [tracker](docs/C1.md) and the [pinned master architecture](https://github.com/Abenext/abenext-platform/tree/b4ae956e2ff946ca5a145ce2be4edde2efa1bcb8).

Offline: `python -m unittest discover -s tests -v`.

Read-only baseline verification from a checkout:
```sh
python tools/check_qb_baseline.py --source /path/to/abenext_client_portal/abenext_client_portal/quickbooks_integration
```
The source argument is the QuickBooks integration directory, not a database. The checker prints only relative paths, digests and state. It does not apply the patch. No legacy code is included.

Do not deploy to customers. Installation ZIP releases must be generated from a verified committed revision, with manifest, out-of-band checksum, backup, locking, journal, explicit recovery and exact ZIP cleanup after verified success. See master quality standard. The earlier uncommitted prototype ZIP is not a GitHub release.

## Development verification

Run `python tools/check_release.py` from the checkout (Python 3.10+ and Node.js required), then `python -m unittest discover -s tests -q`. The checker is read-only: syntax, DocType metadata, local asset references, and an inventory of whitelisted APIs. It is not an authorization proof or a live integration test. See [development readiness and staging validation](docs/development-readiness.md). Central licensing remains blocked; do not deploy commercially.
