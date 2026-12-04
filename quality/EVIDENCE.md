# Quality evidence, level 1 (private build)

Checked 2026-12-04. The standard is QUALITY.md in the OpenJetty plan folder. 18 of 19 pass, 1 is open.
"Suite" is `./run-tests.sh` on the laptop, fake model, no network.

| Id | Result | Evidence |
|---|---|---|
| A2 | Pass | `tests/test_quality.py` test_boundaries |
| A4 | Pass | `tests/test_quality.py` test_no_pattern_matching_on_what_people_write. Links the user typed are matched exactly, which is format |
| A5 | Pass | The old empty-answer block and the old history pairing: `grep -rcF 'zip(history' agentcoreo/loop.py` prints 0 |
| A6 | Pass | `tests/test_quality.py` test_one_way_to_do_each_thing |
| B1 | **Open** | No type checker is installed; installing one is a download |
| B3 | Pass | `tests/test_figures.py` test_a_figure_keeps_its_basis: text, number, unit and basis each have a column |
| B5 | Pass | `tests/test_quality.py` test_silent_handlers_are_reviewed: 9 handlers, each read, each only tidies up. |
| C2 | Pass | Suite, 209 Python and 4 page tests, with Chrome tests on |
| F3 | Pass | `tests/test_loop.py`, "no tool named nope" |
| F4 | Pass | `tests/test_v3.py` test_no_means_nothing_is_sent, test_one_yes_sends_one_message_once |
| F5 | Pass | `tests/test_v3.py` test_one_yes_sends_one_message_once |
| H2 | Pass | `git ls-files` lists no env file; keys come from the environment or the keychain |
| I3 | Pass | Nothing to lock: standard library only |
| J1 | Pass | `tests/test_v8.py` ChangeLogTest; facts, skills and prices keep their old rows. One user, so no "who" |
| J2 | Pass | `python3 scripts/last_calls.py` prints size, time and cost; `tests/test_figures.py`. A call the service never reported tokens for is not listed |
| J4 | Pass | `tests/test_v5.py` test_warning_warns_and_never_stops |
| K1 | Pass | `python3 scripts/upgrade_check.py v1.0.0 v2.0.0 v4.0.0 v7.0.0`: 8 rows each, all kept, readable |
| K3 | Pass | `tests/test_quality.py` test_nothing_deletes_the_users_rows |
| M4 | Pass | No screen change in this step; the phone layout is the same page |

## Level 2, started

| Id | Result | Evidence |
|---|---|---|
| A1 | Pass | `ARCHITECTURE.md`; every file it names exists |
| B4 | Pass | `tests/test_tool_input.py`: every field of every tool. `tests/test_route_input.py`: every field of every route, and a new route fails until it is listed |
| B6 | Pass | `tests/test_service_faults.py`, `tests/test_v8.py` test_a_fault_inside_the_app_is_told_not_dropped |
| C1 | Pass | Fresh clone, empty environment, `./run-tests.sh` exits 0 (tests that start Chrome are skipped there) |
| C4 | Pass | `python3 scripts/break_check.py`: 4 deliberate breaks, each caught by a named test. First run, 12-04: 3 of 4; the fact test hid duplicates and was made stricter |
| F2 | Pass | `python3 scripts/tool_table.py` |
| J5 | Partial | `/health` answers and a hung model call ends with a clear message (`tests/test_service_faults.py`). There are no structured logs on standard output; tool runs and model calls are in the database |
| K2 | Pass | `UPGRADING.md`, `scripts/upgrade_check.py` |
| L1 | Pass | `quality/CLAIMS.md`, `tests/test_docs.py` |
| L4 | Pass | `tests/test_docs.py` |
| L5 | Partial | Links between files: `tests/test_docs.py`. Web addresses are not checked |
| L6 | **Open** | No `LICENSE`, no named maintainer, no address for security reports: the owner's choices |
