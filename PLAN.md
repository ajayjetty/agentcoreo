# AgentCoreo: plan (Phase 1, study and plan only)

Written from scratch. Row-bot (the product we compare against, Apache 2.0) was read to learn what it does; no code is copied.
Study copy: `~/Desktop/Claude Projects/RowBot-study/row-bot` at commit b5259ba (2026-11-27), read only.

## V1 build note (2026-11-27)

V1 is built. The Mac it was built on has Python 3.9.6 and nothing else installed, and no installs were
allowed, so V1 uses only the Python standard library: `http.server` instead of FastAPI, server-sent
events instead of WebSocket, `unittest` instead of pytest, and a plain JavaScript page with no build
step instead of React + Vite. Scope is unchanged. Zero runtime dependencies.

## 1. What row-bot is, measured

Local-first desktop AI assistant: chat, memory as a knowledge graph, tools (files, browser,
shell, Gmail, calendar, search), agents and goals, channels (Telegram, Slack, Discord,
WhatsApp, SMS), voice, a designer, a developer mode, proactive nudges. Python backend
(FastAPI + LangChain/LangGraph), React + Vite frontend, pywebview desktop shell.

Lines of code (tracked files, no node_modules, lockfiles, dist or minified files; counted with `wc -l`):

| Part | Lines |
|---|---|
| Python app (`src/row_bot`, 865 files, 149 top-level Python files) | 415,950 |
| Frontend app (`frontend/src`, TS/TSX) | 193,570 |
| Frontend tests | 168,980 |
| Python tests (`tests`, 1,308 files) | 319,976 |
| Scripts, installer, contracts | about 30,000 |
| CSS | 42,972 |
| **Total code** | **about 1.17 million** |

Largest single files: `api/v1/routes.py` 12,940, `api/v1/schemas.py` 12,341, `agent.py` 10,540,
`tasks.py` 5,215, `agent_orchestrator.py` 4,570, `launcher.py` 4,502.

Dependencies: 49 direct Python packages in `pyproject.toml` (every LangChain provider package,
four search libraries, pywebview, pystray, pyobjc, keyring, APScheduler); 295 pinned packages in
`requirements.txt` (which includes every optional extra, so a base install is smaller); optional voice adds torch, funasr, modelscope, faster-whisper, pipecat.
21 frontend runtime dependencies.

Install: Windows installer, macOS DMG, Linux `curl | bash`, Docker, or a Railway one-click
host. From source it needs Python 3.12 or 3.13 and `uv`.

Local run attempt: not run. This Mac has Python 3.9.6 and no `uv`; the app requires 3.12+.
Getting there means downloading a new Python, `uv` and its packages, which was not done
without the owner's yes. So the first break point is the Python version floor.

## 2. Row-bot's real problems, with evidence

1. **Size and sprawl.** 1.17M lines for a personal assistant; 149 top-level Python files; single files
   over 10,000 lines (`routes.py`, `schemas.py`, `agent.py`). Very hard for an outside contributor
   to change one thing safely.
2. **Regex decides meaning.** 667 `re.compile` calls in app code. Example: `evolution.py:1018`
   `_looks_like_system_maintenance` blocks skill proposals by matching words, which is open issue
   #632 (legitimate IT automation skills blocked as a false positive).
3. **Install weight and friction.** Python 3.12+ floor, 49 direct dependencies (295 pinned with all optional extras),
   whole LangChain provider zoo installed for everyone, torch for voice. Linux install is
   `curl | bash`. Hosted option bills $5 to $10 a month on Railway.
4. **Provider sign-in breakage.** Open issue #469: Claude subscription sign-in failed because the
   token URL pointed at a retired host. Main no longer has that URL, but the issue is still open,
   and the subscription OAuth paths (Claude, Codex, Grok) are fragile by nature.
5. **Large attack surface.** Shell, filesystem, browser, computer use, Gmail, five chat channels,
   an optional LAN listen mode on `0.0.0.0` (the default is `127.0.0.1`) (`access/access_routes.py:26`), 123 places that start
   a subprocess (none use `shell=True`). Safety rests on an approval policy layer that is spread over many modules
   (`approval_policy.py`, `approval_rules.py`, `approval_review.py`, `tools/approval_gate.py`).
6. **Open backlog of unfocused feature requests.** 16 open issues (60 closed), most are broad
   feature asks (#213 Creativity Kits, #155, #92, #86, #74) with no clear owner.
7. **Docs mixed with planning files.** `docs-content` holds internal checklists
   (`LANDING_PAGE_OVERHAUL_PLAN.md`, `review-status.md`) next to user docs.

Top 5 for us to beat: size, regex-decides-meaning, install weight, provider sign-in fragility,
attack surface.

## 3. V1: a small first version that works

One person, one machine, one window.

- Chat with streaming, conversation list, fork and edit a message.
- Models: Anthropic API key, OpenAI-compatible endpoint (covers OpenRouter, LM Studio, vLLM),
  and Ollama. One provider adapter interface, no LangChain.
- Memory: typed facts in SQLite (entity, attribute, typed value), written by the model through a
  tool call, read back by SQL. No regex classification anywhere.
- Tools (6): read files in a chosen folder, write files in that folder, web search, fetch a page,
  run a shell command, remember/recall facts.
- Approval: one gate. Every tool declares `reads` or `changes`; every `changes` call waits for a
  yes in the window. One file, one policy.
- Local only: binds `127.0.0.1`, keys in the OS keychain.
- Install: `pipx install` or a single binary; under 25 direct dependencies.

Not in V1: channels, voice, browser automation, computer use, designer, agents/goals,
proactive nudges, mobile.

## 4. Architecture

```
web UI (React + Vite, served by the backend)
   | WebSocket stream + small REST
backend (Python 3.12, FastAPI)
   ├─ loop/        the agent loop: model -> tool calls -> approval -> results -> model
   ├─ providers/   anthropic, openai_compat, ollama (one interface)
   ├─ tools/       one file per tool, typed input schema, reads/changes flag
   ├─ approval/    the single gate
   ├─ store/       SQLite: conversations, messages, facts (typed columns), tool runs
   └─ api/         routes split by area, none over 800 lines
```

Rules for our code: no file over 800 lines; the model decides meaning, code stores typed facts;
every tool run logged with inputs, result and who approved it.

## 5. What we fix compared with row-bot

| Row-bot | AgentCoreo |
|---|---|
| 1.17M lines, 10k-line files | about 13k lines in V1, 800-line file cap |
| Regex filters decide what things mean | Model decides, code stores typed values |
| LangChain plus every provider package | Own thin provider interface, 3 adapters |
| 49 direct deps, torch optional | under 25 direct deps |
| Approval logic in 4+ modules | One gate, one file |
| LAN mode and 5 channels in core | Loopback only in V1; channels are V3 plugins |
| Planning files in docs | User docs only in the repo |

## 6. V1 size estimate by part

Basis: row-bot's comparable parts, scaled to the V1 scope (row-bot app code is about 610k lines;
the 2% scope share used here is a judgment, not a measurement).

