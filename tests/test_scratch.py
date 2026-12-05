"""A command's temporary folder is removed also when setting up its sandbox fails."""
import os
import sys
import tempfile
import unittest
from unittest import mock

from agentcoreo.store import Store
from agentcoreo.tools import shell


@unittest.skipUnless(sys.platform == "darwin", "the sandbox is part of macOS")
class ScratchTest(unittest.TestCase):
    def test_nothing_is_left_behind(self):
        made, real = [], tempfile.mkdtemp
        with mock.patch.object(shell.tempfile, "mkdtemp", lambda **kw: made.append(real(**kw)) or made[-1]), \
                mock.patch.object(shell, "profile", side_effect=ValueError("no profile")):
            with self.assertRaises(ValueError):
                shell.run_command("true", "/tmp", Store(":memory:"))
        self.assertEqual([p for p in made if os.path.exists(p)], [])
