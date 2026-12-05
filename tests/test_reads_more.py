"""V9: PDF files with the reader built into macOS, and a document search that gives the closest passages."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agentcoreo import convert
from agentcoreo.store import Store
from agentcoreo.tools import ToolContext, ToolError, tool_map

from .rest import RestCase


def pdf(*pages):
    objects, kids = ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"], []
    for text in pages:
        stream = "BT /F1 18 Tf 72 700 Td (%s) Tj ET" % text if text else ""
        objects.append("<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        objects.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> >> >>" % len(objects))
        kids.append("%d 0 R" % len(objects))
    objects[1] = "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(kids), len(kids))
    out, at = b"%PDF-1.4\n", []
    for i, o in enumerate(objects, 1):
        at.append(len(out))
        out += ("%d 0 obj\n%s\nendobj\n" % (i, o)).encode()
    table = b"".join(b"%010d 00000 n \n" % a for a in at)
    return out + ("xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)).encode() + table + (
        "trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, len(out))).encode()


@unittest.skipUnless(sys.platform == "darwin", "uses the PDF reader built into macOS")
class PdfTest(unittest.TestCase):
    def test_every_page_is_read(self):
        text = convert.to_text("Lease.PDF", pdf("The rent is 2350 dollars.", "Second page."))
        self.assertIn("The rent is 2350 dollars.", text)
        self.assertIn("Second page.", text)

    def test_files_with_no_text_say_so(self):
        for data, words in ((pdf(""), "may be a scan"), (b"%PDF-1.4 nonsense", "could not be read"), (b"", "could not be read")):
            with self.assertRaises(convert.ConvertError) as e:
                convert.to_text("a.pdf", data)
            self.assertIn(words, str(e.exception))

    def test_the_reader_has_no_network_no_writing_and_no_keys(self):
        real, seen = subprocess.run, []

        def watch(command, **kw):
            seen.append((command, kw))
            return real(command, **kw)
        with mock.patch.dict(os.environ, {"AGENTCOREO_OPENAI_API_KEY": "SECRET"}), mock.patch.object(convert.subprocess, "run", watch):
            convert.to_text("a.pdf", pdf("x"))
        command, kw = seen[0]
        self.assertIn("(deny network*)", command[2])
        self.assertIn("(deny file-write*)", command[2])
        self.assertNotIn("SECRET", str(kw["env"]))

    def test_read_file_reads_them_in_the_workspace(self):
        with tempfile.TemporaryDirectory() as work:
            with open(os.path.join(work, "lease.pdf"), "wb") as f:
                f.write(pdf("The rent is 2350 dollars."))
            with open(os.path.join(work, "notes.txt"), "w") as f:
                f.write("Dentist on Monday")
            subprocess.run([shutil.which("textutil"), "-convert", "docx", os.path.join(work, "notes.txt")], check=True)
            with open(os.path.join(work, "scan.pdf"), "wb") as f:
                f.write(pdf(""))
            ctx, read = ToolContext(work, Store(":memory:"), "c"), tool_map()["read_file"].run
            self.assertIn("2350", read({"path": "lease.pdf"}, ctx))
            self.assertIn("Dentist on Monday", read({"path": "notes.docx"}, ctx))
            with self.assertRaises(ToolError):
                read({"path": "scan.pdf"}, ctx)


@unittest.skipUnless(sys.platform == "darwin", "uses the PDF reader built into macOS")
class AddPdfTest(RestCase):
    def test_added_like_any_document(self):
        status, _ = self.req("POST", "/api/documents", {"name": "Lease.pdf", "base64": base64.b64encode(pdf("The rent is 2350 dollars.")).decode()})
        self.assertEqual(status, 201)
        self.assertEqual(self.app.store.search_documents("rent")[0]["name"], "Lease.pdf")


class ClosestPassageTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.store.add_document("Lease", "The rent is 2350 dollars a month.\n\nParking costs 40 dollars.\n\nNo smoking in the building.")
        self.search = lambda q: tool_map()["search_documents"].run({"query": q}, ToolContext("/tmp", self.store, "c"))

    def test_all_words_first(self):
        hits = json.loads(self.search("Rent ? month!"))
        self.assertEqual([h["content"] for h in hits], ["The rent is 2350 dollars a month."])

    def test_the_passage_with_most_of_the_words_when_none_has_all(self):
        note, hits = self.search("monthly rent dollars lease").split("\n", 1)
        self.assertIn("No passage has all of those words", note)
        self.assertEqual([h["content"] for h in json.loads(hits)], ["The rent is 2350 dollars a month."])

    def test_the_start_of_a_word_is_enough(self):
        self.assertEqual(json.loads(self.search("smok build"))[0]["content"], "No smoking in the building.")

    def test_nothing_close_says_so(self):
        self.assertIn("No passage has any of those words", self.search("zebra"))
