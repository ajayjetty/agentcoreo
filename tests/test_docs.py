"""The documents stay true to the code."""
import os
import re
import subprocess
import sys
import unittest

from agentcoreo.keys import ENV
from scripts.real_model_test import CASES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = [n for n in os.listdir(ROOT) if n.endswith(".md")]


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


class DocsTest(unittest.TestCase):
    def test_every_readme_claim_has_a_proof(self):
        """[L1]"""
        readme = read("README.md")
        tools = readme.split("## What it can do")[1].split("\n## ")[0]
        safety = readme.split("## Safety")[1].split("\n## ")[0]
        claims = [r.split("|")[1].strip() for r in re.findall(r"^\| .*", tools, re.M)][1:] + re.findall(r"^- (.*)", tools + safety, re.M)
        rows = [(r.split("|")[1].strip(), r.split("|")[2]) for r in re.findall(r"^\| .*", read("quality", "CLAIMS.md"), re.M)][1:]
        for claim in claims:
            self.assertEqual(len([c for c, _ in rows if claim.startswith(c)]), 1, claim)
        self.assertEqual(len(rows), len(claims))
        tests = "".join(read("tests", n) for n in os.listdir(os.path.join(ROOT, "tests")) if n.endswith(".py"))
        for _, proof in rows:
            named = re.findall(r"test_\w+", proof)
            self.assertTrue(named, proof)
            for name in named:
                self.assertIn("def %s(" % name, tests)

    def test_every_setting_is_in_the_readme(self):
        """[L4]"""
        options = subprocess.run([sys.executable, "-m", "agentcoreo", "--help"], cwd=ROOT, capture_output=True, text=True).stdout
        for name in set(re.findall(r"--[a-z-]+", options)) - {"--help"} | set(ENV.values()):
            self.assertIn(name, read("README.md"))

    def test_links_to_files_work(self):
        """[L5] Links inside the repo. Web addresses are not opened."""
        for doc in DOCS:
            for target in re.findall(r"\]\(([^)#]+)", read(doc)):
                if "://" not in target:
                    self.assertTrue(os.path.exists(os.path.join(ROOT, target)), (doc, target))

    def test_every_real_model_task_is_described(self):
        """[D1]"""
        for name, _, _ in CASES:
            self.assertIn("| %s |" % name, read("evals", "README.md"))
