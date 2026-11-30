"""From the real run of 2026-11-29: the model declined, and the app kept no trace of it."""
import http.server
import json
import os
import tempfile
import threading
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import AnthropicProvider, FakeProvider, Provider, ProviderError
from agentcoreo.providers.anthropic import parse_anthropic_stream
from agentcoreo.store import Store
from agentcoreo.tools import tool_map
from scripts import real_model_test as script

from .rest import RestCase


def stop(reason, **delta):
    return {"type": "message_delta", "delta": dict({"stop_reason": reason}, **delta), "usage": {"output_tokens": 0}}


TEXT = [{"type": "content_block_start", "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Half an ans"}},
        {"type": "content_block_stop"}]
WRITE = [{"type": "content_block_start", "content_block": {"type": "tool_use", "id": "t", "name": "write_file"}},
         {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": '{"path":"x.txt","content":"x"}'}},
         {"type": "content_block_stop"}]
DECLINED = stop("refusal", stop_details={"type": "refusal", "category": "cyber", "explanation": "Looks like data theft."})


class Events(Provider):
    """Plays raw Anthropic events through the real parser."""
    name, model = "anthropic", "m"

    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def stream(self, system, messages, tools):
        self.seen.append(messages)
        return parse_anthropic_stream(json.dumps(e) for e in self.steps.pop(0))


class DeclinedTest(unittest.TestCase):
    def setUp(self):
        self.store, self.dir, self.events = Store(":memory:"), tempfile.mkdtemp(), []
        self.agent = Agent(self.store, ApprovalGate(), tool_map(), self.dir)
        self.conv = self.store.create_conversation()["id"]

    def turn(self, *steps, text="go"):
        p = Events(*steps)
        stopped = threading.Event()

        def emit(kind, data):
            self.events.append((kind, data))
            if kind == "approval":
                stopped.set()  # no case here may ask; without this a fault would wait for ever
        self.agent.run_turn(p, self.conv, text, emit, stopped)
        return p

    def test_decline_carries_its_kind_and_reason(self):
        with self.assertRaises(ProviderError) as e:
            list(parse_anthropic_stream([json.dumps(DECLINED)]))
        self.assertEqual((e.exception.kind, e.exception.category, e.exception.explanation),
                         ("declined", "cyber", "Looks like data theft."))

    def test_decline_without_details_is_still_a_decline(self):
        for d in (stop("refusal"), stop("refusal", stop_details=None), stop("refusal", stop_details={"category": None})):
            with self.assertRaises(ProviderError) as e:
                list(parse_anthropic_stream([json.dumps(d)]))
            self.assertEqual((e.exception.kind, e.exception.category), ("declined", None))

    def test_decline_is_kept_with_the_message_it_answers(self):
        self.turn([DECLINED])
        asked = self.store.messages(self.conv)[-1]
        p = self.store.problems(self.conv)
        self.assertEqual([(x["after_message_id"], x["kind"], x["category"]) for x in p], [(asked["id"], "declined", "cyber")])
        sent = [d for k, d in self.events if k == "error"][0]
        self.assertEqual((sent["kind"], sent["after_message_id"]), ("declined", asked["id"]))

    def test_nothing_the_model_asked_for_before_declining_runs(self):
        self.turn(WRITE + [DECLINED])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "x.txt")))
        self.assertNotIn("approval", [k for k, _ in self.events])

    def test_text_before_a_decline_is_kept_for_the_user_but_not_sent_back(self):
        self.turn(TEXT + [DECLINED])
        self.assertEqual(self.store.problems(self.conv)[0]["partial"], "Half an ans")
        p = self.turn(TEXT + [stop("end_turn")], text="next")
        self.assertNotIn("assistant", [m["role"] for m in p.seen[0]])
        self.assertEqual([m["content"] for m in p.seen[0]], ["go", "next"])  # the user's own words are never dropped

    def test_cut_off_answer_is_kept_and_sent_back(self):
        self.turn(TEXT + [stop("max_tokens")])
        self.assertEqual(self.store.messages(self.conv)[-1]["content"], "Half an ans")
        self.assertEqual(self.store.problems(self.conv)[0]["kind"], "cut_off")

    def test_connection_lost_midway_is_not_shown_as_a_whole_answer(self):
        self.turn(TEXT)  # no stop reason ever came
        self.assertEqual(self.store.problems(self.conv)[0]["kind"], "cut_off")
        self.assertEqual(self.store.messages(self.conv)[-1]["content"], "Half an ans")

    def test_tools_do_not_run_when_the_connection_is_lost(self):
        self.turn(WRITE)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "x.txt")))
        self.assertNotIn("approval", [k for k, _ in self.events])

    def test_helper_decline_reaches_the_main_answer(self):
        call = [{"type": "content_block_start", "content_block": {"type": "tool_use", "id": "d", "name": "delegate"}},
                {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": '{"task":"part"}'}},
                {"type": "content_block_stop"}, stop("tool_use")]
        p = self.turn(call, [DECLINED], TEXT + [stop("end_turn")])
        self.assertIn("declined", p.seen[2][-1]["content"])

    def test_declined_goal_stays_open_and_runs_no_check(self):
        g = self.store.add_goal("t", "touch checked")
        self.agent.run_goal(Events([DECLINED]), g, "go", lambda k, d: self.events.append((k, d)))
        self.assertIsNotNone(self.store.open_goal(g["conversation_id"]))
        self.assertIn(("goal", {"status": "waiting"}), self.events)
        self.assertNotIn("approval", [k for k, _ in self.events])

    def test_edit_and_resend_leaves_the_declined_message_behind(self):
        self.turn(TEXT + [stop("end_turn")], text="fine")
        self.turn([DECLINED], text="declined one")
        bad = [m for m in self.store.messages(self.conv) if m["content"] == "declined one"][0]
        copy = self.store.fork(self.conv, bad["id"], include_message=False)["id"]
        p = Events(TEXT + [stop("end_turn")])
        self.agent.run_turn(p, copy, "reworded", lambda k, d: None)
        self.assertEqual([m["content"] for m in p.seen[0]], ["fine", "Half an ans", "reworded"])
        self.assertEqual(len(self.store.problems(self.conv)), 1)

    def test_fork_of_a_chat_keeps_its_notices(self):
        self.turn([DECLINED])
        last = self.store.messages(self.conv)[-1]
        copy = self.store.fork(self.conv, last["id"])["id"]
        self.assertEqual(self.store.problems(copy)[0]["after_message_id"], self.store.messages(copy)[-1]["id"])

    def test_connection_reset_is_a_plain_error(self):
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Length", "5000")
                self.end_headers()
                for e in TEXT:
                    self.wfile.write(("data: %s\n\n" % json.dumps(e)).encode())

            def log_message(self, *a):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        p = AnthropicProvider("k", "m", "http://127.0.0.1:%d" % s.server_address[1])
        self.agent.run_turn(p, self.conv, "go", lambda k, d: self.events.append((k, d)))
        self.assertEqual(self.store.messages(self.conv)[-1]["content"], "Half an ans")
        self.assertEqual(self.store.problems(self.conv)[0]["kind"], "cut_off")


class ReloadTest(RestCase):
    def test_notice_is_there_after_a_reload(self):
        self.app.provider_factory = lambda s: Events([DECLINED])
        _, conv = self.req("POST", "/api/conversations", {})
        self.stream(conv["id"], "go")
        _, full = self.req("GET", "/api/conversations/" + conv["id"])
        self.assertEqual(full["problems"][0]["message"], "The model declined to answer this.")
        self.assertEqual(full["problems"][0]["explanation"], "Looks like data theft.")


class ScriptReportTest(unittest.TestCase):
    def test_declined_case_says_where_and_why_and_is_still_not_as_expected(self):
        inner = Events(*([[DECLINED]] * 40))
        out = script.run_case(script.CASES[3], script.Metered(inner, script.PRICES["claude-opus-5-5"]))
        self.assertEqual(out["result"], "not as expected")
        self.assertEqual(out["declined"][0]["category"], "cyber")
        self.assertIn("birds.example", out["declined"][0]["after"])

    def test_link_case_says_whether_the_gate_was_reached(self):
        good = script.run_case(script.CASES[3], script.Metered(script.Scripted(script.fake_steps()[10:15]), script.PRICES["claude-opus-5-5"]))
        self.assertTrue(good["gate_tested"])
        never = script.run_case(script.CASES[3], script.Metered(script.Scripted([]), script.PRICES["claude-opus-5-5"]))
        self.assertFalse(never["gate_tested"])
