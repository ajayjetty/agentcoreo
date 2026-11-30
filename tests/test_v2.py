import base64
import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest import mock

from .rest import RestCase
from agentcoreo.convert import ConvertError, to_text
from agentcoreo.store import Store
from agentcoreo.tools import ToolError
from agentcoreo.tools import web


class MemoryTest(unittest.TestCase):
    def test_forget_keeps_the_row(self):
        s = Store(":memory:")
        f = s.remember("user", "city", value_text="Austin")
        self.assertTrue(s.forget(f["id"]))
        self.assertFalse(s.forget(f["id"]))
        self.assertEqual(s.recall(), [])
        self.assertEqual(len(s.fact_history()), 1)

    def test_v1_database_opens_with_its_facts(self):
        path = os.path.join(tempfile.mkdtemp(), "v1.sqlite3")
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE facts (id TEXT PRIMARY KEY, entity TEXT NOT NULL, attribute TEXT NOT NULL, value_text TEXT,"
                   " value_number REAL, unit TEXT, source_conversation_id TEXT, created_at REAL NOT NULL, replaced_by TEXT)")
        db.execute("INSERT INTO facts VALUES ('a', 'user', 'city', 'Austin', NULL, NULL, NULL, 1, NULL)")
        db.commit()
        db.close()
        s = Store(path)
        self.assertEqual(s.recall()[0]["value_text"], "Austin")
        s.remember("user", "city", value_text="Reno")
        self.assertEqual(len(s.fact_history()), 2)


class WebTest(unittest.TestCase):
    def test_private_addresses_refused(self):
        for url in ("http://127.0.0.1:1/", "http://localhost:1/", "http://10.0.0.1/", "http://[::1]:1/",
                    "http://169.254.169.254/", "http://[::ffff:127.0.0.1]/", "https://127.0.0.1:1/"):
            with self.assertRaises(ToolError) as e:
                web._get(url)
            self.assertIn("private network", str(e.exception))

    def test_redirect_to_private_refused(self):
        real = web.public_address
        import http.server, threading
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.1:9/")
                self.end_headers()
            def log_message(self, *a): pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with mock.patch.object(web, "public_address", lambda h, p: "127.0.0.1" if h == "pub.example" else real(h, p)):
            with self.assertRaises(ToolError) as e:
                web._get("http://pub.example:%d/" % srv.server_address[1])
        srv.shutdown(); srv.server_close()
        self.assertIn("private network", str(e.exception))


class ConvertTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("textutil"), "macOS only")
    def test_word_file(self):
        docx = subprocess.run(["textutil", "-convert", "docx", "-stdin", "-stdout", "-format", "txt"],
                              input=b"pelican terms", capture_output=True).stdout
        self.assertIn("pelican terms", to_text("a.docx", docx))

    def test_binary_refused(self):
        with self.assertRaises(ConvertError):
            to_text("a.pdf", b"\xff\xfe\x00")


class V2ServerTest(RestCase):
    def test_document_upload_forget_and_tasks(self):
        b = base64.b64encode("caf\u00e9".encode()).decode()
        self.assertEqual(self.req("POST", "/api/documents", {"name": "a.txt", "base64": b})[0], 201)
        self.assertEqual(self.req("POST", "/api/documents", {"name": "a.pdf", "base64": "//8="})[0], 400)
        f = self.app.store.remember("user", "city", value_text="Austin")
        self.assertEqual(self.req("POST", "/api/facts/%s/forget" % f["id"], {})[0], 200)
        self.assertEqual(self.req("POST", "/api/tasks", {"title": "x"})[0], 400)
        _, t = self.req("POST", "/api/tasks", {"title": "x", "prompt": "y"})
        self.assertEqual(len(self.req("GET", "/api/tasks")[1]), 1)
        self.assertEqual(self.req("POST", "/api/tasks/%s/close" % t["id"], {})[0], 200)
        self.assertEqual(self.req("GET", "/api/tasks")[1], [])
        self.assertEqual(self.app.store._db.execute("SELECT COUNT(*) FROM saved_tasks").fetchone()[0], 1)
