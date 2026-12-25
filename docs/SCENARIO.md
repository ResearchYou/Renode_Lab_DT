# PinVault: what it is and how it is built

The participant writes the firmware of a PIN lock and has to stop two attacks: reading a PIN from the time of the answer,
and pulling the battery to make the lock forget. The rules are in the [statement](../ide/problem/problem.md); who can write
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

## Level 2 (design only, not built)

Same tree, `journal.c` empty: two pages of 64 records with erase, and prepared stores.

| Task | Judged by |
|---|---|
| journal with page turnover; a cut at every program and erase | `journal-cuts`: 25 windows, count kept, a torn record never believed |
| at least 20 records per erase (ten years of 40 visits a day on 10,000 cycles) | `wear`: counted by the front |
| an empty slot answers in the same time as a wrong PIN | `slot-hiding`: the leak measure over 30 cycles |
| lid switch: 20 ms is tampering, 5 ms is bounce; permanent until the manager's PIN | `tamper` |
| PIN change that is atomic under a cut | `pin-change`: 10 windows |

The front already has erase, torn program, torn erase and the cut at the n-th store operation; the spike
([run.py](../tests/spike/run.py)) exercises them. Missing: the lid, the change entry, loading a prepared store.
The estimate is over the limit of 250 typed lines (journal 115, tamper 40, change 35, the rest 60 to 140), so tamper and PIN change
should become level 3.
