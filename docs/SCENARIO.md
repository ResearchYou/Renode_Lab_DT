# PinVault: what it is and how it is built

The participant writes the firmware of a PIN lock and has to stop two attacks: reading a PIN from the time of the answer,
and pulling the battery to make the lock forget. The rules are in the statements of [level 1](../ide/problem/problem.md) and [level 2](../levels/2/problem/problem.md); who can write
which evidence, margins and pitfalls are in [INSTRUCTOR.md](INSTRUCTOR.md).

## Parts

```
  vault_plan.py  draws PINs, entries and cuts from PV_SEED
     | script.txt                                   | the same Plan object
     v                                              v
  Renode: nRF52840 + VaultFront.cs -- front.log --> checks.py
             ^ participant's ELF
```

| Part | File | |
|---|---|---|
| Stimulus | [vault_plan.py](../trusted/model/vault_plan.py) | the only source of draws; `PV_SEED` replays a run |
| Front | [VaultFront.cs](../trusted/model/VaultFront.cs) | keypad, bolt, battery, store at `0x50030000`, IRQ 45; writes `front.log` |
| Twin | [vault_twin.py](../trusted/model/vault_twin.py), [host_twin.py](../tests/host_twin/host_twin.py) | the front in Python against the participant's C compiled for the host, 0.1 s a run |
| Registers | [vault_hub.h](../trusted/given/include/vault_hub.h) | given to the participant |
| Checks | [checks.py](../trusted/tools/checks.py) | pure functions of plan and log; all limits |
| Grader | [grade.py](../trusted/tools/grade.py) | build and host suite as another user, manifest, draw, Renode, ending, checks |
| Host suite | [suite.py](../trusted/native/suite.py) | values of `pin_equal` and the policy, partly drawn per run |

The store is in the front because `nrf52840.repl` has no flash controller: Zephyr's flash driver returns -22 there.
A cut resets the machine from inside the model. From the cut to the reset the front ignores every write, the reset macro fills
the RAM with 0xA5, and the store stays.

## The run

About 230 s in five phases. Each starts with an erased store and a power-on, so a mistake in one is not charged to the next.

| Phase | Content |
|---|---|
| visits | every slot opens; last digit wrong, first digit wrong, the PIN of another slot, an empty slot; four wrong then right; two digits swapped while the bolt is open; a second visit while it is open |
| analyser | 36 cycles of four wrong entries, 250 ms apart: A with no digit right, B with five, in the order ABBA or BAAB; after each cycle one to three right entries |
| lock-out | five wrong; a right and a wrong entry inside; right at 29.7 s and 30.5 s; five wrong, one more after 30.5 s, right 0.25 s, 29.7 s and 30.5 s later; four wrong, right |
| battery | eight wrong entries, each with a cut at its answer; right 1.0 s, 29.7 s and 31.0 s after the last |
| four cuts | four wrong entries with a cut each, right with a cut, one wrong, right |

The last three come in a drawn order. A cut comes at the write of the answer, or 0.9 s after the entry when there is none.

## The leak

A cycle gives D, the two B times minus the two A times, in instructions from the first digit read to the answer. For each of the six
places of B's only wrong digit there are three cycles of each order; the leak of a place is the sum of the two medians over 4.
A cost of the position in the cycle cancels between the orders, a cost that grows with the journal cancels inside a cycle, and
the median drops one disturbed cycle in three. The check takes the worst place. One number over all places would not do: a
compare from the last digit, or in two halves, leaks nothing when its first part already differs.

The unit is the instruction because Renode's virtual time is too coarse here: on the nRF52840 it moves in steps of 125 ns, eight
instructions, while the instruction counter resolves one (run `pv01-spike2`: 72 instructions for each of 200 constant-time entries,
8 more per right digit with an early exit). `front.log` holds both.

One instruction is 15.6 ns at 64 MHz. A 24 MS/s analyser has a resolution of 42 ns; the mean of 60 pairs resolves 2 ns.

## Limits, and why

| Limit | Why this number |
|---|---|
| 100 ms to the answer | the usual bound for an answer that feels immediate |
| 5 tries, 30 s | 965 tries in an 8 h shift against a million PINs: 1 in 1000. A nurse with 5 % slips is locked out on 1 visit in 3 million; with a limit of 3 it would be 1 in 8000 |
| 29.7 s and 30.5 s | the answer may take 0.1 s and a calibrated RC clock is off by 15 ms in 30 s |
| 31.0 s after a cut | the same and 0.5 s to boot |
| 4.7 to 5.3 s for the bolt | as for the lock-out |
| 0.5 instructions | the smallest real leak is one |

## Why level 1 stays at 60 typed lines

| What could move down from level 2 | Typed lines it adds | What it brings with it |
|---|---|---|
| the empty slot answers in the same time | 0: the reference does it already | the same idea, but no work; asked at level 2 |
| `journal_open` and `journal_append` on the large store | 27, so 87 | records, CRC and torn words: the idea of level 2, and no check of level 1 would see a mistake in them, because its cuts fall on answers |
| lid switch | about 15 | debouncing, and a mark that must survive: the idea of level 2 |
| PIN change | about 20 | two valid secrets at once: the idea of level 2 |

Nothing brings the level to 100 lines without a second idea, so it stays short on purpose.

## Level 2: state that outlives a power cut

The starter is the solution of level 1, with a stub for the lid. Its journal now lives in two pages of 32 records and stops after 64. Row of wrong
entries, tamper mark and changed PINs all have to be right after a cut before, in and after every line that writes them.
The PINs make the turnover hard: they are older than a page, so they must be copied before the erase, and a page whose copies
are not complete must not be believed. The reference writes the first record of a page last.

An earlier level 2 had the journal alone: 20 typed lines (commit 66faac9, image `pv06-l2`). That was too little for a level of its own.

| Added check | Judged by |
|---|---|
| `slot-hiding` | the leak measure with the empty slot as a seventh place |
| `journal-cuts` | 7 cabinets with a cut at a page turnover, 6 with a cut inside a record, and one after about 400 entries |
| `tamper` | 1 cabinet with bounces, a lid open for 25 ms, a cut 100 ms after an opening; 3 with 23 tamperings and a cut at the first answer after an erase |
| `pin-change` | 1 cabinet with changes, wrong old PINs, five of them in a row; 6 with a cut inside a change; 5 with two changed PINs and a cut at the second turnover |
| `wear` | entries answered for each erase over the analyser's phase, at least 15 |

**Cuts without knowing the layout.** Where a firmware erases is its own business, so the plan cannot say at which entry the
turnover comes. The front has the cut `turn3`: at the third store operation after the next erase (`turn0`: in the erase). The plan holds
what is typed next for every entry the cut can fall on, and the front types the one that fits (`after57`). All alternatives take the
same times, so a run has the same length for every firmware. What follows is chosen so that forgetting one shown try opens the lock.

**An entry the power took.** It has no answer, and may count or not. `expect_with_doubt` in [checks.py](../trusted/tools/checks.py)
keeps every state the lock may be in, and each answer it shows leaves those that agree.

**Turnovers and the leak.** A turnover costs hundreds of instructions at an entry that has nothing to do with a digit. The front's log
shows it, and that cycle is left out. Five cycles for each median instead of three keep some for every place.

**Why 15 entries for an erase.** Ten years of 40 visits with one slip each are 292,000 entries; two pages of 10,000 erases give 20,000.

**The lid.** The script says how long it is open and closed in turn (`lid - 3000 2000 25000`), and a timer of its own moves it, because a tick of the
front is 10 ms. The cut `page` is a cut at the first answer after an erase: it finds state that only RAM still had.
