"""V12: the person adds or corrects a fact by hand, and renames a chat from the window."""
from .rest import RestCase


class HandFactTest(RestCase):
    def test_add_then_correct_keeps_the_old_value(self):
        status, fact = self.req("POST", "/api/facts", {"entity": "user", "attribute": "rent", "value_number": 2350, "unit": "USD", "basis": "per month"})
        self.assertEqual(status, 201)
        self.assertIsNone(fact["source_conversation_id"])  # typed by the person, not taken from a chat
        self.req("POST", "/api/facts", {"entity": "user", "attribute": "rent", "value_number": 2400, "unit": "USD", "basis": "per month"})
        now = self.req("GET", "/api/facts")[1]
        self.assertEqual([(f["value_number"], f["basis"]) for f in now], [(2400, "per month")])
        self.assertEqual(len(self.req("GET", "/api/facts/history")[1]), 2)

    def test_wrong_input_is_refused(self):
        for body in ({"entity": "user", "attribute": "rent"}, {"entity": "", "attribute": "x", "value_text": "y"},
                     {"entity": "user", "attribute": "rent", "value_number": "a lot"}, {"entity": "user", "attribute": "rent", "value_number": True},
                     {"entity": "user", "attribute": "rent", "value_text": "x", "unit": 5}):
            self.assertEqual(self.req("POST", "/api/facts", body)[0], 400, body)
        self.assertEqual(self.req("GET", "/api/facts")[1], [])


class WindowTest(RestCase):
    def test_the_window_has_both(self):
        page = open("agentcoreo/static/index.html").read() + open("agentcoreo/static/app.js").read() + open("agentcoreo/static/panels.js").read()
        for piece in ('id="open-rename"', 'id="rename"', 'id="fact-form"', '"PATCH", "/api/conversations/', '"POST", "/api/facts"'):
            self.assertIn(piece, page)
