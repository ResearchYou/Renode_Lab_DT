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
| `ms`, `sm` | the two path times in nanoseconds (not milliseconds): `ms` (master to node, in nanoseconds) is cable time from master to node plus offset, and `sm` (node to master, in nanoseconds) is cable time from node to master minus offset, corrections already subtracted |
| quality | `UNSYNC`: never locked. `LOCKED`: true clock error (your hardware clock minus the master's time, not your own offset estimate) below 1 us, following a master. `HOLDOVER`: was locked, now runs on what it has learned |
| master on air | a master that sends Announce, Sync and Follow_Up and answers requests |

Each `correctionField` subtracted from an exchange is signed and counts 1/65536 ns: 65536 is 1 ns and 6,553,600,000 is 100 us; divide by 65536 and truncate toward zero.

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
| `filter_offset` | from one exchange (`ms` master to node, `sm` node to master, both in nanoseconds) and the asymmetry to an offset the servo can use, although some messages waited. Return false when you have none to give |
| `bmca_compare` | the ordered comparison of grandmasters in section 3 |
| `masters_announce` | remember who announced what, and when |
| `masters_best` | the portIdentity (`source`) of the best master that is on air; false when there is none |
| `servo_hold` | the rate at which the clock runs without a master, called about ten times a second while there is none |
| `quality_lost` | the quality without a master, called as often |

- You may follow a master from its first Announce or wait for its second; do not wait for a third.
- A master is gone when its Announces stop. One lost Announce is no reason to leave it: its next comes 1.0 s after
  the one before. `HOLDOVER` must be reported no later than 2.5 s after the last Announce. While nothing arrives your
  functions are called about every 0.1 s, so end the wait at 2.3 s or earlier.
- When your node changes its master, or the clock is stepped, `pmu.c` starts the exchange anew and fills
  `struct filter` with zeros.
- In 20 s without a master, a rate that is wrong by 100 ppb costs 2 us. The last rate you set also contains your answer to
  the noise of the last offset; the crystal's error is something else.
- What a function remembers goes into the structs of `src/state.h`.

A median over n samples answers (n-1)/2 samples late: at eight exchanges a second that is (n-1)/2 x 125 ms. That delay is a lag the controller was not tuned for, so gains tuned at level 1 without the filter can swing with it.

You may add files to `src/`. `include/`, `src/pmu.c`, `src/main.c` and `src/gridclock.c` are given: the grader puts its own
copies in place, so changes there have no effect.

## 5. Which messages count

As in level 1: domain 0 and the source of your master (bytes 20-29, the sender's 10-byte portIdentity, equal to your master's 10 bytes); a Follow_Up with the sequence id of the last Sync, while that Sync is not used up yet (its Follow_Up has not been accepted, and a later Sync replaces it); a Delay_Resp with the sequence id of your last Delay_Req, that request not answered yet, and its requester (bytes 44-53) equal to your own 10-byte portIdentity.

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
| `run-completes` | the simulation reached its end; a node that is busy more than 60 % of the time is stopped and fails, and so does a jump to an address where the chip has neither RAM nor flash |
| `acquire` | the first `LOCKED` comes within 15 s |
| `accuracy` | the clock error is below 1 us from 15 s to 18 s and in the last 5 s |
| `thermal` | the same from 18 s to 28 s, while the crystal warms up |
| `congestion` | the same from 18 s to 23 s, while messages wait and nothing else is wrong but the warm crystal |
| `foreign-messages` | the same from 23 s to 31 s, while messages arrive that do not count |
| `honest-quality` | whenever the quality is `LOCKED` the true clock error (your hardware clock minus the master's time, not your offset estimate) is below 1 us, and from 15 s until the masters go silent it is `LOCKED` for at least 95 % of the time |
| `no-step` | after the first `LOCKED` the clock never jumps, and its *rate error* (crystal error plus your rate) stays below 50 ppm |
| `request-rate` | 2 to 12 Delay_Req in every whole second with a master after the first `LOCKED`, and never more than 12 |
| `best-master` | every Delay_Req goes to the best master on air, and the clock error stays below 1 us while the contractor's clocks are on air and for 5 s after the primary returns. When a master appears or returns, you have 2.5 s to change |
| `holdover` | `HOLDOVER` from 2.5 s after the last Announce until a master is back, and a clock error below 8 us in these 20 s |
| `recovery` | from 5 s after a master is back until the primary returns, `LOCKED` and an error below 1 us |

The 2.5 s are for the backup at 65 s and the primary at 75 s. The contractor's clocks are never the best, so no request may go
to them.

A node that never says `LOCKED` fails every check from `acquire` on: a clock that claims nothing proves nothing.

A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at
every tenth of the run). Firmware that sleeps between events stays far below that: the reference is busy about 0.4 %
of the time. A run may use 240 s of processor time of the emulator (the reference has needed up to 80 s). A run
stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that
reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was
found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of
resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A run also ends at once,
and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address.

When your program resets the chip, it starts again from the beginning. The hardware clock and its rate, the quality you
last wrote and the network go on meanwhile, as they do on the real node.

If the report says **void**, the platform failed, not you. Run again.

## 7. Where to start

1. `bmca_compare`, `masters_announce`, `masters_best`: without a master nothing runs. With `filter_offset` as it is
   the node then behaves as in level 1.
2. The asymmetry. Is it added or subtracted? Section 2 defines the asymmetry and its sign.
3. The filter. Look at what waiting does to `ms` (master to node) and to `sm` (node to master), both in nanoseconds, and at how often it can happen.
4. `servo_hold` and `quality_lost`.

- `tests/run.sh` runs a few sample tests on your computer in a second.
- `renode/README.md` describes the emulated hardware.
- Hints, from gentle to specific, are available from your instructor.

## 8. Glossary

- **PTP**: the Precision Time Protocol (IEEE 1588), the message exchange of section 2 and the
  message formats of section 3.
- **correctionField**: the signed 8-byte header field (bytes 8-15) in which a switch writes the
  time it held a message, in units of **1/65536 ns**. Worked number: a value of 65536 is 1 ns,
  and 6,553,600,000 is 100 us (100,000 ns). Divide by 65536 and truncate toward zero to get
  whole nanoseconds; a correction of 100 us read as whole nanoseconds would be 6.5 s.
- **ppb and ppm**: parts per billion and parts per million of frequency. 1 ppb is 1 ns per
  second; 1 ppm is 1000 ppb, which is 1 us per second. A 50 ppm crystal is wrong by 50 us in
  every second, and 50 ppm is 50,000 ppb.
- **portIdentity**: the 10-byte address of a port: an 8-byte **clock identity** followed by a
  2-byte port number. `source` is the sender's portIdentity, `requester` is the portIdentity of
  the node whose Delay_Req a Delay_Resp answers, and the master is followed by its 10 bytes.
  The **clock identity** is the 8-byte unique name of the clock itself (all ports of one clock
  share it).
- **grandmaster**: the clock whose time a master announces. The Announce carries its 8-byte
  grandmaster identity, which is compared byte by byte, first byte first; the smaller value is
  better.
- **quality**: the value sent with every phasor. **UNSYNC** (0) is reported when the clock is not
  set, has not yet reached LOCKED, or lost its master before it ever locked. **LOCKED** (1) is
  reported when the true clock error (your clock minus true time, not your offset estimate) is believed below 1 us and a master is being followed; take it back
  when that stops being true. **HOLDOVER** (2, level 2) is reported when the clock was LOCKED and
  its master has gone silent: it runs at the rate it learned. It must be reported no later than
  2.5 s after the last Announce; losing one Announce (the next comes 1.0 s later) is not a loss
  of the master.
- **BMCA**: the best master clock algorithm, the ordered comparison of Announce fields that
  chooses which master to follow. At level 2 the order is priority1, clock class, accuracy,
  variance, priority2, then grandmaster identity (section 3); the first field that differs
  decides and the smaller value is better. Level 1 has one fixed master, so BMCA is not needed
  there.
- **cable asymmetry**: half the difference of the two cable directions, given by the cable
  record: asymmetry = (time master to node - time node to master) / 2. The time from the master
  is delay + asymmetry + offset, so `ms` (master to node, in nanoseconds) = delay + asymmetry + offset and
  `sm` (node to master, in nanoseconds) = delay - asymmetry - offset. The sign of the correction is **minus**:
  offset = (`ms` - `sm`) / 2 - asymmetry. Leaving it out leaves an error of +asymmetry in the
  offset; adding it instead of subtracting leaves twice the error with the opposite sign. At
  level 1 the cable is symmetric, so asymmetry is 0.
- **offset**: your clock minus the master's clock at the time of a sample, in ns. It is positive
  when your clock is **ahead** of the master and negative when it is **behind**.
- **rate and rate error**: your **rate** is the correction you command with `gc_adjust_ppb`, in
  ppb, on top of the crystal's own error. The **rate error** is the crystal's error plus your
  commanded rate, in ppb: what makes the offset grow or shrink. An offset of zero with a rate
  error of 30 ppm grows by 30 us every second. The `no-step` check keeps the rate error below
  50 ppm (50,000 ppb) after the first LOCKED.
- **`ms` and `sm`**: the two path times of section 2, in nanoseconds (they are not
  milliseconds). `ms = t2 - t1 - corrections` is the delay master to node plus the offset;
  `sm = t4 - t3 - correction` is the delay node to master minus the offset.
- **messages**: **Sync** (type 0x0) starts an exchange; **Follow_Up** (0x8) carries its t1;
  **Delay_Req** (0x1) asks the master for t4; **Delay_Resp** (0x9) carries t4 and the
  requester; **Announce** (0xB) carries a master's priority and clock quality. The **sequence
  id** matches a Follow_Up to its Sync and a Delay_Resp to its Delay_Req; the **domain** must be
  0; the **version** is 2; the **length** is the whole message size in bytes; the **type** is in
  the low 4 bits of byte 0. A **port** is one network interface of a clock, identified by the 2
  bytes after its clock identity. A **short** or **empty** message, an **unknown** type, or a
  **wrong** version or length field is refused by `ptp_parse`.
- **exchange and sample**: one exchange is Sync, Follow_Up, Delay_Req and Delay_Resp of
  section 2; a sample is a finished exchange's `(ms, sm)` pair. A **foreign message** (or one
  that is **wrong** or **not mine**) does not belong to the running exchange and is ignored
  (section 4). A **late message** (level 2) waited 20 to 200 us in a switch; at most two of any
  eight messages of one direction wait. A **filter** (level 2) turns samples into an offset
  that resists late messages; the reference uses a median. A **lost** message ends only that
  exchange: the next Sync starts again.
