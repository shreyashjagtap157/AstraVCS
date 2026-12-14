import os, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reference"))
from astra_security import Principal, Grant
from astra_server import AstraServer
from astra_local import LocalWorkspace
from astra_repository import AstraRepository
from astra_http_sync import HTTPSyncClient, HTTPSyncError
import astra_remote as R


def _ref(repo, name):
    return dict(repo.current_view().refs).get(name)


class RemotePorcelainTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.server = AstraServer(self._td.name)
        self.server.registry.create("remote")
        self.remote = self.server.registry.open("remote")
        rw = LocalWorkspace(self.remote)
        (self.remote.worktree / "x").write_text("one")
        self.c1 = rw.commit(b"one").revision_id
        rw.create_branch(b"main", self.c1) if _ref(self.remote, b"refs/heads/main") is None else None
        self.token = self.server.tokens.issue(Principal("sync", "service"), [Grant("*", "*")], None)
        host, port = self.server.serve()
        self.url = f"http://{host}:{port}"
        self._saved_env = os.environ.pop(R.TOKEN_ENV, None)
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.server.close()
        self.tmp.cleanup()
        self._td.cleanup()
        if self._saved_env is not None:
            os.environ[R.TOKEN_ENV] = self._saved_env

    def dest(self, name):
        return Path(self.tmp.name) / name

    def test_clone_fetch_push_pull_roundtrip(self):
        r = R.clone(self.url, "remote", self.dest("a"), self.token)
        self.assertEqual(r["status"], "cloned")
        a = AstraRepository(self.dest("a"))
        self.assertEqual((a.worktree / "x").read_text(), "one")
        b_status = R.clone(self.url, "remote", self.dest("b"), self.token)
        self.assertEqual(b_status["status"], "cloned")

        # a commits and pushes a fast-forward change.
        (a.worktree / "x").write_text("two")
        c2 = LocalWorkspace(a).commit(b"two").revision_id
        pushed = R.push(a, "origin", b"main", self.token)
        self.assertEqual(pushed["status"], "updated")
        self.assertEqual(_ref(self.remote, b"refs/heads/main"), c2)

        # b was cloned before the push; pull fast-forwards it.
        b = AstraRepository(self.dest("b"))
        pulled = R.pull(b, "origin", self.token)
        self.assertEqual(pulled["status"], "fast-forwarded")
        self.assertEqual((b.worktree / "x").read_text(), "two")
        self.assertEqual(R.pull(b, "origin", self.token)["status"], "up-to-date")

    def test_non_fast_forward_refused_then_forced(self):
        R.clone(self.url, "remote", self.dest("a"), self.token)
        R.clone(self.url, "remote", self.dest("c"), self.token)
        a = AstraRepository(self.dest("a"))
        c = AstraRepository(self.dest("c"))
        (a.worktree / "x").write_text("a-side"); LocalWorkspace(a).commit(b"a")
        R.push(a, "origin", b"main", self.token)
        (c.worktree / "x").write_text("c-side"); c_oid = LocalWorkspace(c).commit(b"c").revision_id
        with self.assertRaises(R.RemoteError):
            R.push(c, "origin", b"main", self.token)
        self.assertNotEqual(_ref(self.remote, b"refs/heads/main"), c_oid)
        forced = R.push(c, "origin", b"main", self.token, force=True)
        self.assertEqual(forced["status"], "updated")
        self.assertEqual(_ref(self.remote, b"refs/heads/main"), c_oid)

    def test_divergent_pull_is_refused_and_leaves_branch_untouched(self):
        R.clone(self.url, "remote", self.dest("a"), self.token)
        a = AstraRepository(self.dest("a"))
        (a.worktree / "x").write_text("local"); local_oid = LocalWorkspace(a).commit(b"local").revision_id
        (self.remote.worktree / "x").write_text("remote-moved"); LocalWorkspace(self.remote).commit(b"remote")
        with self.assertRaises(R.RemoteError):
            R.pull(a, "origin", self.token)
        self.assertEqual(dict(LocalWorkspace(a).list_branches())[b"main"], local_oid)

    def test_stale_compare_and_swap_is_rejected(self):
        client = HTTPSyncClient(self.url, self.token)
        with self.assertRaises(HTTPSyncError):
            client.update_ref("remote", b"refs/heads/main", self.c1, expected_old="00" * 32)

    def test_token_required_and_never_persisted(self):
        R.add_remote(AstraRepository.init(self.dest("r")), "origin", self.url, "remote")
        repo = AstraRepository(self.dest("r"))
        with self.assertRaises(R.RemoteError):
            R.fetch(repo, "origin")
        R.fetch(repo, "origin", self.token)
        self.assertNotIn(self.token, (repo.meta / "remotes.json").read_text())

    def test_remote_config_validation(self):
        repo = AstraRepository.init(self.dest("cfg"))
        with self.assertRaises(R.RemoteError):
            R.add_remote(repo, "bad name", self.url, "remote")
        with self.assertRaises(R.RemoteError):
            R.add_remote(repo, "origin", "ftp://x", "remote")
        R.add_remote(repo, "origin", self.url, "remote")
        with self.assertRaises(R.RemoteError):
            R.add_remote(repo, "origin", self.url, "remote")
        R.remove_remote(repo, "origin")
        self.assertEqual(R.load_remotes(repo), {})


if __name__ == "__main__":
    unittest.main()
