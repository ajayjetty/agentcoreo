"""Make a database with an older release, open it with this code, and compare every row. $0, no network.

python3 scripts/upgrade_check.py v1.0.0 v7.0.0
"""
import io
import os
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILL = """
import sys
from agentcoreo.store import Store
s = Store(sys.argv[1])
c = s.create_conversation("Plan")["id"]
s.add_message(c, "user", "hello")
s.add_message(c, "assistant", "", [{"id": "a", "name": "recall", "arguments": {}}])
s.add_message(c, "tool", "nothing", tool_call_id="a")
s.remember("user", "budget", value_number=2500, unit="USD")
s.remember("user", "budget", value_number=3000, unit="USD")
s.set_settings({"model": "one"})
s.log_tool_run(c, "recall", {}, "reads", "not_needed", True, "nothing")
s.close()
"""


def rows(path):
    import sqlite3
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE '%_fts%'")]
    out = {n: [dict(r) for r in db.execute('SELECT * FROM "%s"' % n)] for n in names}
    db.close()
    return out


def check(tag):
    with tempfile.TemporaryDirectory() as folder:
        code = subprocess.run(["git", "archive", tag], cwd=ROOT, capture_output=True, check=True).stdout
        tarfile.open(fileobj=io.BytesIO(code)).extractall(folder)
        path = os.path.join(folder, "old.sqlite3")
        subprocess.run([sys.executable, "-c", FILL, path], cwd=folder, check=True)
        before = rows(path)
        sys.path.insert(0, ROOT)
        from agentcoreo.store import Store
        store = Store(path)
        chat = store.list_conversations()[0]["id"]
        readable = len(store.messages(chat)) == 3 and store.recall("user")[0]["value_number"] == 3000
        store.close()
        after = rows(path)
        kept = all(len(after[t]) == len(old) and all(a[k] == b[k] for a, b in zip(after[t], old) for k in b)
                   for t, old in before.items())
        print("%s: %d rows, all kept: %s, readable: %s" % (tag, sum(map(len, before.values())), kept, readable))
        return kept and readable


if __name__ == "__main__":
    sys.exit(0 if all([check(t) for t in sys.argv[1:]]) else 1)
