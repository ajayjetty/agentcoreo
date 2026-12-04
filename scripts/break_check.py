"""Break the code on purpose, in a copy, and see the named test fail. $0, no network. Exit 0: every break was caught."""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BREAKS = [
    ("The gate takes a no for a yes", "agentcoreo/approval.py", 'return bool(item["approved"])', "return True",
     "tests.test_v3.V3ToolsTest.test_no_means_nothing_is_sent"),
    ("Any program may call the app", "agentcoreo/server.py", "if not secrets.compare_digest(given, app.access_key.encode(\"utf-8\")):",
     "if False:", "tests.test_security"),
    ("File tools leave the workspace", "agentcoreo/tools/base.py", "if target != root and not target.startswith(root + os.sep):",
     "if False:", "tests.test_tools"),
    ("A replaced fact is still current", "agentcoreo/store.py", "SELECT * FROM facts WHERE replaced_by IS NULL AND closed_at IS NULL",
     "SELECT * FROM facts WHERE closed_at IS NULL", "tests.test_store.StoreTest.test_fact_replacement_keeps_old_row"),
]
caught = 0
for what, path, old, new, test in BREAKS:
    with tempfile.TemporaryDirectory() as folder:
        for part in ("agentcoreo", "tests", "scripts"):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(folder, part))
        file = os.path.join(folder, path)
        with open(file, encoding="utf-8") as f:
            text = f.read()
        if text.count(old) != 1:
            sys.exit("The line to break is not there any more: " + old)
        command = [sys.executable, "-W", "ignore", "-m", "unittest", test]
        if subprocess.run(command, cwd=folder, capture_output=True).returncode != 0:
            sys.exit("%s fails before anything is broken" % test)
        with open(file, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new))
        ok = subprocess.run(command, cwd=folder, capture_output=True).returncode != 0
        caught += ok
        print("%s: %s by %s" % (what, "caught" if ok else "NOT caught", test))
sys.exit(0 if caught == len(BREAKS) else 1)
