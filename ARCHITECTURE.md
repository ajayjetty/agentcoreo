# How AgentCoreo is put together

One Python process, standard library only. It listens on 127.0.0.1 and keeps everything in one SQLite file.

**A message, start to finish**

1. `agentcoreo/static/app.js` sends what you typed.
2. `agentcoreo/server.py` checks the request came from your own window and starts the turn.
3. `agentcoreo/loop.py` saves the message and calls the model. This is the only place that does.
4. `agentcoreo/providers/base.py` and the adapters beside it speak to each model service.
5. When the model asks for a tool, `agentcoreo/loop.py` checks the request against the tool's declared fields.
6. A tool that changes something waits in `agentcoreo/approval.py` until you say yes. No, or Stop, means it does not run.
7. The result goes back to the model, until it answers.

**Where things are**

| What | File |
|---|---|
| Starting the app, keeping the data private | `agentcoreo/__main__.py` |
| All stored data, and every write to it | `agentcoreo/store.py` |
| Keys (environment or macOS keychain, never the database) | `agentcoreo/keys.py` |
| What every tool declares | `agentcoreo/tools/base.py` |
| The list of tools | `agentcoreo/tools/__init__.py` |
| Commands and their sandbox | `agentcoreo/tools/shell.py` |
| The browser, and the proxy that refuses private addresses | `agentcoreo/tools/chrome.py`, `agentcoreo/tools/proxy.py` |
| Code rules checked on every test run | `tests/test_quality.py` |

Adding a tool: one file in the tools folder, one entry in the list of tools. If it changes anything, declare it `CHANGES` and it asks.
