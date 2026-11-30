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
- **Next:** V3.
- **Rules:** repo stays private; no paid model calls without showing the cost first; never copy row-bot code.
