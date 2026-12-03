import json
import os
import tempfile
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import ProviderError
from agentcoreo.providers.ollama import parse_ollama_stream
from agentcoreo.providers.openai_compat import OpenAICompatProvider, parse_openai_stream
from agentcoreo.store import Store
from agentcoreo.tools import CHANGES, tool_map

from .rest import RestCase


def chunks(*events, done=True):
    out = []
    for e in events:
        out += ["data: " + json.dumps(e), ""]
    return out + (["data: [DONE]", ""] if done else [])


def sse(lines):
    from agentcoreo.providers.base import sse_data
    return sse_data(iter(lines))


TEXT = {"choices": [{"delta": {"content": "Half"}}]}


class OpenAITest(unittest.TestCase):
    def test_cut_off_filtered_and_broken_answers_are_reported(self):
        for finish, kind in (("length", "cut_off"), ("content_filter", "declined")):
            with self.assertRaises(ProviderError) as e:
                list(parse_openai_stream(sse(chunks(TEXT, {"choices": [{"delta": {}, "finish_reason": finish}]}))))
            self.assertEqual(e.exception.kind, kind)
        for lines in (chunks(TEXT, done=False), chunks(TEXT)):
            with self.assertRaises(ProviderError) as e:
                list(parse_openai_stream(sse(lines)))
            self.assertEqual(e.exception.kind, "cut_off")

    def test_usage_comes_through(self):
        out = list(parse_openai_stream(sse(chunks(
            TEXT, {"choices": [{"delta": {}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 50, "completion_tokens": 7}}))))
        self.assertIn({"type": "usage", "input_tokens": 50, "output_tokens": 7}, out)

    def test_asks_for_usage(self):
        seen = {}
        from unittest import mock
        with mock.patch("agentcoreo.providers.openai_compat.post_lines", lambda u, b, h: seen.update(b) or iter(chunks(
                {"choices": [{"delta": {}, "finish_reason": "stop"}]})) ):
            list(OpenAICompatProvider("", "m", "http://127.0.0.1:1/v1").stream("s", [], []))
        self.assertEqual(seen["stream_options"], {"include_usage": True})


class OllamaTest(unittest.TestCase):
    def test_cut_off_and_broken_answers_are_reported(self):
        for lines in ([json.dumps({"message": {"content": "Half"}}), json.dumps({"done": True, "done_reason": "length"})],
                      [json.dumps({"message": {"content": "Half"}})]):
            with self.assertRaises(ProviderError) as e:
                list(parse_ollama_stream(iter(lines)))
            self.assertEqual(e.exception.kind, "cut_off")

    def test_usage_comes_through(self):
        out = list(parse_ollama_stream(iter([json.dumps({"done": True, "done_reason": "stop", "prompt_eval_count": 9, "eval_count": 4})])))
        self.assertIn({"type": "usage", "input_tokens": 9, "output_tokens": 4}, out)


class CostTest(RestCase):
    def use(self, cid, model, i, o):
        self.app.store.log_usage(cid, "anthropic", model, {"input_tokens": i, "output_tokens": o})

    def test_tokens_always_dollars_only_from_entered_prices(self):
        _, c = self.req("POST", "/api/conversations", {})
        self.use(c["id"], "m1", 1000000, 100000)
        self.use(c["id"], "m2", 10, 10)
        _, u = self.req("GET", "/api/usage")
        chat = u["chats"][c["id"]]
        self.assertEqual((chat["input_tokens"], chat["output_tokens"], chat["usd"]), (1000010, 100010, None))
        self.assertEqual(self.req("PUT", "/api/prices", {"model": "m1", "input": "x", "output": 1})[0], 400)
        self.assertEqual(self.req("PUT", "/api/prices", {"model": "m1", "input": 4, "output": 20})[0], 200)
        _, u = self.req("GET", "/api/usage")
        self.assertIsNone(u["chats"][c["id"]]["usd"])  # m2 has no price: no partial dollar figure
        self.req("PUT", "/api/prices", {"model": "m2", "input": 0, "output": 0})
        _, u = self.req("GET", "/api/usage")
        self.assertAlmostEqual(u["chats"][c["id"]]["usd"], 4 + 2)
        self.assertAlmostEqual(u["total"]["usd"], 6)

    def test_price_change_keeps_the_old_row(self):
        self.req("PUT", "/api/prices", {"model": "m1", "input": 4, "output": 20})
        self.req("PUT", "/api/prices", {"model": "m1", "input": 3, "output": 15})
        rows = self.app.store._db.execute("SELECT COUNT(*) FROM model_prices").fetchone()[0]
        self.assertEqual(rows, 2)
        self.assertEqual(self.app.store.prices()["m1"]["input_per_million"], 3)

    def test_warning_warns_and_never_stops(self):
        self.req("PUT", "/api/prices", {"model": "fake", "input": 1000000, "output": 0})
        self.assertEqual(self.req("PUT", "/api/usage-warning", {"usd": -1})[0], 400)
        self.req("PUT", "/api/usage-warning", {"usd": 0.5})
        _, c = self.req("POST", "/api/conversations", {})

        class Costly:
            name, model = "fake", "fake"

            def stream(self, system, messages, tools):
                yield {"type": "text", "text": "one"}
                yield {"type": "usage", "input_tokens": 1, "output_tokens": 0}
        self.app.provider_factory = lambda s: Costly()
        for _ in range(2):
            events = self.stream(c["id"], "go")
        kinds = [k for k, _ in events]
        self.assertIn("usage", kinds)
        warn = [d for k, d in events if k == "usage"][-1]
        self.assertEqual((warn["usd"], warn["over_warning"]), (2.0, True))
        self.assertEqual(kinds[-1], "done")
        self.assertEqual(len([m for m in self.app.store.messages(c["id"]) if m["role"] == "assistant"]), 2)


class ExportTest(RestCase):
    def test_chat_as_text_and_full_backup(self):
        _, c = self.req("POST", "/api/conversations", {})
        self.script[:] = [{"text": "Hello back"}]
        self.stream(c["id"], "hello")
        self.app.store.remember("user", "dog", value_text="Biscuit")
        status, text = self.req("GET", "/api/conversations/%s/export" % c["id"])
        self.assertEqual(status, 200)
        self.assertIn(b"hello", text)
        self.assertIn(b"Hello back", text)
        status, backup = self.req("GET", "/api/backup")
        self.assertEqual(status, 200)
        self.assertEqual(backup["facts"][0]["value_text"], "Biscuit")
        self.assertEqual(len(backup["messages"]), 2)
        self.assertNotIn("secret", json.dumps(backup))
        self.assertEqual(self.req("GET", "/api/backup", headers={"X-AgentCoreo-Key": "no"})[0], 401)


class ChooseTest(unittest.TestCase):
    def test_choosing_asks(self):
        self.assertEqual(tool_map()["browser_choose"].kind, CHANGES)
