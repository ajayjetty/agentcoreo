"""One retry, only when nothing at all came back, and the chat says so."""
import socket
import tempfile
import threading
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers.ollama import OllamaProvider
from agentcoreo.store import Store
from agentcoreo.tools import tool_map

ANSWER = b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n{"message": {"content": "Hello."}, "done": true}\n'
HALF = b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n{"message": {"content": "Hel"}}\n'
REFUSED = b"HTTP/1.1 500 Down\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"
NOTHING = b""


class RetryTest(unittest.TestCase):
    def turn(self, *answers):
        s = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(s.close)
        self.calls = 0

        def serve():
            for answer in answers:
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                self.calls += 1
                c.recv(1 << 20)
                if answer:
                    c.sendall(answer)
                    c.shutdown(socket.SHUT_WR)
                    c.recv(1 << 20)
                c.close()
        threading.Thread(target=serve, daemon=True).start()
        store, seen = Store(":memory:"), []
        conv = store.create_conversation()["id"]
        Agent(store, ApprovalGate(), tool_map(), tempfile.gettempdir()).run_turn(
            OllamaProvider("m", "http://127.0.0.1:%d" % s.getsockname()[1]), conv, "hi", lambda k, d: seen.append(k))
        return store.messages(conv), [p["message"] for p in store.problems(conv)], seen

    def test_tries_again_once_and_says_so(self):
        messages, notes, seen = self.turn(NOTHING, ANSWER)
        self.assertEqual((messages[-1]["content"], self.calls), ("Hello.", 2))
        self.assertEqual(len(notes), 1)
        self.assertIn("tried again", notes[0])
        self.assertIn("first call may still be billed", notes[0])
        self.assertIn("notice", seen)
        self.assertNotIn("error", seen)

    def test_never_a_third_call(self):
        messages, notes, seen = self.turn(NOTHING, NOTHING, ANSWER)
        self.assertEqual((len(messages), self.calls, len(notes)), (1, 2, 2))
        self.assertEqual(seen.count("error"), 1)

    def test_no_retry_once_anything_came_back(self):
        for answer in (HALF, REFUSED):
            _, notes, seen = self.turn(answer, ANSWER)
            self.assertEqual((self.calls, len(notes)), (1, 1))
            self.assertNotIn("notice", seen)
