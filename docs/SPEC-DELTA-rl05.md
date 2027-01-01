# SPEC delta rl05: what the host suite and its tests found

## 1. Level 2 has 15 requests, not 16

SPEC section 4: "requests per run (reference, `REQ` lines) | 12 | 16". `yard.draw(2, s)` plans 15 request steps for
every seed 1..1000, `yard.fly(.., "reference")` logs 15 `REQ` lines on seeds 1..200, and `tests/data/l2s1_reference.log.gz`
has 15. Level 1's 12 is right. `tests/test_plan_range.py` holds 15; the specification's table is corrected.

## 2. Yes is any nonzero value

`rl.h` marked `rl_conflict` "0/1" and SPEC section 7 said "1 green, 0 red", while the suite accepts any nonzero value for
`rl_conflict`, `rl_admits` and `rl_aspect`. Settled: nonzero is yes. A design that returns the shared section bits is right,
and the target side asks these functions the way C asks any condition. `rl.h` and the specification now say so; the
statement repeats it.

## 3. Corners the rules leave to the design

| Choice | Designs in `tests/data/pure/` differ | Judged |
|---|---|---|
| both detection bits of a point at 1 | `right_d` says red, the others look at the needed bit only | no |
| value for yes | `right_c` returns the shared or owned section bits | any nonzero |
| route outside 1..8 in `conflict`, `points_need`, `admits` | all five answer 0; the smoke's file does not guard `conflict` and `admits` | no |
| point outside P1, P2; mask bits above 5 | not looked at | no |

## 4. A failed yes/no case shows the answer

A report line gives the function, the arguments and the returned value, never the expected value. For a yes/no function
the expected value of a wrong case follows from the returned one, also for a drawn case of `rl_aspect`. The drawn cases
are new in every run.

## 5. Names of `rl.h` the smoke does not use

`RL_ANSWER_US`, `RL_GREEN_OFF_US`, `RL_DRIVE_OFF_US` (limits a 10 ms look meets without naming them), `RL_SIGNALS`,
`RL_SET` (the smoke tests for `RL_CANCEL`). `rl.h` is final; none was changed.

## 6. Reasons without a time

Of the 56 kinds of sentence the validator gave, 13 named neither a time nor a measured value ("request 9 (route 4) could be
granted but was refused", "train 3 never left the yard"), and some named a time without the limit. They now name the time,
the measured value and the limit. A cancelled lock that ended at once and was set again by the next route was told as "did
not end between 8.0 and 8.5 s"; it is told as released. Text only: on 234 host flights (every row, both levels, seeds 1 to
3) the failed checks are the same as before. `tests/test_reasons.py` holds it.