| Part | Lines |
|---|---|
| Agent loop and streaming | 1,200 |
| Providers (3) | 1,000 |
| Tools (6) and gate | 1,500 |
| Store and migrations | 1,000 |
| API | 1,000 |
| Frontend (chat, list, approval card, settings) | 4,500 |
| Tests (Python and frontend) | 3,000 |
| Install, packaging | 300 |
| **Total** | **about 13,500** |

## 7. Build time

About one week for V1 as scoped above: 2 days backend loop, providers, store; 1 day tools and
gate; 2 days frontend; 1 day packaging, tests, a real run on this Mac. It holds only if scope
stays at section 3. Model calls during the build use a local model or the owner's approved key.

## 8. V2 to V4 scope

Every version keeps: one approval gate, 127.0.0.1 only, standard library only, no regex deciding meaning.

- **V2, knows your things:** chat search; documents (text, plus Word, RTF and OpenDocument on macOS);
  memory view with history and forget (rows are closed, never deleted); saved tasks run by a click;
  page fetching refuses addresses on this computer or private network.
- **V3, reaches further:** skills (reusable instructions, written by the user or proposed by the model
  through the gate); rendering of pages that need JavaScript (headless Chrome, asks first); sending one
  message to Slack or Telegram, only after a yes on the exact text.
- **V4, works toward a result:** goals with a check command that must pass; delegating a piece to a
  helper agent through the same gate; a brief shown on demand; read aloud; phone layout.

- **V5, knows what it costs and keeps your work (12-03):** token use per chat and in total, with dollars only from
  prices the user enters, and an optional warning amount that warns and never stops; OpenAI-compatible and Ollama
  answers that were cut off, filtered or broken off are reported like Anthropic ones, with their token use; a chat can be
  saved as a text file, and everything as one backup file; the browser tool can choose an option in a list, behind the gate.

- **V6, approved commands stay in their folder (12-04):** on macOS an approved command can change files only inside the
  workspace (and its own temporary folder), using the sandbox built into macOS; reading, the network and programs work as
  before. On by default; Settings can give commands the user's full rights again. Every command card says which. On other
  systems the card says commands have full rights.

- **V7, commands without the network (12-04):** a Settings switch takes the network away from approved commands and goal
  checks on macOS, so a command cannot send what it reads anywhere. Off by default, so nothing changes until the user
  turns it on; every command card says whether the command may use the network.

- **V8, careful with your files (12-04):** find text in the workspace's files; change part of a file, with the exact text
  removed and added on the card; every file AgentCoreo replaces is kept first, and a click under Files puts it back. Files changed by
  approved commands are not kept: those run outside the file tools, and the README says so.

- **V9, reads more (12-04):** PDF files, with the reader built into macOS, shut off from the network and from writing; PDF and
  Word files in the workspace; document search gives the passages with the most of the words, and says when none has all.

- **V10, commands stay out of your home folder (12-04):** a Settings switch (off by default) stops approved commands and goal checks
  on macOS from reading the rest of the home folder and other programs' temporary folders; the workspace, system files and programs
  still work. Every command card says what the command may read.

- **V11, tidy up (12-05):** close a chat or a document and reopen it under Closed. Nothing is deleted; a closed one is left out of
  the list, searches and the model's tools until it is reopened.

- **V12, you are in charge (12-05):** rename a chat from the window; add a fact or correct one in Memory, the old value kept.

- **V13, the whole record (12-05):** a saved chat holds every message with its time, each step and its result, what was looked
  at, and every notice, including unfinished answers.

Not built, and why:

| Item | Reason |
|---|---|
| Scheduled tasks, timed or background brief, polling channels for incoming messages | Owner rule: no schedulers, ever |
| Server mode | Contradicts the 127.0.0.1 rule |
| Meaning-based search | Needs an embedding model download |
| Desktop shell | Needs packages |
| Subscription sign-in | Needs a real account; row-bot shows these flows break |
| Dictation | Chrome sends the audio to an outside service |
| Signing in, new tabs, frames and uploads in the browser tool | Passwords are never typed; the rest not attempted |

## Corrections (2026-11-29)

The first version of this plan gave 52 direct dependencies, 300 pins, 178 modules and 459 subprocess
sites. Recounted: 49, 295 (with all extras), 149, and 123. Row-bot was never installed or run by us, so
"install friction" is read from its files, not experienced. Issue #469 was checked by text search only.
