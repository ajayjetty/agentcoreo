import json
import unittest
from unittest import mock

from agentcoreo.providers import ProviderError, build_provider
from agentcoreo.providers.anthropic import AnthropicProvider, parse_anthropic_stream, to_anthropic
from agentcoreo.providers.base import sse_data
from agentcoreo.providers.ollama import parse_ollama_stream, to_ollama
from agentcoreo.providers.openai_compat import parse_openai_stream, to_openai

HISTORY = [
    {"role": "user", "content": "list files"},
    {"role": "assistant", "content": "Looking.", "tool_calls": [
        {"id": "t1", "name": "read_file", "arguments": {"path": "."}},
        {"id": "t2", "name": "recall", "arguments": {}}]},
    {"role": "tool", "tool_call_id": "t1", "content": "a.txt"},
    {"role": "tool", "tool_call_id": "t2", "content": "none"},
]


def sse(events):
    lines = []
    for e in events:
        lines += ["event: x", "data: " + json.dumps(e), ""]
    return lines


class AnthropicTest(unittest.TestCase):
    def test_history_shape(self):
        out = to_anthropic(HISTORY)
        self.assertEqual([m["role"] for m in out], ["user", "assistant", "user"])
        self.assertEqual([b["type"] for b in out[1]["content"]], ["text", "tool_use", "tool_use"])
        self.assertEqual([b["tool_use_id"] for b in out[2]["content"]], ["t1", "t2"])

    def test_stream_parse(self):
        events = [
            {"type": "message_start"},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hi "}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "there"}},
            {"type": "content_block_stop", "index": 0},
            {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "tu", "name": "recall"}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "{\"enti"}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "ty\": \"user\"}"}},
            {"type": "content_block_stop", "index": 1},
            {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 5}},
            {"type": "message_stop"},
        ]
        out = list(parse_anthropic_stream(sse_data(iter(sse(events)))))
        self.assertEqual([e for e in out if e["type"] != "usage"], [
            {"type": "text", "text": "Hi "}, {"type": "text", "text": "there"},
            {"type": "tool_call", "id": "tu", "name": "recall", "arguments": {"entity": "user"}},
        ])

    def test_error_event(self):
        with self.assertRaises(ProviderError):
            list(parse_anthropic_stream(iter([json.dumps({"type": "error", "error": {"message": "overloaded"}})])))

    def test_request_body(self):
        captured = {}

        def fake_post(url, body, headers, timeout=300):
            captured.update(url=url, body=body, headers=headers)
            return iter([])

        with mock.patch("agentcoreo.providers.anthropic.post_lines", fake_post):
            with self.assertRaises(ProviderError):  # an empty reply is not an answer
                list(AnthropicProvider("k", "m").stream("sys", HISTORY[:1], [{"name": "n", "description": "d", "parameters": {}}]))
        self.assertEqual(captured["url"], "https://api.anthropic.com/v1/messages")
        self.assertEqual(captured["headers"]["x-api-key"], "k")
        self.assertEqual(captured["body"]["tools"][0]["input_schema"], {})
        self.assertTrue(captured["body"]["stream"])


class OpenAITest(unittest.TestCase):
    def test_history_shape(self):
        out = to_openai("sys", HISTORY)
        self.assertEqual(out[0], {"role": "system", "content": "sys"})
        self.assertEqual(json.loads(out[2]["tool_calls"][0]["function"]["arguments"]), {"path": "."})
        self.assertEqual(out[3], {"role": "tool", "tool_call_id": "t1", "content": "a.txt"})

    def test_stream_parse_split_tool_args(self):
        chunks = [
            {"choices": [{"delta": {"content": "Ok"}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "read_file", "arguments": "{\"pa"}}]}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "th\": \".\"}"}}]}}]},
            {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
        ]
        lines = []
        for c in chunks:
            lines += ["data: " + json.dumps(c), ""]
        lines += ["data: [DONE]", ""]
        out = list(parse_openai_stream(sse_data(iter(lines))))
        self.assertEqual(out, [{"type": "text", "text": "Ok"},
                               {"type": "tool_call", "id": "c1", "name": "read_file", "arguments": {"path": "."}}])


class OllamaTest(unittest.TestCase):
    def test_history_and_parse(self):
        out = to_ollama("sys", HISTORY)
        self.assertEqual(out[2]["tool_calls"][0]["function"]["arguments"], {"path": "."})
        lines = [json.dumps({"message": {"content": "Hi"}}),
                 json.dumps({"message": {"content": "", "tool_calls": [{"function": {"name": "recall", "arguments": {}}}]}}),
                 json.dumps({"done": True})]
        self.assertEqual([e for e in parse_ollama_stream(iter(lines)) if e["type"] != "usage"], [
            {"type": "text", "text": "Hi"}, {"type": "tool_call", "id": "ollama_1", "name": "recall", "arguments": {}}])


class FactoryTest(unittest.TestCase):
    def test_missing_key_and_model_are_reported(self):
        with self.assertRaises(ProviderError):
            build_provider({"provider": "anthropic", "model": "m"}, lambda p: None)
        with self.assertRaises(ProviderError):
            build_provider({"provider": "ollama"}, lambda p: None)
        self.assertEqual(build_provider({}, lambda p: None).name, "fake")
