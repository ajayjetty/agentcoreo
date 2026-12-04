"""What a model passes to a tool is checked before anyone is asked or anything runs."""
import tempfile
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import tool_map

GOOD = {"string": "x", "number": 1, "integer": 1}


class ToolInputTest(unittest.TestCase):
    def run_call(self, name, arguments):
        store, gate, seen = Store(":memory:"), ApprovalGate(), []
        conv = store.create_conversation()["id"]

        def emit(kind, data):
            seen.append((kind, data))
            if kind == "approval":
                gate.answer(data["id"], False)
        Agent(store, gate, tool_map(), tempfile.gettempdir()).run_turn(
            FakeProvider([{"tool_calls": [{"id": "1", "name": name, "arguments": arguments}]}, {"text": "ok"}]), conv, "go", emit)
        return seen, store.messages(conv)

    def test_every_field_of_every_tool(self):
        for name, tool in tool_map().items():
            fields = tool.parameters["properties"]
            good = {f: p["enum"][0] if "enum" in p else GOOD[p["type"]] for f, p in fields.items()}
            cases = [(f, dict(good, **{f: ["wrong"]})) for f in fields]
            cases += [(f, {k: v for k, v in good.items() if k != f}) for f in tool.parameters["required"]]
            cases += [(f, dict(good, **{f: "other"})) for f, p in fields.items() if "enum" in p]
            for field, arguments in cases:
                with self.subTest(tool=name, field=field, arguments=arguments):
                    seen, messages = self.run_call(name, arguments)
                    self.assertNotIn("approval", [k for k, _ in seen])
                    self.assertEqual(messages[-1]["content"], "ok")
                    self.assertIn("Error: ", messages[-2]["content"])
                    self.assertIn(field, messages[-2]["content"])

    def test_a_request_that_is_not_an_object_is_never_saved(self):
        """A service refuses a chat that holds one."""
        for arguments in (["x"], "x", None):
            seen, messages = self.run_call("recall", arguments)
            self.assertEqual([m["role"] for m in messages], ["user"])
            self.assertIn("broken tool request", [d["message"] for k, d in seen if k == "error"][0])
