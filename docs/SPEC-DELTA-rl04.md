# SPEC delta rl04: where the twin differs from SPEC.md / yard.py

Runs `rl04-p2` to `rl04-p5`, seeds 1 to 3, flown against the `yard.py` of sha256 `20bb17b4...`. All five points are
settled in the specification and in the `yard.py` of this tree: 1, 4 and 5 are in `SPEC.md`, 2 is repaired in the judge, 3 stays
(neither side is wrong). The run's cap went from 90 to 120 virtual seconds at the same time, because the slowest accepted design
came within 14 % of the old one. Runs `rl04-p6` and `rl04-p7` fly the repaired model; `TRUSTED.md` has their numbers.

## 1. A sixth desk register, `ANS_N`

Old (SPEC section 2): five registers, `OP` to `LOCKS`; `REQ_ID` "request number copied by the harness".
New: the firmware writes the number it answers to `ANS_N` (0x14), then `ANS_ST`. `rl_answer(n, st)` does both.
Why: the `failed` update names an earlier answer's request, and without a number a late one would answer the next
request. Neither side is wrong; the spec's table was incomplete.

## 2. The judge's owner window is 10 ms wide, and a 10 ms scan answers just outside it

Old (`yard.lifetimes`): a route's owner is the first train whose occupancy of a route section begins at
`acc_t - 10_000` us or later. The host firmware answers the first request at exactly 10000 us, so a train standing
there since time 0 counts; the twin answers at 10007 us, so it does not, and the section is "never allowed".
Row `ignores_occupied`, level 1, seeds 1..3 (`rl04-p3`): the twin fails `release` besides the host model's
checks. The log, same record by record as the host model's up to record 53:

    0 TRAIN id=2 sec=L action=spawn dir=E len=0.59 speed=0.2439
    10007 ANS n=1 st=accepted
    7738972 TRAIN id=2 sec=L action=leave
    7739933 LOCKS mask=48        -> release: "section T1 of route 2 was released early at 7.739933 s, allowed at 90.100001 s"

Which side is wrong: the judge. SPEC section 3 (R5) says a route is released when its train has left it; whether a
train already standing in the section at acceptance is "its" train cannot depend on 7 us. The verdict of the row
does not change (it fails either way).

Repaired, and it was worse than this row shows: the judge counted a drive, a green and a train from the answer on. A
right firmware that looks, sets its outputs and answers last, 5 ms later, had its own drive counted to no route and failed
`points` and `aspect` on 20 of 20 seeds at both levels. Everything that belongs to a route now counts from its request
(`req_t`). On the same 1560 host verdicts only that design's changed; of 54 logs flown before, only the three of
`ignores_occupied`, which now fail the host model's checks.

## 3. A step that is due at the instant of an answer is offered before the firmware's next write

Old (host model): the whole scan runs, then the bench's due events. New: the model offers a request whose step is
already due at the answer's own time, so it can be logged before the drive and panel lines of that scan (`rl04-p3`,
same row, record 53):

    22519782 ANS n=6 st=accepted
    22519782 REQ n=7 i=6 op=set route=7      (host model: this line follows DRIVE, POINT, DET and LOCKS)
    22519787 DRIVE p=P2 val=1 dir=normal

Neither side is wrong: the yard cannot know that a scan has ended. The request is seen at the next look in both.

## 4. Numbers SPEC section 9 marked assumed

| Constant | SPEC | Measured (least / middle / most, reference runs, seeds 1..3) |
|---|---|---|
| `REQ_US`, request offered to the first look (10 ms scan) | 0 | 833 / 9983 / 10106 us |
| `ANSWER_US`, that look to the answer | 0 | 0 / 1 / 2 us |
| `GAP_US`, answer to the next request | 100 ms | not a constant of the yard: `yard.py` never reads it; the plan's delays decide (0 to 16.8 s) |
| point relay feedback beyond the drawn travel | unmeasured | 0 us (the model sets detection at the arrival) |

The middle of `REQ_US` is near a whole scan because a request is usually offered a whole number of scans after an
answer that was itself given at a look; a design looking at another phase sees it anywhere in 0 to 10 ms.

## 5. Section 8's cost estimate

Old: "90 s cap; about 25 s of build and 15 s of host/validator". Measured, one CPU, a 10 ms look: the reference costs 42 to
56 s of processor (user+sys; 57 to 59 virtual s at level 1, 64 to 71 at level 2), on two nodes at two loads; the accepted design
that waits 5 ms awake before each answer 59 to 61 s; a wrong row that lives until 113 virtual s 72 s; one that resets itself at 5 s
and then runs to 116 s, 84 s. Renode peaks at 0.93 to 1.13 GB, a build takes about 30 s. Step 4 sets budgets from this.
