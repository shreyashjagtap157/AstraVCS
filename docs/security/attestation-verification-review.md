# Attestation signature verification: review record

Scope: `verify_ed25519_signature` in `crates/astra-model/src/semantic_codec.rs`, `verify_attestation` and `TrustStore.verify` in the Python reference.

This is a record of the checks made against the code. It is not an independent cryptographic audit. The attestation design owner still needs to review it.

## What was checked

| Property | Result | Evidence |
|---|---|---|
| Signature is over canonical signing bytes | Yes | Rust and Python both build the same message from predicate, subject, signer and payload. |
| Signature length is exactly 64 bytes | Yes | Rust rejects any other length before verification. |
| Key length is exactly 32 bytes | Yes | Rust `VerifyingKey::from_bytes` and Python `Ed25519PublicKey` both enforce it. |
| Non-canonical scalar (S + L) is rejected | Yes | `test_trust_store.py::SignatureMalleabilityTests` (Python). |
| Small-order public keys are rejected | Yes | Rust uses `verify_strict` since this review; `ed25519_rejects_small_order_public_key` (Rust). |
| Corrupted signature is rejected | Yes | `ed25519_signature_verification`, `test_trust_store.py`. |
| Wrong message is rejected | Yes | Same tests. |
| Key ID must match the key | Yes | Python `verify_attestation` compares `key_id(public)` to the attestation signer. |
| Verification fails closed on a corrupt trust store | Yes | `test_corrupt_trust_store_fails_closed`. |

## Change made by this review

Rust verification changed from `verify` to `verify_strict`. `verify_strict` additionally rejects small-order public keys, which `verify` accepts. This tightens the check and cannot reject a signature a legitimate key produced.

## Not covered

- Constant-time behaviour of the underlying library is assumed, not measured.
- Timing side-channels in key handling are out of scope here.
- Key storage on disk (permissions, backups) is covered by ADR 0006, not by this review.
- Rust trust-store parity: revocation is implemented only in Python (ADR 0007).

## Recommendation

Have the attestation design owner read this record and the two functions named above before any release that relies on attestations for trust decisions.
