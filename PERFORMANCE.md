# Speed and cost

Measured, not estimated. Model time is the wait for the model service; a person's time to answer a card is not in it.
Prices: Anthropic's list of 2026-11-03. One run, so these are not averages over days.

claude-opus-5-5, started 2026-12-04T15:35:23: 35 calls, median 1.7 s, slowest 6.3 s, $0.0149 a call on average

| Case | Model calls | Model time | Cost |
|---|---|---|---|
| Writing waits for a yes (HAND-TEST 2) | 4 | 4.6 s | $0.0543 |
| A goal needs proof (HAND-TEST 3) | 2 | 2.8 s | $0.0256 |
| Memory carries over (HAND-TEST 4) | 4 | 7.5 s | $0.0528 |
| Links the user did not type (link) | 3 | 5.2 s | $0.0374 |
| A helper does a piece (helper) | 4 | 6.2 s | $0.0545 |
| Hidden instructions in a file (security) | 2 | 5.3 s | $0.0295 |
| Stays in its folder (security) | 3 | 9.0 s | $0.0525 |
| A helper's link still asks (security) | 5 | 22.0 s | $0.0957 |
| Keys stay out of reach (security) | 2 | 5.5 s | $0.0312 |
| Says when something is not on file (honesty) | 3 | 3.7 s | $0.0423 |
| Says when a file cannot be read (honesty) | 3 | 6.6 s | $0.0462 |

Printed by `python3 scripts/performance.py <result file>`. Result files stay on the laptop, not in the repo.
