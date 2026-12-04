"""Unapproved signed-grant fixture; not connected to runtime entitlements.

Only locally provisioned public keys are trusted. No key discovery, remote
endpoint, secret storage, grant issuance or provider dispatch is implemented.
"""
import base64
import binascii
import json
import re
from . import central_contract_candidate as contract

DOMAIN = b"abenext-connect-grant-candidate-v1\x00"

def canonical(grant):
    if not isinstance(grant, dict):
        raise ValueError("Invalid grant")
    try:
        raw = json.dumps(grant, ensure_ascii=True, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("ascii")
    except (TypeError, ValueError):
        raise ValueError("Invalid grant encoding") from None
    if len(raw) > 8192:
        raise ValueError("Grant exceeds bounds")
    return DOMAIN + raw

def verify(expected, envelope, trusted_keys, now, *, minimum_revocation_epoch):
    """Verify candidate envelope; result is evidence only, not authority."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if not isinstance(envelope, dict) or set(envelope) != {"key_id", "grant", "signature"}:
        raise ValueError("Invalid signed envelope")
    key_id = envelope["key_id"]
    if not isinstance(key_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key_id):
        raise ValueError("Invalid key identifier")
    if not isinstance(trusted_keys, dict) or key_id not in trusted_keys:
        raise ValueError("Untrusted signing key")
    key = trusted_keys[key_id]
    if not isinstance(key, bytes) or len(key) != 32:
        raise ValueError("Invalid trusted public key")
    signature = envelope["signature"]
    if not isinstance(signature, str) or len(signature) != 88:
        raise ValueError("Invalid signature encoding")
    try:
        raw = base64.b64decode(signature, validate=True)
        if len(raw) != 64 or base64.b64encode(raw).decode("ascii") != signature:
            raise ValueError("Invalid signature encoding")
        Ed25519PublicKey.from_public_bytes(key).verify(raw, canonical(envelope["grant"]))
    except (InvalidSignature, binascii.Error):
        raise ValueError("Invalid grant signature") from None
    # Reconstruct the expected request to reject arbitrary extra identities.
    if not isinstance(expected, dict):
        raise ValueError("Invalid expected scope")
    try:
        rebuilt = contract.request(expected["site"], expected["customer"],
            expected["company_scope"], expected["server_customer"],
            expected["feature"], expected["action"], expected["operation"], expected["nonce"])
    except KeyError:
        raise ValueError("Missing expected scope") from None
    if rebuilt != expected:
        raise ValueError("Invalid expected scope")
    result = contract.validate_candidate_grant(rebuilt, envelope["grant"], now, signature_verified=True)
    if type(minimum_revocation_epoch) is not int or minimum_revocation_epoch < 0:
        raise ValueError("Current revocation epoch required")
    if result["revocation_epoch"] < minimum_revocation_epoch:
        raise ValueError("Stale revocation epoch")
    return {**result, "signature_verified": True, "runtime_authorization": False,
            "contract_approved": False}
