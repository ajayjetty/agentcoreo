"""Real run 12-03: the model looked under 'dog' for a fact saved under 'user'. A miss must not read as 'never told'."""
import unittest

from agentcoreo.store import Store
from agentcoreo.tools import ToolContext, tool_map


class RecallTest(unittest.TestCase):
    def test_a_miss_names_what_is_on_file(self):
        ctx = ToolContext("/tmp", Store(":memory:"), "c")
        recall = tool_map()["recall"]
        self.assertEqual(recall.run({"entity": "dog"}, ctx), "Nothing is on file.")
        ctx.store.remember("user", "dog's name", "Biscuit")
        ctx.store.remember("user", "home city", "Austin")
        out = recall.run({"entity": "dog"}, ctx)
        self.assertIn("user / dog's name", out)
        self.assertIn("user / home city", out)
        self.assertNotIn("Biscuit", out)

    def test_a_document_search_with_no_documents_says_so(self):
        """Real run 12-04: it read as if documents had been searched."""
        ctx = ToolContext("/tmp", Store(":memory:"), "c")
        self.assertEqual(tool_map()["search_documents"].run({"query": "insurance"}, ctx), "No documents on file.")