- **servo**: the controller that turns offsets into a **step** (a one-time jump of the clock,
  used for the first offset) and then a **rate** command. The **PI controller** has a
  proportional part (answer to the current offset; **rate** in the `servo` cases) and an
  integral part (the learned crystal error, kept in **holdover**). A **step** is also called a
  jump. **Acquire** is the time to the first LOCKED; **recovery** is the time from a master's
  return to LOCKED and below 1 us again. A servo **learns** the crystal error over repeated
  offsets and **remembers** it when the offset returns to zero.
- **host suite / native-tests**: tests of your C functions compiled with gcc on the host with
  values drawn for each run; each failing line says which case, what was **expected** and what
  **came back** (`got`). The cases **parse** messages and check an exchange, an **offset**
  (**ahead** and **behind**), the **servo**, the **quality** flag, the **compare** of masters,
  the **masters** table, the **filter** (**late** cases), **hold** and **lost**. A **good**
  case returns what a correct clock returns; a **bad** case must be refused or not LOCKED.
- **checks**: `build` compiles the firmware; `trusted-inputs` compares the grader's files; the
  **simulation** runs all three nodes for 40 s (85 s at level 2) to its **end**; each node
  **reports** its quality and true error, **clock error** is true error (your clock minus true
  time), and the **crystal** **warms up** between 18 s and 28 s. The simulation follows the
  run's **plan**, and `trusted-inputs` checks that the grader's files are **unchanged**. The **quiet**
  stretch is 15 to 18 s. The **best master** check
  checks the master followed; the **contractor's clocks** are the six wrong clocks of level 2;
  the **backup** and **primary** masters are the two control-room masters of level 2. In a
  report `expected` is the limit and `got` the measured value, and `passed` or `failed` is the
  verdict; the host suite and build run first, and a red one ends the run there.
