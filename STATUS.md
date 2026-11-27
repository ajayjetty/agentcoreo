# AgentCoreo status

Updated 2026-11-27.

- **What it is:** a local AI assistant that asks before it changes anything. Private repo
  `ajayjetty/agentcoreo`; folder `~/Desktop/Claude Projects/AgentCoreo`.
- **Done:** V1 as scoped in PLAN.md section 3. Python 3.9+ standard library only, no build step.
  35 tests pass on a fake model (`python3 -m unittest discover -s tests -t .` and
  `node --test tests/js/sse.test.mjs`).
- **Not yet done:** a run against a real model (needs an API key or Ollama); the 5 cases in HAND-TEST.md.
- **Next:** hand tests with a real model, then V2 (PLAN.md section 8).
- **Rules:** repo stays private; no paid model calls without showing the cost first; never copy row-bot code.
