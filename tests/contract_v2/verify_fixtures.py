#!/usr/bin/env python3
"""Check the v2 fixtures: schemas, HMAC request signatures, Ed25519 envelopes and client decisions.

Run:  python3 contracts/licensing-api-v2/verify_fixtures.py   (needs: cryptography, jsonschema>=4.18)
Exit code 0 when every check passes.
"""

import hashlib
import hmac
import json
import pathlib
import sys

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "reference"))
import abenext_licence_check as lc  # noqa: E402

SCHEMAS = {p.name: json.loads(p.read_text()) for p in (HERE / "schemas").glob("*.schema.json")}
REGISTRY = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values())
FIX = {p.stem: json.loads(p.read_text()) for p in (HERE / "fixtures").glob("*.json")}
KEYS = {FIX["test-keys"]["kid"]: FIX["test-keys"]["public_key"]}
SECRET = FIX["test-keys"]["hmac_secret"]
NOW = FIX["test-keys"]["fixed_now"]
ME = lc.Installation("abenext_engage", "client.example.com", "6f1c2a9e-3b7d-4c51-9a2e-0d4f8b7c6a15")

failures = []


def check(name, ok):
	print(("PASS " if ok else "FAIL ") + name)
	if not ok:
		failures.append(name)


def valid(schema, instance):
	validator = Draft202012Validator(SCHEMAS[f"{schema}.schema.json"], registry=REGISTRY)
	errors = list(validator.iter_errors(instance))
	for e in errors[:3]:
		print("   ", schema, list(e.path), e.message)
	return not errors


def raises(fn):
	try:
		fn()
	except lc.LicenceCheckError:
		return True
	return False


# Schemas of replies and requests
for fixture, schema in {
	"keys-response": "keys-response", "activate-response": "activate-response",
	"entitlement-response": "entitlement-response", "entitlement-read-only": "entitlement-response",
	"entitlement-grace": "entitlement-response", "grant-response": "grant-response", "settle-response": "settle-response", "error-read-only": "error-response",
	"error-replayed": "error-response", "error-operation-conflict": "error-response",
	"catalogue-response": "catalogue-response",
}.items():
	check(f"schema {fixture}", valid(schema, FIX[fixture]))
for name in ("activate-request", "entitlement-request", "grant-request", "settle-request"):
	check(f"schema {name}", valid(name, json.loads(FIX[name]["raw_body"])))
check("schema entitlement payload", valid("entitlement-payload", FIX["entitlement-response"]["entitlement"]["payload"]))
check("schema grant payload", valid("grant-payload", FIX["grant-response"]["grant"]["payload"]))

# HMAC on signed requests; the raw body is exactly canonical()
for name in ("entitlement-request", "grant-request", "settle-request"):
	raw = FIX[name]["raw_body"].encode()
	sig = hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
	check(f"hmac {name}", hmac.compare_digest(sig, FIX[name]["headers"]["X-Abenext-Signature"]))
	check(f"canonical {name}", lc.canonical(json.loads(raw)) == raw)
raw, headers = lc.signed_request(json.loads(FIX["grant-request"]["raw_body"]), "ABX-LIC-0000000001", SECRET)
check("reference signer reproduces the fixture", headers["X-Abenext-Signature"] == FIX["grant-request"]["headers"]["X-Abenext-Signature"])

# Entitlement decisions
ent = FIX["entitlement-response"]["entitlement"]
p = ent["payload"]
st = lc.evaluate_entitlement(ent, KEYS, ME, now=NOW)
check("entitlement active", (st.state, st.reason) == ("active", None))
st = lc.evaluate_entitlement(ent, KEYS, ME, now=NOW + 6 * 86400)
check("offline day 6: still usable, refresh due", st.state != "read_only" and st.needs_refresh)
st = lc.evaluate_entitlement(ent, KEYS, ME, now=NOW + 7 * 86400 + 1)
check("offline after 7 days: read-only", (st.state, st.reason) == ("read_only", "entitlement_stale"))
st = lc.evaluate_entitlement(ent, KEYS, ME, now=NOW - 3600, last_seen_issued_at=NOW)
check("clock moved back: read-only", st.reason == "clock_invalid")
other = lc.Installation("abenext_engage", "other.example.com", ME.installation_id)
check("other site: read-only", lc.evaluate_entitlement(ent, KEYS, other, now=NOW).reason == "invalid_entitlement")
check("other product: read-only", lc.evaluate_entitlement(ent, KEYS, lc.Installation("abenext_connect", ME.site_domain, ME.installation_id), now=NOW).reason == "invalid_entitlement")
ro = FIX["entitlement-read-only"]["entitlement"]
check("signed read-only state", lc.evaluate_entitlement(ro, KEYS, ME, now=NOW).state == "read_only")
check("no entitlement: read-only", lc.evaluate_entitlement(None, KEYS, ME, now=NOW).reason == "no_entitlement")
check("unknown key: read-only", lc.evaluate_entitlement(ent, {"prod-2027-01": KEYS[ent["kid"]]}, ME, now=NOW).reason == "invalid_entitlement")

# Grace from the signed dates, even offline (entitlement-grace: paid through 10 Dec, grace until 15 Dec)
import datetime as dt  # noqa: E402

def at(day):
	return dt.datetime.fromisoformat(day + "T12:00:00+00:00").timestamp()

gr = FIX["entitlement-grace"]["entitlement"]
st = lc.evaluate_entitlement(gr, KEYS, ME, now=at("2026-12-13"))
check("grace: full use with renewal reminder", (st.state, st.renew_reminder) == ("grace", True))
st = lc.evaluate_entitlement(gr, KEYS, ME, now=at("2026-12-16"))
check("grace over, offline: read-only from signed dates", (st.state, st.reason) == ("read_only", "expired"))

# Grants
g = FIX["grant-response"]["grant"]
gp = g["payload"]
kw = dict(feature=gp["feature"], action=gp["action"], operation_id=gp["operation_id"], scope=gp["scope_digest"],
	payload=gp["payload_digest"], current_epoch=3)
check("grant accepted", lc.check_grant(g, KEYS, ME, now=NOW + 10, **kw)["units"] == 300)
check("grant expired", raises(lambda: lc.check_grant(g, KEYS, ME, now=gp["expires_at"] + 1, **kw)))
check("grant after revocation", raises(lambda: lc.check_grant(g, KEYS, ME, now=NOW + 10, **{**kw, "current_epoch": 4})))
check("grant changed payload", raises(lambda: lc.check_grant(g, KEYS, ME, now=NOW + 10, **{**kw, "payload": "0" * 64})))
check("grant other company", raises(lambda: lc.check_grant(g, KEYS, ME, now=NOW + 10, **{**kw, "scope": lc.scope_digest("company", "Other LLC")})))
check("grant other operation", raises(lambda: lc.check_grant(g, KEYS, ME, now=NOW + 10, **{**kw, "operation_id": "call-other-00001"})))
check("grant tampered", raises(lambda: lc.check_grant(FIX["grant-tampered"]["grant"], KEYS, ME, now=NOW + 10, **kw)))
check("entitlement is not a grant", raises(lambda: lc.check_grant(ent, KEYS, ME, now=NOW + 10, **kw)))

print()
print("ALL PASSED" if not failures else f"{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
