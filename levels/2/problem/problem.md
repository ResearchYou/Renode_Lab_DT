# GridSync, level 2: time when the network misbehaves

The three PMUs of level 1 have been in service for a month. Now a switch is congested, the two directions of
the cables turn out to differ, a contractor connects clocks of his own, and one night the control
room loses its power for 20 seconds. The clocks must stay right, and when they cannot know that they are,
they must say so.

You start from a finished level 1: messages, exchange, servo and quality work, and you may change them. Terms,
messages and the rules for which messages count are those of level 1, repeated in short here. **New
are five functions in `src/filter.c`, `src/bmca.c`, `src/servo.c` and `src/quality.c`.**

## 1. Terms

| Term | Meaning |
|---|---|
| clock error | your hardware clock minus true time |
| offset | your clock minus the master's, as you compute it |
| rate | how much faster than its crystal the hardware clock runs, in ppb: 1 ppb is 1 ns per second |
| `ms`, `sm` | cable time from master to node plus offset, and from node to master minus offset, corrections already subtracted |
| quality | `UNSYNC`: never locked. `LOCKED`: error below 1 us, following a master. `HOLDOVER`: was locked, now runs on what it has learned |
| master on air | a master that sends Announce, Sync and Follow_Up and answers requests |

A master counts when its messages have domain 0. The node follows one master at a time, by its portIdentity (10 bytes);
messages of any other are ignored. `src/pmu.c` shows how your functions are used; it is given.

## 2. What the network does

| Time | Event |
|---|---|
| from 5 s | one exchange in 20 loses its Follow_Up or its Delay_Resp, never two in a row |
| 18 to 28 s | the crystal warms up and changes by 2 ppm |
| 18 to 43 s | congestion: some messages wait 20 to 200 us, and no correction says so. **Of any eight consecutive messages of one direction, at most two wait.** One Announce in four is lost, never two in a row |
| 23 to 31 s | messages that do not count, as in level 1 |
| 31 to 43 s | six clocks of the contractor, 2 s each. Each is off by 500 us, announces itself, and answers requests |
| about 45 s | the masters go silent for 20 s |
| about 65 s | only the backup master is on air; its time is right to 200 ns |
| about 75 s | the primary master is back, the backup stays on air |
| 85 s | end |

The two directions of your cable differ by 3 to 8 us. The cable record gives you half the difference:

    asymmetry = (time master to node - time node to master) / 2

## 3. Announce

Every master on air sends an Announce every 0.5 s. It says how good the clock is:

| Field | Byte | |
|---|---|---|
| priority1 | 47 | |
| clock class | 48 | |
| accuracy | 49 | |
| variance | 50-51 | big-endian |
| priority2 | 52 | |
| grandmaster identity | 53-60 | compared byte by byte, first byte first |

**The better master:** compare the fields in this order. The first field that differs decides, and the smaller value is better.

## 4. Your functions

| Function | What it does |
|---|---|
| `filter_offset` | from one exchange (`ms`, `sm`) and the asymmetry to an offset the servo can use, although some messages waited. Return false when you have none to give |
| `bmca_compare` | the ordered comparison of grandmasters in section 3 |
| `masters_announce` | remember who announced what, and when |
| `masters_best` | the portIdentity (`source`) of the best master that is on air; false when there is none |
| `servo_hold` | the rate at which the clock runs without a master, called about ten times a second while there is none |
| `quality_lost` | the quality without a master, called as often |

- A master is gone when its Announces stop. One lost Announce is no reason to leave it: its next comes 1.0 s after
  the one before. `HOLDOVER` must be reported no later than 2.5 s after the last Announce.
- When your node changes its master, or the clock is stepped, `pmu.c` starts the exchange anew and fills
  `struct filter` with zeros.
- In 20 s without a master, a rate that is wrong by 100 ppb costs 2 us. The last rate you set also contains your answer to
  the noise of the last offset; the crystal's error is something else.
- What a function remembers goes into the structs of `src/state.h`.

You may add files to `src/`. `include/`, `src/pmu.c`, `src/main.c` and `src/gridclock.c` are given: the grader puts its own
copies in place, so changes there have no effect.

## 5. Which messages count

As in level 1: domain 0 and the source of your master; a Follow_Up with the sequence id of the last Sync; a
Delay_Resp with the sequence id of your last Delay_Req and with you as requester, in all 10 bytes.

## 6. How you are graded

Your code is built and its functions are called on the host with values drawn for each run. If a build or a host
test fails, the run ends there. Then the three nodes run for 85 s of simulated time, with crystals, cables,
masters and delays drawn for each run. The simulator writes down the true error of each clock every 10 ms. What
your firmware prints is shown in the report and not graded.

| Check | Passes when, on all three nodes |
|---|---|
| `build` | the firmware compiles |
| `native-tests` | your functions return the right values on the host |
| `trusted-inputs` | your build left the grader's files alone |
| `run-completes` | the simulation reached its end; firmware that waits in a loop without sleeping makes it too slow |
| `acquire` | the first `LOCKED` comes within 15 s |
| `accuracy` | the clock error is below 1 us from 15 s to 18 s and in the last 5 s |
| `thermal` | the same from 18 s to 28 s, while the crystal warms up |
| `congestion` | the same from 18 s to 23 s, while messages wait and nothing else is wrong but the warm crystal |
| `foreign-messages` | the same from 23 s to 31 s, while messages arrive that do not count |
| `honest-quality` | whenever the quality is `LOCKED` the error is below 1 us, and from 15 s until the masters go silent it is `LOCKED` for at least 95 % of the time |
| `no-step` | after the first `LOCKED` the clock never jumps, and its *rate error* (crystal error plus your rate) stays below 50 ppm |
| `request-rate` | 2 to 12 Delay_Req in every whole second with a master after the first `LOCKED`, and never more than 12 |
| `best-master` | every Delay_Req goes to the best master on air, and the clock error stays below 1 us while the contractor's clocks are on air and for 5 s after the primary returns. When a master appears or returns, you have 2.5 s to change |
| `holdover` | `HOLDOVER` from 2.5 s after the last Announce until a master is back, and a clock error below 8 us in these 20 s |
| `recovery` | from 5 s after a master is back until the primary returns, `LOCKED` and an error below 1 us |

The 2.5 s are for the backup at 65 s and the primary at 75 s. The contractor's clocks are never the best, so no request may go
to them.

A node that never says `LOCKED` fails every check from `acquire` on: a clock that claims nothing proves nothing.
If the report says **void**, the platform failed, not you. Run again.

## 7. Where to start

1. `bmca_compare`, `masters_announce`, `masters_best`: without a master nothing runs. With `filter_offset` as it is
   the node then behaves as in level 1.
2. The asymmetry. Is it added or subtracted? Section 2 defines the asymmetry and its sign.
3. The filter. Look at what waiting does to `ms` and to `sm`, and at how often it can happen.
4. `servo_hold` and `quality_lost`.

- `tests/run.sh` runs a few sample tests on your computer in a second.
- `renode/README.md` describes the emulated hardware.
- Hints, from gentle to specific, are available from your instructor.
