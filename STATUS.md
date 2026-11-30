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
- **Known limits:** public pages are fetched without asking, so a link the model writes can carry text outward;
  document search matches words, not meaning; a page reload stops the running answer.
- **V3 (tag v3.0.0):** skills, page rendering in headless Chrome, one-way Slack or Telegram messages. Messages were
  tested only against a local stand-in; nothing was sent to Slack or Telegram. Chrome tests run only with
  `AGENTCOREO_CHROME_TEST=1 ./run-tests.sh`; they passed on 11-29. Seen in a browser: skills, channels, a refused message.
- **Known limit:** a page opened in Chrome is blocked from the usual local addresses by pattern, not by every possible route.
- **Next:** V4.
- **Rules:** repo stays private; no paid model calls without showing the cost first; never copy row-bot code.
