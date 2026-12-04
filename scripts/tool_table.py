"""Print every tool the model is given and when it asks, from the code itself."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agentcoreo.tools import ALL_TOOLS, CHANGES  # noqa: E402

for t in ALL_TOOLS:
    print("%-18s %s" % (t.name, "always asks" if t.kind == CHANGES else "sometimes asks" if t.asks_for else "reads, does not ask"))
