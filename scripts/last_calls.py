"""Print every measured model call: size, time, cost. Reads the app's own database.

python3 scripts/last_calls.py            (or the path of a database)
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agentcoreo.store import Store  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/.agentcoreo/agentcoreo.sqlite3")
if not os.path.exists(path):
    sys.exit("No database at %s" % path)
for c in Store(path).last_calls():
    print("%s  %s  %d in  %d out  %s  %s" % (
        time.strftime("%Y-%m-%d %H:%M", time.localtime(c["created_at"])), c["model"] or c["provider"],
        c["input_tokens"] + c["cache_write_tokens"] + c["cache_read_tokens"], c["output_tokens"],
        "time not measured" if c["seconds"] is None else "%.1f s" % c["seconds"],
        "no price entered" if c["usd"] is None else "$%.4f" % c["usd"]))
