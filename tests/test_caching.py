"""Anthropic's prompt caching: what every step sends again is marked, and stays the same from step to step."""
import tempfile
import unittest
from unittest import mock

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import anthropic
from agentcoreo.store import Store
from agentcoreo.tools import tool_map

from .rest import RestCase


class CachingTest(unittest.TestCase):
    def test_marked_and_unchanged_between_steps(self):
        sent = []
        steps = [[{"type": "tool_call", "id": "1", "name": "recall", "arguments": {}}], [{"type": "text", "text": "Nothing on file."}]]

        def post(url, body, headers, timeout=300):
            sent.append(body)
            return iter([])
        with mock.patch.object(anthropic, "post_lines", post), mock.patch.object(anthropic, "parse_anthropic_stream", lambda p: iter(steps.pop(0))):
            store = Store(":memory:")
            Agent(store, ApprovalGate(), tool_map(), tempfile.gettempdir()).run_turn(
                anthropic.AnthropicProvider("k", "m"), store.create_conversation()["id"], "hi", lambda k, d: None)
        one, two = sent
        self.assertEqual(one["cache_control"], {"type": "ephemeral"})  # moves forward with the chat
        self.assertEqual(one["system"][0]["cache_control"], {"type": "ephemeral"})  # instructions and tools, shared by every chat
        self.assertEqual((one["system"], one["tools"]), (two["system"], two["tools"]))
        self.assertEqual(two["messages"][:len(one["messages"])], one["messages"])


class CachePriceTest(RestCase):
    def test_cached_tokens_are_priced_as_entered(self):
        page = open("agentcoreo/static/panels.js").read() + open("agentcoreo/static/index.html").read()
        for field in ("price-cache-write", "price-cache-read"):
            self.assertIn('id="%s"' % field, page)
            self.assertIn('$("%s")' % field, page)
        self.req("PUT", "/api/prices", {"model": "m", "input": 4, "output": 20, "cache_write": 5, "cache_read": 0.2})
        self.app.store.log_usage("c", "anthropic", "m", {"input_tokens": 100, "output_tokens": 0,
                                                         "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 10000})
        self.assertAlmostEqual(self.req("GET", "/api/usage")[1]["total"]["usd"], (100 * 4 + 1000 * 5 + 10000 * 0.2) / 1e6)
