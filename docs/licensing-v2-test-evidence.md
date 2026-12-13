# V2 client verification evidence

Pinned central source: `1b410ca8bdb40be78e38c7e80c684715acc229e9`.

Actual local checks completed using the exact signed payloads and signatures fetched from that source:
- Ed25519 active entitlement signature: PASS.
- Ed25519 signed read-only entitlement: PASS.
- Ed25519 grace entitlement: PASS.
- Ed25519 usage grant: PASS.
- Tampered usage grant: rejected (PASS).
- Canonical HMAC entitlement request: PASS.
- Canonical HMAC grant request: PASS.
- Canonical HMAC settle request: PASS.

These are eight cryptographic checks, not the complete official schema/reference verifier or a Frappe client integration run. The local environment could not resolve github.com for a checkout. The connector supplied the source and committed unchanged test assets. Run the full official verifier and unit suite in a disposable checkout:

```bash
python tests/contract_v2/verify_fixtures.py
python -m unittest discover -s tests -p 'test_licensing_v2_*.py' -v
python -m unittest discover -s tests -q
```

No production activation, central HTTP request, provider dispatch or live customer write was performed. Review branch only. The broader application guard, grant integration and read-only paths are incomplete and must not be released yet.

## GitHub CI evidence

Run 49022320736 on commit b3e4f68: 451 tests, 3 failures, 12 errors, 3 skipped. Errors were missing cryptography dependencies; failures were old guard assertions (Email candidate read, Engage gate, Online callback) from the v2 migration. Updated workflow installs package dependencies and executes the official unchanged fixture verifier. Updated offline tests exercise the new gate behavior and explicitly fake central Desktop grant callbacks only in tests. The new run must be checked before reporting success.
