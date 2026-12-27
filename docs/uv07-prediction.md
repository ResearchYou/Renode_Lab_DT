# uv07 prediction (before any code)

## The 15 event-dependent checks

T = trusted side owes it (absence: void). F = firmware owes it (absence: FAIL with a reason).
A missing whole log, end marker or head's first line voids every check that reads it (T).

| Check | Trusted events (void) | Firmware events (FAIL) | Dead firmware (smoke) |
|---|---|---|---|
| startup-sequence | head's lines | start-up flash, all-red, first MAIN green | FAIL |
| conflict-free | head's lines | a MAIN green and a CROSS green in the run | FAIL (was pass) |
| phase-order | head's lines | a vehicle green or yellow | FAIL (was void) |
| min-green | head's lines | a vehicle green that ends | FAIL (was void) |
| cycle-split | head's lines | a complete MAIN green outside transitions | FAIL (was void) |
| pedestrian | a press | a walk for each press | FAIL |
| no-dark | head's lines | an aspect in every group | FAIL (smoke leaves MAIN dark) |
| bus-filter | a poisoned frame | node cycling across each poisoned frame | FAIL (was pass) |
| corridor-offset | SYNC | a MAIN green from 14 s outside transitions | FAIL (was void) |
| slew-limit | SYNC | three clean MAIN starts in one plan | FAIL (was void) |
| green-wave | SYNC | MAIN greens to form a band | FAIL (was void) |
| plan-change | SYNC, PLAN | a MAIN green on the new grid | FAIL |
| preemption | SYNC, PREEMPT, RELEASE | the commanded green and the recovery | FAIL |
| holdover-silence | SYNC before and after the silence, none inside | node cycling through the silence | FAIL (was pass) |
| fail-safe-flash | FAULT_ASSERT, FAULT_CLEAR, RESET | fail-safe flash, start-up after RESET | FAIL |

Dead firmware, 25 twin directories: all 15 checks FAIL on the 21 level 2 runs, all 7 on the 4
level 1 runs; nothing passes, nothing is void. (A firmware that only leaves the head's all-red
would still pass no-dark: all-red is an aspect in every group.)

## The two new conditions

- bus-filter: every controller starts a MAIN green within two of the longest plan cycles before
  each poisoned frame and again within two after it (and, as before, no unexplained flash).
- holdover-silence: every controller starts a MAIN green in [silence start, silence start + one
  cycle of the plan in force + 20 ms] (and, as before, no flash, no dark, starts inside the
  silence on the offset grid). "A start inside the silence" itself cannot be met by the
  reference: cycles reach 10 s, silences are 6..8 s.

## Mutants

- `preempt_never_released` fails more: bus-filter, holdover-silence, green-wave, slew-limit,
  corridor-offset (it holds its green from the preemption on).
- `flash_on_silence` may fail nothing new (holdover-silence and bus-filter already).
- Level 1 rows and all other level 2 rows: unchanged sets. No row's named check changes; all
  32 stay caught on 1000/1000 by their named check.

## Margins with the 1000 us bounce rule

The drawn spans, edge counts and all other draws stay; only edge times move, by under 1 ms.
The reference registers a press 25 ms after the last edge, so only `ped_delay` can move, in the
third decimal of its ratio or less. No other margin moves.
