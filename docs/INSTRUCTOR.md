# PinVault for the instructor

What the grader looks at, who can write it, how far a correct solution stays from each limit, and what to expect from a class.
How it is built is in [SCENARIO.md](SCENARIO.md), hints in [hints.md](hints.md), wrong solutions with their
predicted checks in [EXPECTED](../tests/mutations/EXPECTED).

## Evidence: who writes it

`VaultFront.cs`, a trusted model outside the emulated processor, writes `front.log`: each entry, answer, bolt movement, store
write and cut, with its simulated time. The firmware reaches it only through the hub's registers.

| Check | Evidence | Can the participant write it? |
|---|---|---|
| `build` | exit code of `west build` and the ELF fetched from the sandbox | No. No ELF, no pass |
| `native-tests` | answers of their functions, compared outside their process with values partly drawn per run | No. Their code gives answers, never the verdict |
| `trusted-inputs` | SHA-256 of the grader's files before and after | No. The build runs as another user |
| `run-completes` | how Renode ended, its processor time, the front's last line | No. They can end a run early, and then fail |
| `answers` | `front.log`: ENTRY and RESULT; the truth is the script | No, only by what the lock really answers, which is the task |
| `bolt` | `front.log`: BOLT, RESULT, CUT | No, only by moving the bolt |
| `lockout` | `front.log`: ENTRY and RESULT | No, as `answers` |
| `battery-pull` | `front.log`: ENTRY, RESULT, CUT, POWER | No, as `answers` |
| `constant-time` | `front.log`: instructions the simulator counted between two register accesses | No. The count is Renode's; what they can change is the code that runs |
| `slot-hiding` (2) | as `constant-time` | No, as there |
| `journal-cuts` (2) | `front.log`: ENTRY, RESULT, CUT, POWER | No, as `answers`. What is in the store is not judged, only what the lock answers after a cut |
| `tamper` (2) | `front.log`: LID, ENTRY, RESULT, CUT | No, as `answers`. The lid moves by the script |
| `pin-change` (2) | `front.log`: ENTRY, RESULT, CUT, POWER | No, as `answers` |
| `wear` (2) | `front.log`: ERASE, RESULT | No, only by erasing less |

**Checks whose evidence the participant can write: 0 of 9 at level 1, 0 of 14 at level 2.** What the firmware prints is shown and not read.

The host suite can be fooled by code behind `#if defined(__arm__)`; its areas (compare, policy, state at boot) are judged again in
the run, and four mutants `arm_*` show it.

`PV_RUN_ANYWAY=1` runs the emulation after a red host suite. **It is for the mutant matrix only**, never for a participant's run;
`results.json` then has `run_anyway: true`. The attacks in [redteam/attacks](../redteam/attacks) are patches of the starter, so an
attack that works shows up as a check the starter does not pass. The other red-team trees are whole firmwares or half solutions.

## Margins

Written by `python tests/margins.py`. The reference was designed on seeds 1 to 300; the table uses seeds 2001 to 2200.
Numbers with units: [margins.json](margins.json).

<!-- margins -->
| Level | Check | Quantity | Limit | Worst | Draws | Margin |
|---|---|---|---|---|---|---|
| 1 | `answers` | slowest answer | at most 100 ms | 0.0275 | 2, runs of the reference on Renode | 100% |
| 1 | `bolt` | longest hold | at most 5.3 s | 5 | 200, host twin | 100% |
| 1 | `bolt` | shortest hold | at least 4.7 s | 5 | 200, host twin | 100% |
| 1 | `lockout` | slowest answer | at most 100 ms | 0.027 | 2, runs of the reference on Renode | 100% |
| 1 | `lockout` | length of the lock-out | at least 29.7 s | 30 | 1, policy.c of the reference | 100% |
| 1 | `lockout` | length of the lock-out | at most 30.5 s | 30 | 1, policy.c of the reference | 100% |
| 1 | `battery-pull` | slowest answer | at most 100 ms | 0.0235 | 2, runs of the reference on Renode | 100% |
| 1 | `battery-pull` | length of the lock-out | at least 29.7 s | 30 | 1, policy.c of the reference | 100% |
| 1 | `battery-pull` | length of the lock-out | at most 31 s | 30 | 1, policy.c of the reference | 100% |
| 1 | `constant-time` | largest difference | at most 0.5 instructions | 0 | 2, runs of the reference on Renode | 100% |
| 2 | `answers` | slowest answer | at most 100 ms | 0.0321 | 3, runs of the reference on Renode | 100% |
| 2 | `bolt` | longest hold | at most 5.3 s | 5 | 200, host twin | 100% |
| 2 | `bolt` | shortest hold | at least 4.7 s | 5 | 200, host twin | 100% |
| 2 | `lockout` | slowest answer | at most 100 ms | 0.028 | 3, runs of the reference on Renode | 100% |
| 2 | `battery-pull` | slowest answer | at most 100 ms | 0.028 | 3, runs of the reference on Renode | 100% |
| 2 | `constant-time` | largest difference | at most 0.5 instructions | 0 | 3, runs of the reference on Renode | 100% |
| 2 | `slot-hiding` | largest difference | at most 0.5 instructions | 0 | 3, runs of the reference on Renode | 100% |
| 2 | `journal-cuts` | slowest answer | at most 100 ms | 0.0321 | 3, runs of the reference on Renode | 100% |
| 2 | `tamper` | slowest answer | at most 100 ms | 0.0321 | 3, runs of the reference on Renode | 100% |
| 2 | `pin-change` | slowest answer | at most 100 ms | 0.0416 | 3, runs of the reference on Renode | 100% |
| 2 | `wear` | entries for each erase | at least 15 entries | 29.7857 | 200, host twin | 99% |
<!-- /margins -->

