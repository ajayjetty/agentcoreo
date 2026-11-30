# AgentCoreo status

Updated 2026-11-29.

- **What it is:** a local AI assistant that asks before it changes anything. Private repo
  `ajayjetty/agentcoreo`; folder `~/Desktop/Claude Projects/AgentCoreo`.
- **Done:** V1 as scoped in PLAN.md section 3. Python 3.9+ standard library only, no build step.
  39 tests pass on a fake model (`python3 -m unittest discover -s tests -t .` and
  `node --test tests/js/sse.test.mjs`).
- **Not yet done:** a run against a real model (needs an API key or Ollama); the 5 cases in HAND-TEST.md.
- **V2 started:** chat search (sidebar box, `/api/search`, SQLite full-text; older databases are indexed on open).
- **Fixed 11-29:** closing the window while a yes or no was waiting was not noticed; it now counts as no within seconds.
- **Known limits:** the approval card has not been seen in a browser (covered by server tests only); fetch_page
  and web_search run without asking and can reach any address, including this computer's own; after Stop, read
  tools already requested in the same step still run.
- **Next:** document upload and search. Also hand tests with a real model, then V2 (PLAN.md section 8).
- **Rules:** repo stays private; no paid model calls without showing the cost first; never copy row-bot code.
