import os, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reference"))
from astra_http_sync import HTTPSyncClient, HTTPSyncError, require_secure_transport, INSECURE_OVERRIDE_ENV
from astra_repository import AstraRepository
import astra_remote as R


class TransportPolicyTests(unittest.TestCase):
    def setUp(self):
        self.saved = os.environ.pop(INSECURE_OVERRIDE_ENV, None)

    def tearDown(self):
        os.environ.pop(INSECURE_OVERRIDE_ENV, None)
        if self.saved is not None:
            os.environ[INSECURE_OVERRIDE_ENV] = self.saved

    def test_https_is_accepted(self):
        require_secure_transport("https://sync.example.com")
        HTTPSyncClient("https://sync.example.com", "t")

    def test_plain_http_on_loopback_is_accepted(self):
        for host in ("http://127.0.0.1:8080", "http://localhost:8080", "http://[::1]:8080"):
            require_secure_transport(host)

    def test_plain_http_to_a_network_host_is_refused(self):
        for url in ("http://192.0.2.2:8080", "http://sync.example.com"):
            with self.assertRaises(HTTPSyncError, msg=url):
                HTTPSyncClient(url, "t")

    def test_operator_override_allows_plain_http_on_a_trusted_network(self):
        os.environ[INSECURE_OVERRIDE_ENV] = "1"
        HTTPSyncClient("http://192.0.2.2:8080", "t")

    def test_override_must_be_exactly_one(self):
        os.environ[INSECURE_OVERRIDE_ENV] = "true"
        with self.assertRaises(HTTPSyncError):
            require_secure_transport("http://192.0.2.2:8080")

    def test_non_http_schemes_are_refused(self):
        for url in ("ftp://sync.example.com", "file:///tmp/x", "sync.example.com"):
            with self.assertRaises(HTTPSyncError, msg=url):
                require_secure_transport(url)

    def test_remote_configuration_refuses_plain_http_to_network_hosts(self):
        repo = AstraRepository.init(Path(tempfile.mkdtemp()) / "r")
        with self.assertRaises(R.RemoteError):
            R.add_remote(repo, "origin", "http://192.0.2.2:8080", "demo")
        R.add_remote(repo, "origin", "https://sync.example.com", "demo")
        self.assertEqual(R.get_remote(repo, "origin")["url"], "https://sync.example.com")


if __name__ == "__main__":
    unittest.main()
