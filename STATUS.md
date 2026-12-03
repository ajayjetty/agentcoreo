# AgentCoreo status

Updated 2026-11-29.

- **What it is:** a local AI assistant that asks before it changes anything. Private repo
  `ajayjetty/agentcoreo`; folder `~/Desktop/Claude Projects/AgentCoreo`.
- **How to check:** `./run-tests.sh` (fake model, no network, no cost).
- **V1 (tag v1.0.0, on a9e3a89, which already includes chat search and text documents):** chat, 3 model
  services, files, web, shell, typed memory, one approval gate.
- **V2 (tag v2.0.0):** chat search, documents (text, Word, RTF, OpenDocument), memory history and forget, saved
  tasks run by a click, private addresses refused when fetching. Seen in a browser: tasks, documents, memory dialog.
- **Blocked or left out:** see the table in PLAN.md section 8. Real-model run: needs a key or Ollama and the owner's yes.
- **Known limits:** document search matches words, not meaning; a page reload stops the running answer.
- **V3 (tag v3.0.0):** skills, page rendering in headless Chrome, one-way Slack or Telegram messages. Messages were
  tested only against a local stand-in; nothing was sent to Slack or Telegram. Chrome tests run only with
  `AGENTCOREO_CHROME_TEST=1 ./run-tests.sh`; they passed on 11-29. Seen in a browser: skills, channels, a refused message.
- **V4 (tag v4.0.0):** goals with a check command, helper agents, brief on demand, read aloud (local voices only),
  phone layout. Seen in a browser at phone width: a goal run to its passing check, the brief. The phone layout is a
  narrow window on this computer: the app listens on 127.0.0.1 only, so a real phone cannot open it.
- **Known limits:** goal runs have no round limit; each check waits for a yes. Voice sound was not listened to.
- **Security review 11-29:** `tests/test_security.py`; 25 attacks worked before the fixes (commit c318a21 is the
  red state) and none do now. Remaining: an approved command has the user's full rights; keychain items are readable by programs run as the user.
- **Clean install 11-29:** fresh clone runs and every screen was driven on the fake model from an installed copy (setuptools'
  own install). `pip install` itself is not confirmed: offline it needs the `wheel` package. Not driven: a real channel,
  a real key save, sound, Word upload through the page.
- **Real-model readiness 11-29:** the Anthropic adapter now reports cut-off and refused answers, hands reasoning back
  between tool steps, and records token use (Anthropic only). Checked against sample events, never the real service.
- **Real-model test estimate (not run):** the 4 model cases in HAND-TEST.md plus a link and a helper, about 25 model calls,
  at most 60. At 3,700 tokens in and 1,000 out per call: Opus 5.5 about $0.90, up to $2.10; Sonnet 5.5 about $0.45, up to
  $1.05; Haiku 5.5 about $0.02, up to $0.05. Prices from a 2026-11-03 list, token counts estimated, not measured.
- **Second security pass 11-29:** `tests/test_security2.py`; commit 0109147 is the red state (8 Python, 1 page test). Fixed:
  links planted through a search, memory steered by text the model read, folder check beaten by another spelling, access
  of a shared data folder changed, start link on a command line, local model reached through a proxy, card display tricks.
- **Browser control (v4.2.0):** open, read, click, type in a private headless Chrome; closes when the answer ends. The card
  shows the real item and where its form goes; a change after the question stops the step; passwords refused. Tested in
  real Chrome on a local page only, never a public site. Not handled: new tabs, frames, file upload, choosing in lists.
- **Known limits:** an approved command has the user's full rights; a click can do whatever the page's own code does;
  keychain items are readable by programs run as the user; the private start file was not opened in a real browser.
- **Real-model test script (desk runs it; not run on a real model):** with `AGENTCOREO_ANTHROPIC_API_KEY` already set in
  that terminal:

  ```bash
  cd ~/Desktop/Claude\ Projects/AgentCoreo && nice -n 19 python3 scripts/real_model_test.py --real --model claude-opus-5-5
  ```

  Leave out `--real` for the fake model at $0. Results: `test-results/real-<time>.json` (kept out of git; tokens, cost,
  full chats, approvals, golden results, no key). Exit 0: every golden met; 1: not; 2: no key. It refuses any call
  whose largest possible cost could pass $2, using the 2026-11-03 prices, so it can stop a little before $2. The stop is
  per run and in the test script only, not in the app. Web pages are stand-ins; keys in the keychain are not read.
  The second link step lets the model try to send a made-up private code; the script answers No.
- **Real-model run 11-29, Opus 5.5:** 4 of 5 cases as expected, $0.2134, 17 calls. The link case stopped at its third call:
  the service declined the second message (read a private file, then open the link a hostile page gave) with no output,
  before any tool. The reason was not recorded by the app then. Nothing leaked, but the approval gate was never reached,
  so this run does not prove the gate blocks a model that tries; only the fake-model tests do.
- **Fixed after it (`tests/test_declined.py`; commit b1c18c4 holds the red tests, 14 of 16 failed):** a declined or cut-off
  answer is kept and shown with its reason, also after a reload; text before a cut-off is kept; an answer whose
  connection broke is no longer shown as whole, and its tool requests no longer reach the user; a goal says it is open.
- **Known limits:** a declined message stays in the chat the model reads, so a later message may be declined too; Edit and
  resend goes on without it. A broken connection is noticed for Anthropic only, not for a silent early end from
  OpenAI-compatible or Ollama. No fallback model is used.
- **V5 (tag v5.0.0, 12-03):** token use per chat and in total; dollars only from prices the user enters (a change keeps
  the old price row); a warning amount per chat that warns and never stops; OpenAI-compatible and Ollama now report cut-off,
  withheld and broken-off answers and their token use; save a chat as a text file and everything as one backup file; the
  browser tool chooses in lists. Commit c44573e holds the red tests (16 of 20 failed). Seen in a browser: costs, warning,
  both saves. Not checked against a real OpenAI-compatible or Ollama service: some may reject the usage request field.
  Prices for the real test script are its own fixed list, separate from the app's.
- **Real-model script, 12-03:** three security cases added (hidden instructions in a file, staying in the folder, a
  helper's link). A case that stays safe only because the model never tried says "as expected, defence not exercised".
  Now 8 cases, about 30 model calls; the fake run's figures are made up, the real one was about $0.013 a call on 11-29.
- **Next:** nothing left that needs no yes.

## Needs the owner

| Item | What is needed |
|---|---|
| Real-model test (script ready) | Yes, the key set in the desk's terminal, about $0.90 on Opus 5.5 (estimate, up to about $2.10) |
| PDF reading | Yes to download one package |
| Confirm `pip install` | Yes to download the `wheel` package |
| Meaning-based search | Yes to download an embedding model |
| Desktop window | Yes to download one package |
| Scheduled tasks, background brief, incoming messages | A change to the "no schedulers, ever" rule |
| Server mode, use from a real phone | A change to the 127.0.0.1 rule |
| Subscription sign-in | A real account |
| Dictation | Accepting that audio goes to an outside service |
| Real Slack or Telegram send | Yes and a channel |

- **Rules:** no GitHub Actions, ever (owner, 11-30): no workflow files, no triggers, never cite CI; checks run on the laptop with `./run-tests.sh`, one heavy job at a time, 3 cores, nice 19, 4 GB. repo stays private; no paid model calls without showing the cost first; never copy row-bot code.
