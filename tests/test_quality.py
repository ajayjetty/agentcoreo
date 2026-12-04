"""Code rules from the quality standard, checked on every run (ids in brackets)."""
import ast
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agentcoreo")


def sources():
    for folder, _, names in os.walk(ROOT):
        for name in names:
            if name.endswith(".py"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                yield os.path.relpath(path, ROOT), text, ast.parse(text)


class QualityTest(unittest.TestCase):
    def test_boundaries(self):
        """[A2] Model adapters know nothing of the app; tools never reach the loop, the gate or the server."""
        banned = {"providers": {"loop", "server", "approval", "store", "tools"}, "tools": {"loop", "server", "approval", "providers"}}
        for path, _, tree in sources():
            area = path.split(os.sep)[0]
            for node in ast.walk(tree):
                if area in banned and isinstance(node, ast.ImportFrom) and node.level == 2:
                    for part in [node.module.split(".")[0]] if node.module else [a.name for a in node.names]:
                        self.assertNotIn(part, banned[area], path)

    def test_one_way_to_do_each_thing(self):
        """[A6] One place calls the model, and one file writes to the database."""
        calls = [p for p, text, _ in sources() for _ in re.findall(r"provider\.stream\(", text)]
        self.assertEqual(calls, ["loop.py"])
        self.assertEqual([p for p, text, _ in sources() if "import sqlite3" in text], ["store.py"])

    def test_nothing_deletes_the_users_rows(self):
        """[K3]"""
        for path, text, _ in sources():
            self.assertIsNone(re.search(r"delete\s+from|drop\s+table|replace\s+into", text, re.I), path)

    def test_no_pattern_matching_on_what_people_write(self):
        """[A4] Regular expressions are used only for web addresses of the app's own API."""
        self.assertEqual([p for p, _, tree in sources() for n in ast.walk(tree)
                          if isinstance(n, ast.Import) and any(a.name == "re" for a in n.names)], ["server.py"])

    def test_silent_handlers_are_reviewed(self):
        """[B5] Each one only tidies up after something already ended. A new one fails here until it is reviewed."""
        found = {}
        for path, _, tree in sources():
            for n in ast.walk(tree):
                if isinstance(n, ast.ExceptHandler) and len(n.body) == 1 and isinstance(n.body[0], ast.Pass):
                    found[path] = found.get(path, 0) + 1
        self.assertEqual(found, {"__main__.py": 1, os.path.join("tools", "proxy.py"): 4, os.path.join("tools", "chrome.py"): 4})

    def test_no_unused_functions(self):
        """[A3] Every function and class is named somewhere besides its own definition. Scripts count as users."""
        text = "".join(t for _, t, _ in sources())
        for name in os.listdir(os.path.join(os.path.dirname(ROOT), "scripts")):
            if name.endswith(".py"):
                with open(os.path.join(os.path.dirname(ROOT), "scripts", name), encoding="utf-8") as f:
                    text += f.read()
        called_by_python = {"log_message", "handle", "http_open", "https_open", "redirect_request"}
        for path, _, tree in sources():
            for n in ast.walk(tree):
                if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and not n.name.startswith(("h_", "do_", "__", "handle_")):
                    if n.name not in called_by_python:
                        self.assertGreater(len(re.findall(r"\b%s\b" % n.name, text)), 1, (path, n.name))

    def test_page_never_takes_text_as_markup(self):
        """[E5] What a model or a web page wrote is shown as text only."""
        for name in os.listdir(os.path.join(ROOT, "static")):
            with open(os.path.join(ROOT, "static", name), encoding="utf-8") as f:
                self.assertIsNone(re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function", f.read()), name)
