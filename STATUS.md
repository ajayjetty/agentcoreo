# AgentCoreo status

Updated 2026-11-29.

- **What it is:** a local AI assistant that asks before it changes anything. Private repo
  `ajayjetty/agentcoreo`; folder `~/Desktop/Claude Projects/AgentCoreo`.
- **Done:** V1 as scoped in PLAN.md section 3. Python 3.9+ standard library only, no build step.
  42 tests pass on a fake model (`python3 -m unittest discover -s tests -t .` and
  `node --test tests/js/sse.test.mjs`).
- **Not yet done:** a run against a real model (needs an API key or Ollama); the 5 cases in HAND-TEST.md.
- **V2 started:** chat search (sidebar box, `/api/search`, SQLite full-text; older databases are indexed on open).
- **Fixed 11-29:** closing the window while a yes or no was waiting was not noticed; it now counts as no within seconds.
- **Documents (V2):** add UTF-8 text files in the app; `search_documents` and `read_document` tools. Word search
  only: no meaning-based (embedding) search and no PDF or Word files, both need packages.
- **Fixed 11-29:** after Stop, tools still waiting in the same step do not run.
- **Seen in a browser (fake model):** approval card and Yes, document add and refusal, chat search.
- **Known limits:** fetch_page runs without asking and can reach any address, including this computer's own.
- **Next:** scheduled tasks, then memory view (PLAN.md section 8); hand tests with a real model.
- **Rules:** repo stays private; no paid model calls without showing the cost first; never copy row-bot code.
