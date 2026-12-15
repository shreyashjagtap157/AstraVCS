import sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reference"))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from astra_repository import AstraRepository
from astra_assurance import sign_attestation, key_id
from astra_trust_store import TrustStore, TrustStoreError


def _pub_hex(priv):
    raw = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return raw.hex()


class TrustStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = AstraRepository.init(Path(self.tmp.name) / "r")
        self.ts = TrustStore(self.repo)
        self.key = Ed25519PrivateKey.generate()
        self.kid = self.ts.add_key(_pub_hex(self.key), now=100)
        self.att = sign_attestation(self.key, "ab" * 32, b"\x05review", b"payload")

    def tearDown(self):
        self.tmp.cleanup()

    def test_active_key_verifies_and_survives_reopen(self):
        self.assertTrue(self.ts.verify(self.att))
        self.assertTrue(TrustStore(self.repo).verify(self.att))

    def test_retired_key_still_verifies_old_attestations(self):
        self.ts.retire(self.kid, now=200)
        self.assertEqual(self.ts.status(self.kid), "retired")
        self.assertTrue(self.ts.verify(self.att))

    def test_compromised_revocation_rejects_everything_regardless_of_time(self):
        self.ts.revoke(self.kid, "compromised", revoked_at=500)
        self.assertFalse(self.ts.verify(self.att, attestation_time=1))
        self.assertFalse(self.ts.verify(self.att, attestation_time=10_000))
        self.assertFalse(self.ts.verify(self.att))

    def test_retired_mode_revocation_is_time_bounded(self):
        self.ts.revoke(self.kid, "retired", revoked_at=500)
        self.assertTrue(self.ts.verify(self.att, attestation_time=499))
        self.assertFalse(self.ts.verify(self.att, attestation_time=500))
        self.assertFalse(self.ts.verify(self.att, attestation_time=900))

    def test_retired_mode_rejects_attestations_without_a_time(self):
        self.ts.revoke(self.kid, "retired", revoked_at=500)
        self.assertFalse(self.ts.verify(self.att))

    def test_unknown_key_is_not_trusted(self):
        other = Ed25519PrivateKey.generate()
        self.assertFalse(self.ts.verify(sign_attestation(other, "cd" * 32, b"p", b"x")))

    def test_public_key_format_is_enforced(self):
        for bad in ("ab" * 31, "ab" * 33, "AB" * 32, "zz" * 32, ""):
            with self.assertRaises(TrustStoreError, msg=bad):
                self.ts.add_key(bad)

    def test_lifecycle_transitions_are_enforced(self):
        with self.assertRaises(TrustStoreError):
            self.ts.add_key(_pub_hex(self.key))
        self.ts.revoke(self.kid, "compromised")
        with self.assertRaises(TrustStoreError):
            self.ts.retire(self.kid)
        with self.assertRaises(TrustStoreError):
            self.ts.revoke(self.kid, "compromised")
        with self.assertRaises(TrustStoreError):
            self.ts.revoke(self.kid, "bogus")

    def test_corrupt_trust_store_fails_closed(self):
        self.ts.path.write_text("{not json")
        self.assertFalse(self.ts.verify(self.att))
        with self.assertRaises(TrustStoreError):
            self.ts.status(self.kid)


class SignatureMalleabilityTests(unittest.TestCase):
    """RFC 8032 malleability: S and S+L encode the same scalar; only canonical S may verify."""

    L = 2**252 + 27742317777372353535851937790883648493

    def test_non_canonical_s_is_rejected(self):
        from cryptography.exceptions import InvalidSignature
        key = Ed25519PrivateKey.generate()
        msg = b"message"
        sig = key.sign(msg)
        r, s = sig[:32], int.from_bytes(sig[32:], "little")
        malleated_s = s + self.L
        self.assertLess(malleated_s, 2**256)
        malleated = r + malleated_s.to_bytes(32, "little")
        with self.assertRaises(InvalidSignature):
            key.public_key().verify(malleated, msg)
        key.public_key().verify(sig, msg)


if __name__ == "__main__":
    unittest.main()
