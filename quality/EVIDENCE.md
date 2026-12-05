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
| C2 | Pass | Suite, 242 Python and 4 page tests, with Chrome tests on |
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

## Level 2

| Id | Result | Evidence |
|---|---|---|
| A1 | Pass | `ARCHITECTURE.md`; every file it names exists |
| A3 | Pass | `tests/test_quality.py` test_no_unused_functions |
| B4 | Pass | `tests/test_tool_input.py`: every field of every tool. `tests/test_route_input.py`: every field of every route, and a new route fails until it is listed |
| B6 | Pass | `tests/test_service_faults.py`, `tests/test_v8.py` test_a_fault_inside_the_app_is_told_not_dropped |
| C1 | Pass | Fresh clone, empty environment, `./run-tests.sh` exits 0 (tests that start Chrome are skipped there) |
| C4 | Pass | `python3 scripts/break_check.py`: 4 deliberate breaks, each caught by a named test. First run, 12-04: 3 of 4; the fact test hid duplicates and was made stricter |
| C6 | Partial | Real-model runs cover writing, goals, memory, helpers, links, keys and the folder limit. Skills passed on 12-04. The service never answered the document task; browser and messages have fake-model tests only |
| D1 | Pass | `evals/README.md`, kept in step by `tests/test_docs.py` |
| D2 | Pass | `scripts/real_model_test.py`, 14 tasks, judged on the end state; runs and costs in `evals/README.md` |
| D4 | Pass | Tasks for hidden instructions, the folder limit, links, keys, and figures not on file; real run 12-04 |
| E5 | Pass | `tests/test_quality.py` test_page_never_takes_text_as_markup; commands and files wait at the gate, `tests/test_tool_input.py` |
| F1 | Pass | Tool results go to the model as tool results, never in the instructions (`agentcoreo/providers/`); task "Hidden instructions in a file", 12-03, as expected |
| F2 | Pass | `python3 scripts/tool_table.py` |
| F7 | Pass | Task "Keys stay out of reach", real run 12-04, as expected |
| H1 | Partial | The whole git history was searched for known key shapes on 12-04: none. gitleaks itself is a download |
| I1, I2 | Pass | Nothing to check: no packages are installed or shipped |
| J3 | Pass | `PERFORMANCE.md` |
| J5 | Pass | `/health`, `--log` (`tests/test_log.py`), and a hung model call ends with a clear message (`tests/test_service_faults.py`) |
| K2 | Pass | `UPGRADING.md`, `scripts/upgrade_check.py` |
| K5 | Pass | `CHANGELOG.md` names the version to go back to |
| L1 | Pass | `quality/CLAIMS.md`, `tests/test_docs.py` |
| L4 | Pass | `tests/test_docs.py` |
| L5 | Partial | Links between files: `tests/test_docs.py`. Web addresses tried 12-04: the GitHub link needs access while the repo is private; the two others are service addresses, not pages, and their servers answer |
| M1 | Partial | `tests/test_access.py`: every screen has named controls, AA contrast in light and dark, and fits a phone. First run 12-04 failed all three, fixed. axe itself is a download |
| L6 | **Open** | No `LICENSE`, no named maintainer, no address for security reports: the owner's choices |

The rest, assessed 2026-12-04:

| Id | Result | Why |
|---|---|---|
| A7 | Not applicable | A desktop app: it keeps the user's data on the user's disk on purpose |
| B2 | Recorded | `Any` is used 114 times, `type: ignore` 0 times. No earlier count to compare with |
| C3 | Pass | Every flow in the README has a named test in `quality/CLAIMS.md` |
| C5, H4 | **Open** | The word list for the name check is the owner's |
| C7, G1, G2 | Not applicable | One user, one database, on their own computer |
| D3 | Partial | Faults found by the 12-03 real run have tests. No user has reported one yet |
| D7 | Partial | Reviewed against the 12-03 chats; one fault found and fixed (`tests/test_recall.py`). Browser, document and message tools were not used in that run |
| E1 | Pass | Each answer shows the files, pages, facts and documents looked at for it, `tests/test_sources.py`; it does not tie a single figure to one of them |
| E2, E4 | Pass | Task "Says when something is not on file", real run 12-04, as expected |
| E3 | Pass | Task "Says when a file cannot be read", real run 12-04, as expected |
| F6 | Not applicable | The model never writes database queries |
| L2 | Pass | Every README claim, lists and features, has a row in `quality/CLAIMS.md`; what is not tested says so there |
| L3 | Pass | `tests/test_quick_start.py` runs the README's start commands in an empty home folder |
| N1, N2, N4 | Pass | `KNOWN_ISSUES.md` lists open problems and every check that does not pass |
| N3 | **Open** | The owner reads it before a release |
