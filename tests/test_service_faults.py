"""A model service that hangs, hangs up or answers nonsense: told in plain words and kept with the chat."""
import socket
import tempfile
import threading
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import ProviderError
from agentcoreo.providers.anthropic import AnthropicProvider
from agentcoreo.providers.base import post_lines
from agentcoreo.providers.ollama import OllamaProvider
from agentcoreo.providers.openai_compat import OpenAICompatProvider
from agentcoreo.store import Store
from agentcoreo.tools import tool_map

from .rest import RestCase


def service(test, answer):
    """Reads a request, sends exactly these bytes, hangs up. None: never answers."""
    s = socket.create_server(("127.0.0.1", 0))
    test.addCleanup(s.close)
    done = threading.Event()
    test.addCleanup(done.set)

    def serve():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            c.recv(1 << 20)
            if answer is None:
                done.wait(20)
            else:
                c.sendall(answer)
                c.shutdown(socket.SHUT_WR)
                c.recv(1 << 20)
            c.close()
    threading.Thread(target=serve, daemon=True).start()
    return "http://127.0.0.1:%d" % s.getsockname()[1]


def reply(status, body):
    return ("HTTP/1.1 %s\r\nConnection: close\r\nContent-Length: %d\r\n\r\n%s" % (status, len(body), body)).encode()


class ServiceFaultTest(unittest.TestCase):
    def problem(self, provider):
        store = Store(":memory:")
        conv = store.create_conversation()["id"]
        Agent(store, ApprovalGate(), tool_map(), tempfile.gettempdir()).run_turn(provider, conv, "hi", lambda k, d: None)
        return store.problems(conv)[0]["message"]

    def test_hang_up_before_answering(self):
        self.assertIn("did not answer", self.problem(AnthropicProvider("k", "m", service(self, b""))))

    def test_no_answer_in_time(self):
        with self.assertRaises(ProviderError) as e:
            list(post_lines(service(self, None), {}, {}, timeout=0.3))
        self.assertIn("did not answer", str(e.exception))

    def test_nonsense(self):
        for make, body in ((lambda u: AnthropicProvider("k", "m", u), "data: <html>\n\n"),
                           (lambda u: OpenAICompatProvider("k", "m", u), "data: [1]\n\n"),
                           (lambda u: OllamaProvider("m", u), "<html>\n")):
            self.assertIn("not an answer", self.problem(make(service(self, reply("200 OK", body)))))

    def test_refusals_say_what_to_do(self):
        for status, words in (("401 Unauthorized", "key"), ("404 Not Found", "model name"),
                              ("429 Too Many Requests", "too many"), ("529 Overloaded", "busy or down")):
            text = self.problem(AnthropicProvider("k", "m", service(self, reply(status, '{"detail": "theirs"}'))))
            self.assertIn(words, text)
            self.assertIn("theirs", text)


class HealthTest(RestCase):
    def test_health(self):
        self.assertEqual(self.req("GET", "/health", headers={"X-AgentCoreo-Key": ""}), (200, {"ok": True}))
