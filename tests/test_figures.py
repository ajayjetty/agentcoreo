"""A saved figure keeps its basis, and every measured model call keeps its size, time and cost."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import ToolContext, tool_map

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Metered(FakeProvider):
    model = "m"

    def stream(self, system, messages, tools):
        yield from super().stream(system, messages, tools)
        yield {"type": "usage", "input_tokens": 1000, "output_tokens": 500}


class FiguresTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "agentcoreo.sqlite3")

    def test_a_figure_keeps_its_basis(self):
        ctx, t = ToolContext(self.dir.name, Store(self.path), "c", None), tool_map()
        t["remember"].run({"entity": "user", "attribute": "rent", "value_number": 2500, "unit": "USD", "basis": "per month"}, ctx)
        self.assertIn("basis", t["remember"].spec()["parameters"]["properties"])
        self.assertEqual(json.loads(t["recall"].run({}, ctx))[0]["basis"], "per month")

    def test_older_facts_open_without_a_basis(self):
        store = Store(self.path)
        store.remember("user", "rent", value_number=2500, unit="USD")
        store.close()
        db = sqlite3.connect(self.path)
        db.execute("ALTER TABLE facts DROP COLUMN basis")
        db.execute("ALTER TABLE model_usage DROP COLUMN seconds")
        db.commit()
        db.close()
        fact = Store(self.path).recall("user")[0]
        self.assertEqual((fact["value_number"], fact["basis"]), (2500, None))

    def test_each_call_keeps_size_time_and_cost(self):
        store = Store(self.path)
        store.set_price("m", 2, 10)
        conv = store.create_conversation()["id"]
        Agent(store, ApprovalGate(), tool_map(), self.dir.name).run_turn(Metered([{"text": "Hi."}]), conv, "hi", lambda k, d: None)
        call = store.last_calls()[0]
        self.assertEqual((call["input_tokens"], call["output_tokens"], round(call["usd"], 6)), (1000, 500, 0.007))
        self.assertGreaterEqual(call["seconds"], 0)
        store.close()
        out = subprocess.run([sys.executable, "scripts/last_calls.py", self.path], cwd=ROOT, capture_output=True, text=True).stdout
        self.assertIn("$0.0070", out)
