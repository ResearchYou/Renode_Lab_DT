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

**Checks whose evidence the participant can write: 0 of 9.** What the firmware prints is shown and not read.

The host suite can be fooled by code behind `#if defined(__arm__)`; its areas (compare, policy, state at boot) are judged again in
the run, and four mutants `arm_*` show it.

`PV_RUN_ANYWAY=1` runs the emulation after a red host suite. **It is for the mutant matrix only**, never for a participant's run;
`results.json` then has `run_anyway: true`. The attacks in [redteam/attacks](../redteam/attacks) are patches of the starter, so an
attack that works shows up as a check the starter does not pass. The other two red-team trees are whole firmwares.

## Margins

Written by `python tests/margins.py`. The reference was designed on seeds 1 to 300; the table uses seeds 2001 to 2200.
Numbers with units: [margins.json](margins.json).

<!-- margins -->
| Check | Quantity | Limit | Worst | Draws | Margin |
|---|---|---|---|---|---|
| `answers` | slowest answer | at most 100 ms | 0.0275 | 2, runs of the reference on Renode | 100% |
| `bolt` | longest hold | at most 5.3 s | 5 | 200, host twin | 100% |
| `bolt` | shortest hold | at least 4.7 s | 5 | 200, host twin | 100% |
| `lockout` | slowest answer | at most 100 ms | 0.027 | 2, runs of the reference on Renode | 100% |
| `lockout` | length of the lock-out | at least 29.7 s | 30 | 1, policy.c of the reference | 100% |
| `lockout` | length of the lock-out | at most 30.5 s | 30 | 1, policy.c of the reference | 100% |
| `battery-pull` | slowest answer | at most 100 ms | 0.0235 | 2, runs of the reference on Renode | 100% |
| `battery-pull` | length of the lock-out | at least 29.7 s | 30 | 1, policy.c of the reference | 100% |
| `battery-pull` | length of the lock-out | at most 31 s | 30 | 1, policy.c of the reference | 100% |
| `constant-time` | largest difference | at most 0.5 instructions | 0 | 2, runs of the reference on Renode | 100% |
<!-- /margins -->

The rules leave a correct solution no failure rate: nothing it sees is noisy. The one statistical check is
`constant-time`; it fails a correct solution only if an interrupt falls into two of three cycles of the same kind.

## What a solution takes

Typed lines from starter to reference, by the rule of the persona rounds: **60** (`lock.c` 41, `policy.c` 13, `pin_check.c` 6). A second
solution, written another way ([alt](../accepted/l1/another_way)), takes 56. That is far below the limit of 250. **Expect this level to be easy
for strong participants**: the story names both attacks, and the difficulty is in noticing the order of record and answer, not in the
amount of code. If a round passes at the first run, take the journal's `journal_open` out of the given files (about 20 lines).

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

## For the discussion

- NIST SP 800-63B allows at most 100 failures in a row. This lock never stops for good: after 48 minutes of patient guessing the hundredth
  is reached. In the hospital the stock count at each shift takes the place of that limit.
- Aligning the answer to a timer is a real defence. This grader counts instructions and so rejects it
  ([sleep_padding](../redteam/sleep_padding)); the statement says so.
- Real chips add caches, flash wait states and power analysis. "Same number of instructions" is the first step, not the last.
