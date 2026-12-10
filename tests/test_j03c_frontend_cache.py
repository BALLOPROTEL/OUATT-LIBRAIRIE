"""Regression: switching prototype versions must never reuse stale login JS."""
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen

from test_poc import poc


class FrontendCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.temp.name) / "poc.db"
        cls.server = poc.PocHTTPServer(("127.0.0.1", 0), cls.db, "StrongDemoPassword123!")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.temp.cleanup()

    def get(self, path):
        with urlopen(f"http://127.0.0.1:{self.server.server_port}{path}", timeout=10) as response:
            return response.status, response.headers, response.read().decode("utf-8", errors="replace")

    def test_all_frontend_resources_are_no_store(self):
        for path in ("/", "/index.html", "/app.js", "/style.css"):
            with self.subTest(path=path):
                code, headers, _ = self.get(path)
                self.assertEqual(code, 200)
                self.assertEqual(headers["Cache-Control"], "no-store")

    def test_j03c_html_loads_correct_versioned_login_script(self):
        _, _, html = self.get("/")
        _, _, js = self.get("/app.js?v=j03c-0.4.1")
        self.assertIn("J03-C", html)
        self.assertIn('src="/app.js?v=j03c-0.4.1"', html)
        self.assertIn("api('auth/login','POST'", js)
        self.assertNotIn("api('login','POST'", js)


if __name__ == "__main__":
    unittest.main()
