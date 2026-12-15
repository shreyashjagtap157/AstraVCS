"""Repository trust store for attestation signing keys (ADR 0007).

Authority: repository-local. Whoever can write `.astra/trust/keys.json` can
change trust. Timestamps come from the operator's clock and are not
authenticated; the conservative revocation mode does not depend on them.

Revocation modes:
- "compromised": every attestation from the key is rejected.
- "retired": attestations recorded at or after `revoked_at` are rejected.
  An attestation with no recorded time is rejected, because it cannot be
  shown to predate the revocation.

Retired keys (rotation) keep verifying attestations they produced.
"""
from __future__ import annotations

import json
import re
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from astra_assurance import Attestation, key_id, verify_attestation
from astra_repository import _atomic_replace

REVOKE_MODES = frozenset({"compromised", "retired"})
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class TrustStoreError(RuntimeError):
    pass


class TrustStore:
    def __init__(self, repo):
        self.repo = repo
        self.path = repo.meta / "trust" / "keys.json"

    # -- persistence -------------------------------------------------------
    def _load(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text())
        except Exception as exc:
            raise TrustStoreError("corrupt trust store") from exc
        if not isinstance(data, dict):
            raise TrustStoreError("corrupt trust store")
        return data

    def _save(self, data: dict) -> None:
        self.repo._mkdir_durable(self.path.parent)
        _atomic_replace(self.repo, self.path, (json.dumps(data, sort_keys=True, indent=2) + "\n").encode())

    # -- lifecycle ---------------------------------------------------------
    def add_key(self, public_key_hex: str, *, now: int | None = None) -> str:
        if not _HEX64.match(public_key_hex or ""):
            raise TrustStoreError("public key must be 64 lowercase hex characters")
        public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        kid = key_id(public)
        data = self._load()
        if kid in data:
            raise TrustStoreError(f"key already present: {kid}")
        data[kid] = {"public_key": public_key_hex, "status": "active",
                     "added_at": int(time.time() if now is None else now)}
        self._save(data)
        return kid

    def retire(self, kid: str, *, now: int | None = None) -> None:
        data = self._load()
        entry = self._entry(data, kid)
        if entry["status"] != "active":
            raise TrustStoreError(f"only active keys can be retired (status is {entry['status']})")
        entry["status"] = "retired"
        entry["retired_at"] = int(time.time() if now is None else now)
        self._save(data)

    def revoke(self, kid: str, mode: str, *, revoked_at: int | None = None, now: int | None = None) -> None:
        if mode not in REVOKE_MODES:
            raise TrustStoreError(f"unknown revocation mode: {mode}")
        data = self._load()
        entry = self._entry(data, kid)
        if entry["status"] == "revoked":
            raise TrustStoreError("key is already revoked")
        entry["status"] = "revoked"
        entry["revoke_mode"] = mode
        entry["revoked_at"] = int(time.time() if now is None else now) if revoked_at is None else int(revoked_at)
        self._save(data)

    def status(self, kid: str) -> str:
        return self._entry(self._load(), kid)["status"]

    @staticmethod
    def _entry(data: dict, kid: str) -> dict:
        if kid not in data:
            raise TrustStoreError(f"unknown key: {kid}")
        return data[kid]

    # -- verification ------------------------------------------------------
    def trusted_key(self, kid: str, *, attestation_time: int | None = None) -> Ed25519PublicKey:
        entry = self._entry(self._load(), kid)
        if entry["status"] == "revoked":
            if entry.get("revoke_mode") == "compromised":
                raise TrustStoreError("key is revoked as compromised")
            if attestation_time is None or int(attestation_time) >= int(entry["revoked_at"]):
                raise TrustStoreError("attestation is not provably before key revocation")
        return Ed25519PublicKey.from_public_bytes(bytes.fromhex(entry["public_key"]))

    def verify(self, att: Attestation, *, attestation_time: int | None = None) -> bool:
        try:
            public = self.trusted_key(att.signer_key_id, attestation_time=attestation_time)
        except TrustStoreError:
            return False
        return verify_attestation(att, public)
