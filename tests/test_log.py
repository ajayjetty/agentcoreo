"""--log prints one line of JSON per model call, step and problem: what, how long, whether it worked. Never what was said."""
import contextlib
import io
import json
import tempfile
import unittest

from agentcoreo import __main__ as entry
from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider, ProviderError
from agentcoreo.store import Store
from agentcoreo.tools import tool_map


class Service(FakeProvider):
    model = "m"

    def stream(self, system, messages, tools):
        if not self.script:
            raise ProviderError("PRIVATE detail")
        yield from super().stream(system, messages, tools)
        yield {"type": "usage", "input_tokens": 10, "output_tokens": 5}


class LogTest(unittest.TestCase):
    def run_turn(self, log):
        store = Store(":memory:")
        store.log = log
        conv = store.create_conversation()["id"]
        Agent(store, ApprovalGate(), tool_map(), tempfile.gettempdir()).run_turn(
            Service([{"text": "PRIVATE", "tool_calls": [{"id": "1", "name": "recall", "arguments": {"entity": "PRIVATE"}}]}]),
            conv, "PRIVATE question", lambda k, d: None)

    def test_lines(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.run_turn(entry.print_log)
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([line["event"] for line in lines], ["model_call", "step", "problem"])
        self.assertEqual((lines[0]["input_tokens"], lines[1]["tool"], lines[1]["ok"], lines[2]["kind"]), (10, "recall", True, "error"))
        self.assertTrue(all(line["time"] and line["chat"] for line in lines))
        self.assertNotIn("PRIVATE", out.getvalue())

    def test_silent_unless_asked(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.run_turn(None)
        self.assertEqual(out.getvalue(), "")
