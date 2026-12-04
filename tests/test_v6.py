import os
import shutil
import sys
import tempfile
import threading
import unittest

from agentcoreo.approval import ApprovalGate
from agentcoreo.loop import Agent
from agentcoreo.providers import FakeProvider
from agentcoreo.store import Store
from agentcoreo.tools import ToolContext, shell, tool_map

from .rest import RestCase

MAC = sys.platform == "darwin" and shutil.which("sandbox-exec")


def ctx(workspace, confined=True):
    store = Store(":memory:")
    store.set_settings({"commands_confined": "1" if confined else "0"})
    return ToolContext(workspace, store, "c")


@unittest.skipUnless(MAC, "macOS sandbox")
class ConfinedTest(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp()
        self.outside = tempfile.mkdtemp()
        self.target = os.path.join(self.outside, "x.txt")

    def run_cmd(self, command, confined=True):
        return tool_map()["run_shell"].run({"command": command}, ctx(self.ws, confined))

    def test_writes_inside_work(self):
        out = self.run_cmd("echo hi > in.txt && cat in.txt && mkdir -p d && touch d/e")
        self.assertIn("Exit code 0", out)
        self.assertTrue(os.path.exists(os.path.join(self.ws, "d", "e")))

    def test_writes_outside_refused(self):
        for command in ("echo x > '%s'" % self.target, "cp /etc/hosts '%s'" % self.target, "touch ~/agentcoreo-v6-test",
                        "ln -s /tmp link && echo x > link/agentcoreo-v6-test"):
            self.assertNotIn("Exit code 0", self.run_cmd(command), command)
        self.assertFalse(os.path.exists(self.target))
        self.assertFalse(os.path.exists(os.path.expanduser("~/agentcoreo-v6-test")))
        self.assertFalse(os.path.exists("/tmp/agentcoreo-v6-test"))

    def test_temp_files_and_reading_still_work(self):
        out = self.run_cmd('f=$(mktemp) && echo t > "$f" && cat "$f" && head -c 1 /etc/hosts >/dev/null && python3 -c "print(6*7)"')
        self.assertIn("Exit code 0", out)
        self.assertIn("42", out)

    def test_other_programs_temp_folders_stay_closed(self):
        self.assertTrue(self.outside.startswith(tempfile.gettempdir()))  # a subfolder of the system temp folder
        self.assertNotIn("Exit code 0", self.run_cmd("echo x > '%s'" % self.target))
        self.assertFalse(os.path.exists(self.target))

    def test_full_rights_when_the_user_says_so(self):
        self.assertIn("Exit code 0", self.run_cmd("echo x > '%s'" % self.target, confined=False))
        self.assertTrue(os.path.exists(self.target))

    def test_odd_workspace_name_is_handled(self):
        odd = os.path.join(self.ws, 'we"ird) (allow file-write*')
        os.mkdir(odd)
        out = tool_map()["run_shell"].run({"command": "echo x > a && echo x > '%s'" % self.target}, ctx(odd))
        self.assertTrue(os.path.exists(os.path.join(odd, "a")))
        self.assertFalse(os.path.exists(self.target))
        self.assertNotIn("Exit code 0", out)


class CardTest(unittest.TestCase):
    def card(self, confined, platform):
        store, gate, seen = Store(":memory:"), ApprovalGate(), []
        store.set_settings({"commands_confined": "1" if confined else "0"})

        def emit(kind, data):
            if kind == "approval":
                seen.append(data["arguments"])
                threading.Timer(0.02, gate.answer, (data["id"], False)).start()
        orig = shell.sandbox_available
        shell.sandbox_available = lambda: platform
        try:
            Agent(store, gate, tool_map(), tempfile.gettempdir()).run_turn(
                FakeProvider([{"tool_calls": [{"id": "1", "name": "run_shell", "arguments": {"command": "ls"}}]}, {"text": "x"}]),
                store.create_conversation()["id"], "go", emit)
        finally:
            shell.sandbox_available = orig
        return seen[0]

    def test_card_says_what_the_command_may_change(self):
        self.assertEqual(self.card(True, True)["may change"], "only files in the workspace")
        self.assertEqual(self.card(False, True)["may change"], "anything you can change")
        self.assertEqual(self.card(True, False)["may change"], "anything you can change")

    def test_model_cannot_set_the_line_itself(self):
        a = self.card(False, True)
        self.assertEqual(a["command"], "ls")


class DefaultTest(unittest.TestCase):
    def test_confined_unless_switched_off(self):
        self.assertTrue(shell.confined(Store(":memory:")))


class SettingTest(RestCase):
    def test_switch_in_settings(self):
        _, s = self.req("GET", "/api/settings")
        self.assertTrue(s["settings"]["commands_confined"])
        self.assertEqual(self.req("PUT", "/api/settings", {"commands_confined": "yes"})[0], 400)
        _, s = self.req("PUT", "/api/settings", {"commands_confined": False})
        self.assertFalse(s["settings"]["commands_confined"])
