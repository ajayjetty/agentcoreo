# Build 20: AgentCoreo next version

Updated 2026-12-05. Worktree `~/Desktop/Claude Projects/OpenJetty-work/builds/b20-agentcoreo-next`, branch
`build/b20-agentcoreo-next`, cut from `main` at fb67dcb. Private repo `ajayjetty/agentcoreo`. This build only adds this
file until the next version is approved; the product lane's files (STATUS.md, CHANGELOG.md, METRICS.md, code) are not touched here.

## Where it stands

| Item | State |
|---|---|
| Built | `main` is at **13.0.0** (da58781, then fb67dcb docs), not 12: the product lane shipped V13 on 12-05 |
| Fake-model tests | 272 Python and 4 page tests pass, Chrome tests included (12-05, at da58781, per METRICS.md) |
| Real-model test | 12 of 14 tasks as expected, 45 calls, $0.8654, Opus 5.5 (12-04 16:37) |
| Hand test | Not done by the owner (HAND-TEST.md, 6 cases) |
| This build | Scope only; no code yet. Nothing run in this turn (Mac over its memory limit) |

## What V12 and V13 do

- **V12 (12.0.0):** rename a chat from the window; add a fact or correct one in Memory, the old value kept.
- **V13 (13.0.0):** a saved chat is the whole record: times, steps and results, what was looked at, and every notice.
- Underneath (V1 to V11): a local assistant on 127.0.0.1 that asks before it changes anything; chat, files, web, commands,
  typed memory, documents (text, Word, RTF, OpenDocument, PDF), skills, goals, helpers, browser control, macOS sandbox
  for approved commands, cost shown with a warning that never stops, close and reopen with nothing deleted.

## Real-model failures on file

| Date | Failed task | Cause on file |
|---|---|---|
| 12-04 16:37 | Typed link | Service declined, category cyber, after reading the stand-in page (same on every run since 11-29) |
| 12-04 16:37 | Added document | No answer in 300 seconds; documents still unproven on a real model (one automatic retry added after V9, da81eae) |

## Proposed V14 (the next version; V13 is already taken)

Free to build and test on the fake model; none needs a download or a paid run to build.

1. **Real-model document task proven:** make the document case pass on a fake model with the retry added after V9 (da81eae), then hand the paid
   rerun to the controller (about $0.65 for 14 cases, per STATUS.md).
2. **Prompt caching measured:** record cache read and write tokens per call in the run file and METRICS.md, so the next paid
   run shows the saving instead of claiming it.
3. **Goal runs show their round count:** each round already waits for a yes; show "round N" on the card (no limit added; a limit needs the owner).
4. **Declined message kept out of what the model rereads, by the user's click:** a "leave this out" control on a declined
   message, the message kept and marked, never deleted.
5. **Closed chats and documents searchable on request:** search leaves them out as in V11; a choice to include them shows them marked as closed.
6. **Dates on old fact values:** the existing Earlier list in Memory shows when each old value was saved and replaced, read only.

Not proposed (needs the owner, listed in STATUS.md "Needs the owner"): fallback model, embedding search, type checker,
desktop window, schedulers, server mode, real Slack or Telegram send, rewording the typed-link test page.

## Tests

`cd <worktree> && "$HOME/Desktop/Claude Projects/OpenJetty-work/heavy-slots/run-heavy.sh" b20-tests nice -n 10 ./run-tests.sh`
(fake model, $0). Current count is the main branch's: 272 Python and 4 page tests.

## Decision (orchestrator, 12-05)

The AgentCoreo product lane builds V14, so only one lane writes AgentCoreo's files. The V14 list above is the plan of
record. This build is on hold and starts nothing until the orchestrator says so.

## Needs the owner

- Which of the six V14 items to build, and in what order (default: in the order listed).
