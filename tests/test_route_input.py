"""Every route that takes a body answers a wrong value with a clear refusal, and saves nothing."""
from agentcoreo.server import ROUTES

from .rest import RestCase

GOOD = {
    "create_conversation": {"title": "x"}, "rename_conversation": {"title": "x"}, "send_message": {"text": "x"},
    "fork": {"message_id": "x", "include_message": True}, "answer_approval": {"approved": True},
    "put_settings": {"provider": "fake", "model": "x", "base_url": "https://x.example", "api_key": "x",
                     "commands_confined": True, "commands_offline": True, "commands_private": True},
    "add_document": {"name": "x", "content": "x"},
    "add_fact": {"entity": "x", "attribute": "x", "value_text": "x", "value_number": 1, "unit": "x", "basis": "x"}, "add_task": {"title": "x", "prompt": "x"},
    "save_skill": {"name": "x", "instructions": "x"}, "put_channel": {"channel": "telegram", "secret": "1:a", "chat_id": "7"},
    "add_goal": {"title": "x", "check_command": "true"},
    "put_price": {"model": "x", "input": 1, "output": 1, "cache_write": 1, "cache_read": 1}, "put_warning": {"usd": 1},
}
NO_BODY = {"stop", "put_back", "close_conversation", "reopen_conversation", "close_document", "reopen_document", "forget_fact", "close_task", "close_skill", "close_goal"}


class RouteInputTest(RestCase):
    def test_wrong_values_everywhere(self):
        cid = self.req("POST", "/api/conversations", {"title": "x"})[1]["id"]
        routes = [(m, p, n) for m, p, n in ROUTES if m != "GET" and n not in NO_BODY]
        self.assertEqual({n for _, _, n in routes}, set(GOOD))  # a new route must be listed here
        for method, pattern, name in routes:
            path = pattern.replace("([0-9a-f]+)", cid)
            for field in GOOD[name]:
                for wrong in (["x"], {"a": 1}, "\ud800", float("inf")):
                    if wrong == float("inf") and name not in ("put_price", "put_warning"):
                        continue
                    with self.subTest(route=name, field=field, wrong=repr(wrong)):
                        before = self.app.store.backup()
                        status, data = self.req(method, path, dict(GOOD[name], **{field: wrong}))
                        self.assertIn(status, (400, 404))
                        self.assertTrue(data["error"])
                        self.assertEqual(self.app.store.backup(), before)
