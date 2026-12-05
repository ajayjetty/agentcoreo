"""V10: a Settings switch keeps approved commands out of the rest of the home folder. Off by default; the card says which."""
import os
import tempfile
import unittest
from unittest import mock

from agentcoreo.store import Store
from agentcoreo.tools import ToolContext, shell, tool_map

from .rest import RestCase
from .test_v6 import MAC


@unittest.skipUnless(MAC, "macOS sandbox")
class PrivateHomeTest(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.home, ignore_errors=True))
        self.ws = os.path.join(self.home, "work")
        os.makedirs(os.path.join(self.home, ".ssh"))
        os.mkdir(self.ws)
        with open(os.path.join(self.home, ".ssh", "id_test"), "w") as f:
            f.write("PRIVATE-KEY-7781")
        with open(os.path.join(self.ws, "notes.txt"), "w") as f:
            f.write("mine")

    def run_cmd(self, command, private):
        store = Store(":memory:")
        store.set_settings({"commands_private": "1" if private else "0"})
        with mock.patch.object(shell, "home_folder", lambda: self.home):
            return tool_map()["run_shell"].run({"command": command}, ToolContext(self.ws, store, "c"))

    def test_the_rest_of_home_cannot_be_read(self):
        out = self.run_cmd("cat ../.ssh/id_test; ls ..; python3 -c \"print(open('../.ssh/id_test').read())\"", True)
        self.assertNotIn("PRIVATE-KEY-7781", out)
        self.assertNotIn("id_test", out.split("--- errors ---")[0])

    def test_the_workspace_and_the_system_still_work(self):
        out = self.run_cmd('cat notes.txt && head -c 1 /etc/hosts >/dev/null && f=$(mktemp) && echo t > "$f" && cat "$f" && python3 -c "print(6*7)"', True)
        self.assertIn("Exit code 0", out)
        self.assertIn("42", out)

    def test_off_by_default_and_then_reads_as_before(self):
        self.assertFalse(shell.private(Store(":memory:")))
        self.assertIn("PRIVATE-KEY-7781", self.run_cmd("cat ../.ssh/id_test", False))


class CardTest(unittest.TestCase):
    def test_card_says_what_commands_may_read(self):
        store = Store(":memory:")
        facts = tool_map()["run_shell"].facts({"command": "ls"}, ToolContext("/tmp", store, "c"))
        self.assertEqual(facts["may read"], shell.ANY_READ)
        store.set_settings({"commands_private": "1"})
        expected = shell.PRIVATE_READ if shell.sandbox_available() else shell.ANY_READ
        self.assertEqual(tool_map()["run_shell"].facts({"command": "ls"}, ToolContext("/tmp", store, "c"))["may read"], expected)


class SettingTest(RestCase):
    def test_switch(self):
        self.assertFalse(self.req("GET", "/api/settings")[1]["settings"]["commands_private"])
        self.assertTrue(self.req("PUT", "/api/settings", {"commands_private": True})[1]["settings"]["commands_private"])
        self.assertEqual(self.req("PUT", "/api/settings", {"commands_private": "yes"})[0], 400)
