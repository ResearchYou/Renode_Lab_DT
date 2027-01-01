# TurnKeeper: the scenario

A fan-coil controller (one STM32F4, Zephyr 4.4.1) is one master on a token-passing serial bus in the
style of MS/TP. Level 1 "take your turn": the frame codec, a poll, the token, a request, queued
reports, ignoring the rest, and (since bn08) Reply Postponed with the deferred data for a point that
is slow to read. Level 2 "keep the bus alive": the lost token, a dead successor, new masters, the
sole master.

## Topology and roles

```
  STM32F4 (given main.c, tk_io.c; student tk_frame.c, turnkeeper.c)
        |  USART2                                   registers at 0x50000000
        +----------------------------------------->  BusPeer.cs: every other station, the requester,
                                                     the sensor points, the report queue; bus.log
```

One machine; UART4 is the console, which is not graded. The stations follow a plan drawn from the
seed (`bus.draw`: your address 2..4, three masters above, think times, every event time). The
firmware never sees the seed. Frame format, application and requirements R1..R16: the statements
([level 1](../ide/problem/problem.md), [level 2](../levels/2/problem/problem.md)). What is trusted:
[TRUSTED.md](TRUSTED.md). The grader is [`grade.py`](../trusted/tools/grade.py), the judge
[`bus.py`](../trusted/model/bus.py)'s `evaluate`, on `bus.log` and the plan alone.

## Fault schedule

| Level 1, 8 virtual s | Level 2, 26 virtual s |
|---|---|
| seven frames that owe nothing, before 5.5 s | the same seven, before 2.2 s |
| six requests, three of them for slow points, two of those at the same instant from one station | five fast and four slow requests, two slow ones together |
| three silences to keep (2..12 ms), three to drop (130..200 ms) with a poll, three extra polls | one of each |
| seven queued reports | eight |
| | successor dies at 2.4..2.6 s; a master joins in your gap at 3.4..3.8 s; a token is lost at about 10.6 and 12.9 s; all others die at 14.6..14.9 s; a master joins while you are alone at 17.5..18.5 s |

## Checks and evidence

38 points at level 1, 55 at level 2. The order is the one the statements give for reading.

| Check | L | W | Threshold | Evidence | Participant can write it | Why |
|---|---|---:|---|---|---|---|
| `build` | 1,2 | 1 | the two files build | `build.log` | no | |
| `host-tests` | 1,2 | 1 | 18 / 24 drawn cases | `host_tests.log` | no | the codec alone |
| `trusted-inputs` | 1,2 | 1 | no grader file changed | manifest | no | SANDBOX.md |
| `run-completes` | 1,2 | 1 | budget 50 / 150 processor s; busy at most 90 % (a stop at the budget with more than half busy fails `idle`; a run that turned five times as dear for good is the firmware's) | `bus.log` `STAMP` | no | a node that never sleeps or gets stuck late in a loop |
| `idle` | 1,2 | 1 | instructions executed at most half of MIPS x virtual time, first to last `STAMP` | `bus.log` `LOAD` | no | R17: a node that never sleeps |
| `frame-check` | 1,2 | 3 | exact | `RX` | no | R1 |
| `retry` | 2 | 3 | one second token, 18..42 ms | `RX`, `TX` | no | R11 |
| `search` | 2 | 3 | exact order, 18..42 ms | `RX`, `TX` | no | R12 |
| `new-master` | 2 | 3 | token within 300 tokens | `EV join`, `RX`, `TX` | no | R13 |
| `lost-token` | 2 | 3 | slot -4..+6 ms | `RX` after silence, `EV regen` | no | R10 |
| `postponed` | 1,2 | 3 | 250 ms | `EV req`, `RX` | no | R14 |
| `deferred` | 1,2 | 3 | 6 tokens; each `READ` belongs to one request | `READ`, `TX`, `RX` | no | R15 |
| `sole` | 2 | 3 | report 600 ms, master 7 s | `EV killall`, `EV join`, `RX` | no | R16 |
| `poll-rate` | 2 | 2 | 16..70 tokens | `TX` tokens, `RX` polls | no | R13 |
| `ignores` | 1,2 | 3 | no frame | `EV noise`, `EV cut`, `RX` | no | R8 |
| `turn` | 1,2 | 3 | order | `RX` against `TX` | no | R2 |
| `token` | 1,2 | 3 | 15 ms | `TX` token, `RX` | no | R3 |
| `poll-answer` | 1,2 | 3 | 15 ms | `TX` poll, `RX` | no | R5 |
| `reply` | 1,2 | 3 | 250 ms, value read after the request | `EV req`, `READ`, `RX` | no | R6 |
| `outbox` | 1,2 | 3 | 6 tokens | the plan, `RX` | no | R7 |
| `one-frame` | 1,2 | 3 | 1 | `RX` | no | R4 |
| `frame-gap` | 1,2 | 3 | 2..12 ms kept, 130..200 dropped | `EV keep`, `cutpoll`, `RX` | no | R9 |

"No": the harness or the trusted stations write the file, in a place the sandbox user cannot write,
and no verdict is read from text the firmware prints. What the node sends decides what `bus.log`
says about it; it cannot write the file. The build and host-suite verdicts come from the exit status
and from raw values judged outside the participant's process.

Every check but `build`, `host-tests`, `trusted-inputs`, `run-completes` and `idle` needs at least one (or a
few) events of the node, so a node that sends nothing passes none of them.

## The declared baseline

The untouched starter of each level scores `build` and `trusted-inputs` (2 points): its host suite is
red, so no run is flown (the codec stubs at level 1; the six cases of `tk_next_address` and
`tk_slot_us` at level 2). This supersedes SPEC section 5's `build`, `run-completes`.

With the two functions written, level 2's starter is level 1's solution: flown at seeds 1 and 2 on
`bn08-l2` it fails `retry`, `search`, `new-master`, `lost-token`, `sole` and `poll-rate` and passes
the other sixteen (`~/lab-runs/bn08/single-l2`, rows `l1solution@s1`, `@s2`).