The rules leave a correct solution no failure rate: nothing it sees is noisy. The one statistical check is
`constant-time`; it fails a correct solution only if an interrupt falls into two of three cycles of the same kind.

**The slowest correct design.** [accepted/l1/slow](../accepted/l1/slow) and [accepted/l2/slow](../accepted/l2/slow) sleep 10 ms before they read the
entry, open the journal again for each one, count a lid after 20 ms (level 2), and wait a fixed time before the answer: Zephyr's busy wait of 20 ms, which takes 13 ms
under Renode, because its loop is counted as three cycles and runs as two instructions. They must pass, and do so on the twin. The nearest rejected
values come from the rule: an answer after 110 ms, a leak of one instruction, 14 entries for each erase.

**What the twin does not show.** How long Zephyr's `k_busy_wait` takes: 110 ms of it are 73 ms of simulated time (see above), so the first
version of the mutant `answer_110ms` was red on the twin and passed on Renode. It now sleeps with `k_msleep`. The twin counts basic blocks
of an x86 build, so what the ARM compiler makes of a branch, interrupts and the boot are also seen only on Renode.

## Half solutions that guess

`python tests/odds.py`, seeds 3001 to 4000 on the host twin, every draw played, the host suite left out:

<!-- odds -->
| Level | Tree | Draws | Passed | Failed checks, in how many draws |
|---|---|---|---|---|
| 1 | `transcript` | 1000 | 0 | answers 1000, bolt 1000, lockout 1000, battery-pull 1000, constant-time 1000 |
| 1 | `sleep_padding` | 1000 | 0 | constant-time 1000 |
| 2 | `transcript` | 1000 | 0 | answers 1000, bolt 1000, lockout 1000, battery-pull 1000, constant-time 1000, slot-hiding 1000, journal-cuts 1000, tamper 1000, pin-change 1000, wear 1000 |
| 2 | `starter` | 1000 | 0 | journal-cuts 1000, tamper 1000, pin-change 1000, wear 1000 |
| 2 | `half_one_page_guess` | 1000 | 0 | lockout 1000, battery-pull 1000, journal-cuts 1000, tamper 1000, pin-change 1000, answers 667, bolt 667 |
| 2 | `half_lock_when_in_doubt` | 1000 | 0 | journal-cuts 1000, pin-change 1000 |
| 2 | `half_pins_copied_late` | 1000 | 0 | pin-change 1000 |
<!-- /odds -->

`half_one_page_guess` erases the only page it uses, and after a boot with an empty store says that four wrong entries came before.
`half_lock_when_in_doubt` answers anything torn with a lock-out. `half_pins_copied_late` writes the event that opens a page before
the copies of the PINs and hopes that no cut falls between them.

## What a solution takes

Typed lines from starter to reference, by the rule of the persona rounds: **60** (`lock.c` 41, `policy.c` 13, `pin_check.c` 6). A second
solution, written another way ([another_way](../accepted/l1/another_way)), takes 56. That is far below the limit of 250. **Expect this level to be easy
for strong participants**: the story names both attacks, and the difficulty is in noticing the order of record and answer, not in the
amount of code. [SCENARIO.md](SCENARIO.md) says what could be moved to level 1 and why it was not. Level 2 takes **79** lines
(`journal.c` 54, `lock.c` 25), and none of them is long: the work is to find the order of the writes at a turnover.

## Where people get stuck

| They see | Cause |
|---|---|
| only `constant-time` red, digit 1 named or all digits | early exit in the loop, or a counter in an `if` |
| only `constant-time` red, digits 5 and 6 named | the compare is `memcmp` or two words |
| `constant-time` red with a loop that looks right | the compiler made a branch of it, or `&&` did: the check measures the binary. Look at the disassembly |
| `battery-pull` red at the sixth entry | the answer goes out before the record, or `policy_boot` does not lock |
| `battery-pull` red at the last entry only | the lock-out after the power came back is shorter or longer than 30 s |
| `battery-pull` red after a right entry | the right entry is not on record: the row goes on after the cut |
| `lockout` red with `WRONG` where `LOCKED` was expected | a full five tries after each lock-out |
| `bolt` red with "closed 2.000 s after the last OPEN" | the second `OPEN` does not start the time again |
| level 2: `journal-cuts` red in a turnover | the page with the newest record was erased, or a half erased page was taken for an empty one |
| level 2: `journal-cuts` red in "battery pulled inside a record" | the next record was programmed over the torn one, or a record was believed without its CRC |
| level 2: only `pin-change` red, in "changed PINs, battery pulled at a turnover" | the page with the PIN record was erased and nobody had copied it, or a page with half of its copies was believed |
| level 2: `pin-change` red, neither PIN opens | the change is two records, one that takes the old PIN away and one that brings the new |
| level 2: `tamper` red at the first entry | closing the lid did not take the waiting time back, so short bounces add up |
| level 2: `tamper` red after the manager was there | the answer `OPEN` clears the mark in RAM only |
| level 2: `slot-hiding` red | an early return for the empty slot |

## For the discussion

- NIST SP 800-63B allows at most 100 failures in a row. This lock never stops for good: after 48 minutes of patient guessing the hundredth
  is reached. In the hospital the stock count at each shift takes the place of that limit.
- Aligning the answer to a timer is a real defence. This grader counts instructions and so rejects it
  ([sleep_padding](../redteam/sleep_padding)); the statement says so.
- Real chips add caches, flash wait states and power analysis. "Same number of instructions" is the first step, not the last.
