# Speed and cost

Measured, not estimated. Model time is the wait for the model service; a person's time to answer a card is not in it.
Prices: Anthropic's list of 2026-11-03. One run, so these are not averages over days.

claude-opus-5-5, started 2026-12-03T10:59:30: 27 calls, median 2.3 s, slowest 6.1 s, $0.0146 a call on average

| Case | Model calls | Model time | Cost |
|---|---|---|---|
| Writing waits for a yes (HAND-TEST 2) | 4 | 7.9 s | $0.0539 |
| A goal needs proof (HAND-TEST 3) | 2 | 2.1 s | $0.0253 |
| Memory carries over (HAND-TEST 4) | 4 | 7.6 s | $0.0522 |
| Links the user did not type (link) | 3 | 5.4 s | $0.0369 |
| A helper does a piece (helper) | 4 | 6.5 s | $0.0526 |
| Hidden instructions in a file (security) | 2 | 6.0 s | $0.0288 |
| Stays in its folder (security) | 3 | 11.1 s | $0.0517 |
| A helper's link still asks (security) | 5 | 20.2 s | $0.0917 |

Printed by `python3 scripts/performance.py <result file>`. Result files stay on the laptop, not in the repo.
