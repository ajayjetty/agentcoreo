import json
import tempfile
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import Provider, ProviderError
from agentcoreo.providers.anthropic import AnthropicProvider, parse_anthropic_stream, to_anthropic
from agentcoreo.store import Store
from agentcoreo.tools import tool_map

THINK = {"type": "thinking", "thinking": "", "signature": "SIG"}


def parse(*events):
    return list(parse_anthropic_stream(json.dumps(e) for e in events))


class ParseTest(unittest.TestCase):
    def test_cut_off_or_refused_answers_are_reported(self):
        for reason in ("max_tokens", "refusal", "model_context_window_exceeded"):
            with self.assertRaises(ProviderError, msg=reason):
                parse({"type": "message_delta", "delta": {"stop_reason": reason}, "usage": {"output_tokens": 1}})

    def test_broken_tool_input_is_reported(self):
        with self.assertRaises(ProviderError):
            parse({"type": "content_block_start", "content_block": {"type": "tool_use", "id": "a", "name": "x"}},
                  {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": '{"a'}},
                  {"type": "content_block_stop"})

    def test_reasoning_and_usage_come_through(self):
        out = parse({"type": "message_start", "message": {"usage": {"input_tokens": 10, "output_tokens": 1}}},
                    {"type": "content_block_start", "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
                    {"type": "content_block_delta", "delta": {"type": "signature_delta", "signature": "SIG"}},
                    {"type": "content_block_stop"},
                    {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 7}})
        self.assertIn({"type": "reasoning", "block": THINK}, out)
        self.assertIn({"type": "usage", "input_tokens": 10, "output_tokens": 7}, out)

    def test_reasoning_goes_back_first(self):
        out = to_anthropic([{"role": "assistant", "content": "hi", "reasoning": [THINK], "tool_calls": []}])
        self.assertEqual([b["type"] for b in out[0]["content"]], ["thinking", "text"])

    def test_room_to_finish_an_answer(self):
        self.assertGreaterEqual(AnthropicProvider("k", "m").max_tokens, 64000)


class Scripted(Provider):
    name, model = "anthropic", "m"

    def __init__(self, steps):
        self.steps, self.seen = steps, []

    def stream(self, system, messages, tools):
        self.seen.append((system, messages))
        return iter(self.steps.pop(0))


class LoopTest(unittest.TestCase):
    def test_reasoning_kept_within_a_turn_and_prompt_does_not_change(self):
        store = Store(":memory:")
        conv = store.create_conversation()["id"]
        p = Scripted([[{"type": "reasoning", "block": THINK}, {"type": "usage", "input_tokens": 5, "output_tokens": 2},
                       {"type": "tool_call", "id": "1", "name": "recall", "arguments": {}}],
                      [{"type": "text", "text": "done"}], [{"type": "text", "text": "next"}]])
        a = Agent(store, ApprovalGate(), tool_map(), tempfile.gettempdir())

        def emit(kind, data):
            if kind == "tool_start":
                store.save_skill("new", "x")
        a.run_turn(p, conv, "go", emit)
        self.assertEqual(p.seen[1][1][1]["reasoning"], [THINK])
        self.assertEqual(p.seen[0][0], p.seen[1][0])
        self.assertEqual(store.usage()[0]["input_tokens"], 5)
        a.run_turn(p, conv, "again", emit)
        self.assertNotIn("reasoning", p.seen[2][1][1])
