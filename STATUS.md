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
  red state) and none do now. Remaining: an approved command has the user's full rights; saved memory can be
  steered by text the model reads (remember does not ask); keychain items are readable by programs run as the user.
- **Next:** nothing left in the planned scope that is not blocked. Waiting on the owner: a real-model run, and whether
  any item in the PLAN.md section 8 table should be unblocked.
- **Rules:** repo stays private; no paid model calls without showing the cost first; never copy row-bot code.
