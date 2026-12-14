import contextlib, io, os, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reference"))
from astra_server import AstraServer
from astra_security import Principal, Grant
from astra_http_sync import HTTPSyncClient, HTTPSyncError
import astra_cli


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        rc = astra_cli.main(argv)
    return rc, out.getvalue().strip()


class CliDogfoodTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        self.saved_token = os.environ.pop("ASTRA_TOKEN", None)
        self.server = AstraServer(str(Path(self.tmp.name) / "root"))
        self.server.registry.create("astravcs")
        self.token = self.server.tokens.issue(Principal("admin", "human"), [Grant("*", "*")], None)
        host, port = self.server.serve()
        self.url = f"http://{host}:{port}"
        os.environ["ASTRA_TOKEN"] = self.token

    def tearDown(self):
        os.chdir(self.cwd)
        self.server.close()
        if self.saved_token is None:
            os.environ.pop("ASTRA_TOKEN", None)
        else:
            os.environ["ASTRA_TOKEN"] = self.saved_token
        self.tmp.cleanup()

    def test_transport_failure_is_not_reported_as_invalid_descriptor(self):
        import socket
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        with self.assertRaises(HTTPSyncError) as ctx:
            HTTPSyncClient(f"http://127.0.0.1:{port}", self.token).capabilities()
        self.assertNotIn("invalid server compatibility descriptor", str(ctx.exception))

    def test_cli_conflict_resolve_continue_push_workflow(self):
        base = Path(self.tmp.name)
        a, b = base / "a", base / "b"
        self.assertEqual(run(["clone", self.url, "astravcs", str(a)])[0], 0)
        os.chdir(a); (a / "doc.txt").write_text("base\n")
        self.assertEqual(run(["commit", "-m", "base"])[0], 0)
        self.assertEqual(run(["push", "origin", "main"])[0], 0)
        self.assertEqual(run(["clone", self.url, "astravcs", str(b)])[0], 0)

        os.chdir(a); (a / "doc.txt").write_text("from A\n"); run(["commit", "-m", "A"]); run(["push", "origin", "main"])
        os.chdir(b); (b / "doc.txt").write_text("from B\n"); run(["commit", "-m", "B"])
        rc, out = run(["pull", "origin"])
        self.assertEqual(rc, 0)
        self.assertIn("pull conflicted", out)
        conflict = [line.split()[1] for line in out.splitlines() if line.startswith("conflict ")][0]
        self.assertIn("unresolved " + conflict, run(["merge", "--status"])[1])
        merged = base / "merged.txt"; merged.write_text("from A\nfrom B\n")
        self.assertEqual(run(["resolve", conflict, "doc.txt", str(merged)])[0], 0)
        self.assertEqual(run(["merge", "--continue"])[0], 0)
        self.assertEqual(run(["push", "origin", "main"])[0], 0)
        self.assertEqual(run(["merge", "--status"])[1], "no merge in progress")

        c = base / "c"
        self.assertEqual(run(["clone", self.url, "astravcs", str(c)])[0], 0)
        self.assertEqual((c / "doc.txt").read_text(), "from A\nfrom B\n")


if __name__ == "__main__":
    unittest.main()
