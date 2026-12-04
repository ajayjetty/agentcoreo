# Changing AgentCoreo

- Start with [ARCHITECTURE.md](ARCHITECTURE.md).
- Write the failing test first and commit it, then the fix. Run `./run-tests.sh`: no network, no cost.
- Python standard library only. No packages, no build step.
- Anything that changes something, or leaves the computer, waits for the user's yes.
- The model reads; code never decides by matching words. `tests/test_quality.py` checks this and the other code rules.
- Never delete a user's data: close it or mark it replaced.
- A new claim in the README needs its proof in `quality/CLAIMS.md`.
