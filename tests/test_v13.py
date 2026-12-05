"""V13: a saved chat is the whole record: times, steps and their results, what was looked at, and every notice."""
import time

from .rest import RestCase


class SaveChatTest(RestCase):
    def test_everything_is_in_it(self):
        s = self.app.store
        cid = s.create_conversation("Rent")["id"]
        s.add_message(cid, "user", "What is my rent?", typed=True)
        s.add_message(cid, "assistant", "", [{"id": "1", "name": "read_file", "arguments": {"path": "lease.txt"}}])
        s.add_message(cid, "tool", "", tool_call_id="1", source="lease.txt")
        last = s.add_message(cid, "assistant", "It is 2350.")
        s.add_problem(cid, last["id"], "error", "The model service did not answer, so AgentCoreo tried again.")
        s.add_problem(cid, last["id"], "declined", "The model declined to answer this.", "cyber", "Looks like data theft.", "Half an ans")
        text = self.req("GET", "/api/conversations/%s/export" % cid)[1].decode()
        when = time.strftime("%Y-%m-%d %H:", time.localtime(last["created_at"]))
        for piece in (when, "## Step result", "(nothing)", "Looked at: lease.txt", "It is 2350.", "tried again",
                      "The model declined to answer this.", "Looks like data theft.", "Unfinished answer: Half an ans"):
            self.assertIn(piece, text)
        self.assertLess(text.index("It is 2350."), text.index("tried again"))
        self.assertLess(text.index("Looked at: lease.txt"), text.index("It is 2350.") + 40)
