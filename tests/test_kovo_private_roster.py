import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from scripts import kovo_team_roster_public_verify as verifier


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class PrivateRoster(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root,
                                           text=True).strip()
        self.enterContext(patch.dict(os.environ, GITHUB_REPOSITORY=verifier.REPO,
                                     GITHUB_REF="refs/heads/main", GH_TOKEN="test",
                                     KVL_ROSTER_VERIFY_MODE="private"))
        self.private = True
        self.heads = [self.sha, self.sha]
        self.bad = None
        self.site = 200
        self.raw = 404

    def remote(self, url, token=None):
        prefix = "https://api.github.com/repos/" + verifier.REPO
        if not url.startswith(prefix):
            self.assertIsNone(token)
            self.assertTrue(url.startswith(verifier.SITE + "/"))
            return (self.site if url.endswith("/") else self.raw), b""
        self.assertEqual(token, "test")
        path = url[len(prefix):]
        if not path:
            data = dict(private=self.private, full_name=verifier.REPO, default_branch="main")
        elif path == "/git/ref/heads/main":
            data = dict(object=dict(sha=self.heads.pop(0)))
        else:
            self.assertTrue(path.startswith("/contents/") and path.endswith("?ref=" + self.sha))
            name = path[10:].split("?")[0]
            body = (self.root / name).read_bytes()
            if self.bad and self.bad in name:
                body += b" "
            data = dict(type="file", path=name, encoding="base64",
                        content=base64.encodebytes(body).decode())
        return 200, json.dumps(data).encode()

    def run_check(self):
        with patch.object(verifier, "read_url", self.remote):
            return verifier.verify_mode(self.root, self.sha)

    def test_private(self):
        self.assertEqual(self.run_check()["status"], "PRIVATE_SOURCE_VERIFIED")
        self.assertEqual(self.heads, [])

    def test_stale_or_racing(self):
        for heads in [["stale"], [self.sha, "moved"]]:
            self.heads = heads
            with self.assertRaisesRegex(RuntimeError, "PRIVATE_MAIN"):
                self.run_check()

    def test_public_source(self):
        self.private = False
        with self.assertRaisesRegex(RuntimeError, "PRIVATE_MAIN"):
            self.run_check()

    def test_bytes(self):
        for self.bad in ["index.json", "league-men-", "league-women-"]:
            self.heads = [self.sha]
            with self.assertRaisesRegex(RuntimeError, "CONTENT_MISMATCH"):
                self.run_check()

    def test_access(self):
        for self.site, self.raw in [(503, 404), (200, 200), (200, 302), (200, 403), (200, 500)]:
            self.heads = [self.sha]
            with self.assertRaisesRegex(RuntimeError, "SITE_UNAVAILABLE|REMOVAL_UNVERIFIED"):
                self.run_check()

    def test_context(self):
        for key, value in [("KVL_ROSTER_VERIFY_MODE", "typo"), ("GH_TOKEN", ""),
                           ("GITHUB_REPOSITORY", "other/repo"), ("GITHUB_REF", "refs/heads/dev")]:
            with patch.dict(os.environ, {key: value}), self.assertRaises(RuntimeError):
                self.run_check()

    def test_real_http(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        (folder / "index.html").write_text("Home")
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=folder)))
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        site = "http://127.0.0.1:" + str(server.server_port)
        with patch.object(verifier, "api", lambda path: json.loads(self.remote(
                "https://api.github.com/repos/" + verifier.REPO + path, "test")[1])):
            result = verifier.verify_private(self.root, self.sha, site)
            with self.assertRaisesRegex(RuntimeError, "PUBLIC_READBACK_FAILED"):
                verifier.verify(self.root, self.sha, site, attempts=1)
            for name in result["verified_files"]:
                (folder / name).parent.mkdir(parents=True)
                (folder / name).write_bytes((self.root / name).read_bytes())
            self.heads = [self.sha]
            with self.assertRaisesRegex(RuntimeError, "REMOVAL_UNVERIFIED"):
                verifier.verify_private(self.root, self.sha, site)
            self.assertEqual(verifier.verify(self.root, self.sha, site, attempts=1)["status"],
                             "DEPLOYED_VERIFIED")
