import io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reference"))
from astra_server import AstraServer
from astra_security import Principal, Grant
from astra_local import LocalWorkspace
from astra_repository import AstraRepository
from astra_portable_bundle import create_portable_bundle, apply_portable_bundle, PortableBundleError
from astra_http_sync import HTTPSyncClient, HTTPSyncError
import astra_remote as R


def _rewrite_zip(src, dst, mutate):
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_STORED) as zout:
        for name in zin.namelist():
            data = zin.read(name)
            out = mutate(name, data)
            if out is None:
                continue
            zout.writestr(*out)
    return dst


class RemoteAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.server = AstraServer(str(self.base / "root"))
        self.server.registry.create("remote")
        self.remote = self.server.registry.open("remote")
        rw = LocalWorkspace(self.remote)
        (self.remote.worktree / "x").write_text("one")
        rw.commit(b"one")
        self.admin = self.server.tokens.issue(Principal("admin", "human"), [Grant("*", "*")], None)
        host, port = self.server.serve()
        self.url = f"http://{host}:{port}"
        self.saved = os.environ.pop(R.TOKEN_ENV, None)

    def tearDown(self):
        self.server.close()
        if self.saved is not None:
            os.environ[R.TOKEN_ENV] = self.saved
        self.tmp.cleanup()

    def _local_bundle(self):
        local = AstraRepository.init(self.base / "src")
        (local.worktree / "f").write_text("payload")
        LocalWorkspace(local).commit(b"local")
        path = str(self.base / "good.astra")
        create_portable_bundle(local, path)
        return path

    def test_wrong_and_missing_tokens_are_rejected(self):
        dest = AstraRepository.init(self.base / "d1")
        with self.assertRaises(HTTPSyncError):
            HTTPSyncClient(self.url, "not-a-real-token").list_refs("remote")
        with self.assertRaises(HTTPSyncError):
            HTTPSyncClient(self.url, "").list_refs("remote")
        self.assertIsNotNone(self.admin)

    def test_read_only_token_cannot_push(self):
        ro = self.server.tokens.issue(Principal("reader", "service"), [Grant("repo.read", "remote")], None)
        client = HTTPSyncClient(self.url, ro)
        local = AstraRepository.init(self.base / "push-src")
        (local.worktree / "f").write_text("x")
        LocalWorkspace(local).commit(b"x")
        with self.assertRaises(HTTPSyncError):
            client.push_bundle("remote", local)
        refs_before = dict(self.remote.current_view().refs)
        with self.assertRaises(HTTPSyncError):
            client.update_ref("remote", b"refs/heads/main", "00" * 32, expected_old=None)
        self.assertEqual(dict(self.remote.current_view().refs), refs_before)

    def test_tampered_semantic_object_is_rejected(self):
        path = self._local_bundle()
        def mutate(name, data):
            if name.startswith("semantic/"):
                return (name, data[:-1] + bytes([data[-1] ^ 1]))
            return (name, data)
        bad = _rewrite_zip(path, str(self.base / "tampered.astra"), mutate)
        target = AstraRepository.init(self.base / "t1")
        with self.assertRaises(Exception):
            apply_portable_bundle(target, bad, publish_refs=False)

    def test_zip_path_traversal_entries_are_rejected(self):
        path = self._local_bundle()
        evil = self.base / "evil.astra"
        with zipfile.ZipFile(path) as zin, zipfile.ZipFile(evil, "w", zipfile.ZIP_STORED) as zout:
            for name in zin.namelist():
                zout.writestr(name, zin.read(name))
            zout.writestr("../../escaped.txt", b"owned")
        target = AstraRepository.init(self.base / "t2")
        with self.assertRaises(Exception):
            apply_portable_bundle(target, str(evil), publish_refs=False)
        self.assertFalse((self.base / "escaped.txt").exists())

    def test_truncated_bundle_is_rejected_without_publishing_refs(self):
        path = self._local_bundle()
        data = Path(path).read_bytes()
        trunc = self.base / "trunc.astra"
        trunc.write_bytes(data[: len(data) // 2])
        target = AstraRepository.init(self.base / "t3")
        before = dict(target.current_view().refs)
        with self.assertRaises(Exception):
            apply_portable_bundle(target, str(trunc), publish_refs=False)
        self.assertEqual(dict(target.current_view().refs), before)


if __name__ == "__main__":
    unittest.main()
