"""Print speed and cost per case from a saved real-model result. Reads the file only; calls nothing.

python3 scripts/performance.py test-results/real-20261203-105930.json
"""
import json
import statistics
import sys

with open(sys.argv[1], encoding="utf-8") as f:
    run = json.load(f)
calls = [c["seconds"] for case in run["cases"] for c in case["calls"]]
print("%s, started %s: %d calls, median %.1f s, slowest %.1f s, $%.4f a call on average\n" % (
    run["model"], run["started"], len(calls), statistics.median(calls), max(calls), run["cost"] / len(calls)))
print("| Case | Model calls | Model time | Cost |\n|---|---|---|---|")
for case in run["cases"]:
    print("| %s | %d | %.1f s | $%.4f |" % (case["case"], len(case["calls"]), sum(c["seconds"] for c in case["calls"]), case["cost"]))
