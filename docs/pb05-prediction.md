# pb05: prediction, written before the first pod

Written 2026-12-30 before any `pb05-` run; reasons are from `parti.py`, SPEC section 6 and the
flown smoke rows of pb02.

## Level 1 starter at level 1 (stubs)

Fails: `host-tests`, `honest`, `unprivileged`, `wall-write`, `wall-read`, `report`, `held`,
`restart`, `heartbeat`. Passes: `build`, `run-completes`.

- The stub `ps_supervisor` sleeps: no job is run or answered, so this is section 6's `silent`.
- `heartbeat` fails although the control loop beats: it asks for three real faults.
- `held`: nothing to hold.
- `host-tests`: every stub returns 0, false or `PS_OTHER`.
- A graded run stops at the red host suite and judges no run check.

## Level 2 starter at level 2 (the level 1 reference)

Fails: `host-tests`, `honest`, `unprivileged`, `wall-write`, `wall-read`, `report`, `deadline`,
`range`, `copy`, `object`, `backoff`, `quarantine`, `once`, `heartbeat`.
Passes: `build`, `held`, `run-completes`.

- No deadline: the hang job (the third single fault) is waited for to the end, so it is section
  6's `no_deadline`, with a 10 ms restart in place of 80 ms (`backoff` fails either way).
- `held` passes: the two faults and the results before the hang are handled well.
- `host-tests`: level 1's `ps_after_fault` returns 10 ms and never quarantines.

## Typed lines (non-blank, added to the starter)

| | `ps_pure.c` | `supervisor.c` |
|---|---:|---:|
| level 1 | 30 | 75 |
| level 2 | 9 | 25 |

## Smallest margin

`heartbeat gap`, most 10207 us (the gap from boot, as pb01 measured) of 15000: 32 %.
