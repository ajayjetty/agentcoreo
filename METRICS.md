# Metrics

Every figure below comes from a run that can be repeated with the command given. A result that failed stays listed.

## Real-model tests

What working means for each task is written in [evals/README.md](evals/README.md) before a run, and never changed after it. The
model is Claude Opus 5.5, on the Anthropic API, and the approvals are answered by the script itself. Command:
`python3 scripts/real_model_test.py --real`; without `--real` it uses the fake model and costs nothing.

| Date | Tasks as expected | Model calls | Cost | Failed tasks, and why |
|---|---|---|---|---|
| 2026-11-29 | 4 of 5 | 17 | $0.2134 | Typed link: the service declined before any tool ran |
| 2026-12-03 | 7 of 8 | 27 | $0.3932 | Typed link: declined, category cyber, after reading the stand-in page |
| 2026-12-04 15:35 | 10 of 11 | 35 | $0.5220 | Typed link: declined again, same reason |
| 2026-12-04 16:37 | 12 of 14 | 45 | $0.8654 | Typed link: declined again. Added document: the request got no answer in 300 seconds |

The baseline is the first run. The typed-link task fails because its test page looks like data theft; a second link task on a
plain page passed on 2026-12-04. Documents have not yet been answered by a real model. Speed and cost per task: [PERFORMANCE.md](PERFORMANCE.md).

## Tests on the fake model

`AGENTCOREO_CHROME_TEST=1 ./run-tests.sh` runs everything with no network and no cost. Without the setting, the 19 tests that start
Chrome are skipped.

| Date | Version | Python tests | Page tests | Result |
|---|---|---|---|---|
| 2026-12-05 | 13.0.0 (da58781) | 272 | 4 | all pass, Chrome tests included |

## Other checks

| Check | Command | Last result |
|---|---|---|
| Deliberate breaks are caught | `python3 scripts/break_check.py` | 4 of 4 caught (12-04; the first run caught 3 of 4, and the weak test was made stricter) |
| Older data opens and every row is kept | `python3 scripts/upgrade_check.py v1.0.0 v7.0.0 v7.1.0` | all kept, readable (12-04) |
| Accessibility of every screen | `tests/test_access.py` | named controls, AA contrast in light and dark, fits a phone (12-05); the first run failed all three |
| Quality standard, private build | [quality/EVIDENCE.md](quality/EVIDENCE.md) | 18 of 19 pass; the type checker needs a download |
