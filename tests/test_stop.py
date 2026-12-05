"""Real run 12-04: the service said nothing for 300 seconds. Stop must not wait for it."""
import tempfile
import threading
import time
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import Provider
from agentcoreo.store import Store
from agentcoreo.tools import tool_map


class Silent(Provider):
    def __init__(self, first=()):
        self.first, self.asked, self.release, self.closed = first, threading.Event(), threading.Event(), threading.Event()

    def stream(self, system, messages, tools):
        try:
            yield from self.first
            self.asked.set()
            self.release.wait(10)
            yield {"type": "text", "text": "too late"}
            yield {"type": "text", "text": "much too late"}
        finally:
            self.closed.set()


class StopTest(unittest.TestCase):
    def stop(self, provider):
        store, cancelled, seen = Store(":memory:"), threading.Event(), []
        conv = store.create_conversation()["id"]
        agent = Agent(store, ApprovalGate(), tool_map(), tempfile.gettempdir())
        turn = threading.Thread(target=agent.run_turn, args=(provider, conv, "hi", lambda k, d: seen.append(k), cancelled), daemon=True)
        turn.start()
        self.assertTrue(provider.asked.wait(5))
        while provider.first and "text" not in seen and turn.is_alive():
            time.sleep(0.01)  # what was said has reached the chat before Stop is pressed
        started = time.monotonic()
        cancelled.set()
        turn.join(3)
        took = time.monotonic() - started
        provider.release.set()
        self.assertLess(took, 1.5)
        self.assertEqual(seen[-2:], ["stopped", "done"])
        self.assertTrue(provider.closed.wait(5))  # the connection is let go as soon as it speaks again
        return store.messages(conv)

    def test_before_the_first_word(self):
        self.assertNotIn("too late", "".join(m["content"] for m in self.stop(Silent())))

    def test_in_the_middle_keeps_what_was_said(self):
        messages = self.stop(Silent([{"type": "text", "text": "Half an ans"}]))
        self.assertEqual(messages[-1]["content"], "Half an ans")
