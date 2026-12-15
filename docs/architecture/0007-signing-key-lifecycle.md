# ADR 0007: Signing-key lifecycle (storage, rotation, revocation)

## Status

Accepted for the Python reference implementation. Decisions below are recorded as made. Rust trust-store parity is not implemented.

## Context

ADR 0006 (authz design) stores the operator key as `.astra/operator-key.pem` and defers rotation and revocation to post-1.0. The requirement inventory grades signing-key storage, rotation, and revocation as C (partial). Attestations are signed with Ed25519 over canonical bytes, and verifiers trust a key only because the caller supplies it. Nothing records which keys are trusted, when they were retired, or which keys have been revoked.

Two constraints shape the design:

1. Attestations are immutable, content-addressed objects. Rotating or revoking a key must not change any existing object identity or rewrite history.
2. Revocation therefore has to be applied at verification time, through a trust policy, not by editing stored objects.

## Proposal

1. **Trust store.** A repository-local trust file, `.astra/trust/keys.json`, listing each trusted key with:
   - `key_id` (the existing signer key ID),
   - `public_key` (32-byte Ed25519 public key, hex),
   - `status`: `active`, `retired`, or `revoked`,
   - `valid_from` and `revoked_at` (optional timestamps).
2. **Verification rule.** An attestation verifies only if its signer key is in the trust store and the key was not revoked before the attestation's recorded time. Attestations from `retired` keys verify but are reported as retired.
3. **Rotation.** Add a new key as `active`, sign new work with it, and mark the old key `retired`. Retired keys keep verifying old attestations, so history stays valid.
4. **Revocation.** Mark a key `revoked` with `revoked_at`. Attestations signed after `revoked_at` fail verification. Attestations before it remain valid unless the policy says otherwise (see decision 1).
5. **Storage.** Keep the private key file as ADR 0006 describes (permissions checked on load). The trust store holds only public keys and status; it is safe to commit or replicate.
6. **Audit.** Every trust-store change is appended to the repository operation log so that changes are traceable.

## Decisions (recorded)

The owner asked for the recommended choice on each item, so these are recorded as decided.

1. **Revocation semantics (decided: both modes).** Decided: `compromised` rejects every attestation from the key; `retired` rejects attestations recorded at or after `revoked_at`. Question as originally posed:
   - (a) only attestations signed after `revoked_at` (time-bounded; history is preserved), or
   - (b) all attestations from that key (conservative; a compromised key casts doubt on everything it signed)?
   I recommend (b) for compromise and (a) for routine retirement, but this is a policy choice.
2. **Trust-store authority (decided: repository-local).** Decided: option (a). Question as originally posed:
   - (a) repository-local, changed by whoever has write access, or
   - (b) governed by the hosted server, with changes requiring a server-side permission?
3. **Timestamp source (decided: operator clock, unauthenticated).** Decided: the operator's clock. These times are not authenticated. The `compromised` mode does not depend on them, and `retired` mode fails closed when an attestation has no recorded time.
4. **Key storage default (decided: keep the PEM file).** Decided: ADR 0006 Option A is unchanged.

## Consequences

- Rotation and revocation become verifiable, and they do not rewrite history.
- The trust store becomes a new trusted input and needs its own integrity check, which `fsck` would need to cover.
- Hosted deployments inherit the same rules, but the trust store's authority (decision 2) determines who can revoke.

## Out of scope

- Hardware-backed keys, key escrow, and HSM integration.
- Transparency logs for key events.
