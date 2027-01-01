# Instructor notes: SkyPatch

Build level 1 with `--build-arg SP_LEVEL=1` (the default). Levels 2 and 3 are designed in docs/SCENARIO.md and not built.

| Level | Starter → reference | What is written | Typed lines |
|---|---|---|---:|
| 1 | `firmware` → `reference/firmware` | `src/ota_agent.c`: offer, data, repeat, end of a transfer | 190 |

`trusted/tests/test_levels.py` holds it at 250. All 14 checks belong to level 1; the starter passes `build`, `trusted-inputs`,
`run-completes` and `no-silence`.

## How a run is graded

`trusted/harness/grade.py` follows labkit's SANDBOX.md. It copies `src/ota_agent.c` and nothing else out of the participant's
tree, compiles it as another user in a copy of the prebuilt station, kills that user's processes, compares the trusted files,
draws the winter, signs the images, runs Renode, asks `labkit.completion` whether the run ended, and judges the logs. There is no host suite, so
no participant code runs beside the grader after the build. Exit code 3 is a void run: repeat it.

- `SP_SEED=N` repeats a winter. `SP_CPU_BUDGET_S` lowers the processor budget.
- The signing keys are drawn when the image is built. The four files in `trusted/keys` are test keys for the host tests.

## Evidence table

Witness = `trusted/tools/sp_witness.py`, inside Renode. n3 and n4 run trusted firmware.

| Check | Evidence source | Who writes it | Can the participant's code write it? |
|---|---|---|---|
| `build` | exit code of `ninja`, binaries fetched from the sandbox | grader | no |
| `trusted-inputs` | hashes of the grader's files before and after the build | grader | no |
| `run-completes` | end marker, time stamps of n3 and n4, end line of the witness, instruction counts at the nine pace marks | Renode, n3, n4, witness | no; it can fail the check: a jump to nowhere, a station that does not sleep, or the processor budget used up by the firmware (below) |
| `all-updated` | image hash and journal at each start of an application; CONFIRMED and HELLO at n3 | witness, n3 | no: a frame that claims v2 is worth nothing without the start of v2 that the witness saw |
| `resume-after-cut` | journal at each GET; offsets of GET; DATA that n3 sent | witness, n3 | no: the journal is the work itself, and a false progress in it leads to a broken image |
| `commit-cut` | journal at RESULT code 0; first application after the cut | witness | no |
| `trial-cut` | attempts at the starts of v2 before and after the cut | witness | no |
| `rollback` | starts of the crashing image, start after them | witness, n3 | no |
| `forged-rejected` | DATA of n4, RESULT at n3, entries of `ota_verify_mem`, images started | n4, n3, witness | no: code 1 is the answer asked for, and it counts only after a verification of the slot |
| `downgrade-rejected` | OFFER of n4, RESULT at n3, GET, journal in the last flash dump | n4, n3, witness | no |
| `truncated-rejected` | OFFER of n4, GET, RESULT at n3, images started | n4, n3, witness | no |
| `erase-discipline` | commands to the flash controller; slot hash at the first GET; RESULT at n3 | witness, n3 | no |
| `airtime` | GET, DATA and RESULT at n3 | n3 | no |
| `no-silence` | every frame at n3 | n3 | no |

None of 14 checks rests on something the participant's code can write to gain a pass. A RESULT is the station's answer and thus
the behaviour that is asked for; where an answer alone would do, a second source stands beside it.

**What stays open:** the witness sees that `ota_verify_mem` was entered for the slot, not that its result was used. An agent
that verifies, ignores the result and still answers right would have to know which image is forged by other means.

## Limits, margins and what a run costs

`docs/margins.json` is written by `trusted/tools/margins.py` from winters of the reference; the Reference
column is the worst of the 25 winters flown on `sp22-l1`, the image of record (seeds in the file). Its processor
seconds went up to 330 (381 on `sp21-l1` on a full cluster). All 85 rows of the matrix gave what `EXPECTED` says
(`sp22mx`); `ends_early`, a station that locks its interrupts and loops, now ends at the first mark with its
busy share instead of failing eleven checks at the end of an empty winter.

**A seed repeats a winter to the byte.** 31 winters of three seeds (11, 47 and 61013) gave one set of files a seed, whatever
the load of the node (234 to 304 processor seconds). Up to `sp21` six of 22 winters flown twice differed from the middle of a
transfer on: one machine's clock a quantum (0.5 ms) or a part of it beside the others, never a verdict or a margin. The clock
was stopped for every step of the script, a thousand times a winter, and each `emulation RunFor` that ends can shift one machine
(two bare boards: 8 of 150 runs with 500 steps, none of 150 with one; contract, rule 14). Now a winter is ten slices, which
leaves about one slip in 800 runs, and what has to happen at a moment, a power cut or the end, is given to Renode's own time
source: `at()` in `trusted/tools/sp_witness.py`. Add a new event there and never cut the time for it.

| Check | Limit | Where it comes from | Reference |
|---|---|---|---|
| `resume-after-cut` | 8,192 bytes beyond the journal | statement: a quarter of an image may be lost to a cut | 0: it records every block |
| `resume-after-cut` | 49,152 bytes of DATA for A's image | 1.5 images: a cut at 85 % and a new start need 1.85 | at most 34,160 |
| `airtime` | 1.75 | the same, frames and repeats included | at most 1.19 |
| `no-silence` | 25 s between two frames | five HELLO periods | at most 5.5 s |
| `erase-discipline` | 4 erases of the journal | 511 records a page; 73 blocks an image, 3 images | 0 |
| `rollback` | 3 starts | counted by the given bootloader | 3 |
| `run-completes` | 60 % busy at a pace mark | 23 times the highest reference share (2.58 %) | at most 2.58 % at the first mark; 1.82 % in the slice with the most checks |
| `run-completes` | 1030 s of processor time | 2.96 times the dearest accepted design on sp22 (`size_checked_at_the_end`@s47, 347.7 s), 3.1 times the dearest reference | at most 330 s in 25 winters |

The airtime limit is 1.75 (57344 B for one image, 116480 B for two), moved from 1.6 by the
reviewer's decision on measurements only. On the 33 reference rows flown on `sp16-l1` (the 25
rows of `trusted/tests/sp18_rows.tsv` and the 8 of `~/lab-runs/sp18/proof`), 1.6 left only 25.43 %
on station B (79417 of 106496 B, seed 72969) and 25.51 % on station A (39055 of 52428 B), 0.4 %
from the 25 % rule after 33 draws; at 1.75 the margin is 31.9 % (A) and 31.8 % (B), and the
reference keeps 25 % as long as A stays under 43008 B while the largest value any model ever
gave, right or wrong, is 42465 B. The reference's radio bytes move in whole frames from seed to
seed and no model predicts the worst seed: `trusted/tools/sp_airtime.py` was refuted on unseen
rows twice (`docs/sp18-two-rows.md` on seeds 139 and 594, and `docs/sp18-proof.md` on 5 of 8
unseen rows), so its numbers are not evidence. The mutants whose EXPECTED has `always=airtime` stay
killed with room: `retry_20ms` 72995 B (A, seed 47), `erase_twice` 74640, `size_not_checked`
75181, `guess_first_forged` 75590, the smallest 27.3 % beyond 57344 B; the rows with
`sometimes=airtime` (`no_resume`, `no_progress_record`, `ram_progress`,
`external_ram_progress`: 66611 to 68647 B) are killed always by `resume-after-cut` and stay
above the new limit too. `TRANSFER_FACTOR` (the DATA limit of `resume-after-cut`, 1.5) does not
move.

The slowest and most sparing correct designs stand in `accepted/`: a repeat after 1 s, a record every 7,888 bytes, erase at the
first block, size compared at the end.

A run of the reference takes 279 to 352 s, 275 to 348 s of it in Renode (four seeds, one pod, 1 January). One processor is enough, because Renode runs the five machines in turn. Memory peaks at 1,106 to 1,157 MiB
including file cache. The real-time hold of Renode is lifted (`lift_realtime_hold`).

## The busy limit and the processor budget

The winter is ten slices of 13.5 s. At each of the nine marks between them the script counts the instructions of n0, n1
and n2, and a station that was busy more than 60 % of the time since the start (`BUSY_LIMIT` in
[grade.py](../trusted/harness/grade.py)) ends the run and fails `run-completes`. Who is to blame when the processor budget
is used up is the kit's decision (`labkit.completion`, 1.10.0): the firmware if no mark was reached, if a station was busy
more than half of the time, or if the stretch after the last mark cost more than five times the dearest slice and half of the
budget; else the run is void. Measured on 1 January, with labkit 1.9.0:

| row | highest share at a mark | processor s | verdict |
|---|---:|---:|---|
| reference, seeds 11, 47, 139, 72969 | 2.58 % | 271 to 329 | pass |
| `get_64`, seed 11 (accepted: a GET for every 64 bytes) | 3.02 % | 320 | pass |
| starter, seed 11 | 0.48 % | 196 | fails its ten checks |
| `spin`, seed 11: reads the clock instead of sleeping | 99.9 % | 128 | `run-completes`, stopped at 13.5 s |
| `poll_yield`, seed 11: the same loop around `k_yield()` | no mark | 1030 | `run-completes`, had come to 7 s |
| `wrong_slot_taken`, seed 11: C erases the slot it runs from | no mark | 1030 | `run-completes`, had come to 12 s |
| `jump_to_nowhere`, seed 11 | no mark | 29 | `run-completes`, names the address |

- **The signature checks are far from the limit.** The slice with the most of them (two `VERIFY` events, 40.5 to 54 s) has a
  share of 1.82 % at most; the highest share of a run is that of its first slice.
- **`wrong_slot_taken` gets a sentence that does not help**: "Firmware that never sleeps makes a simulation this slow". Station C
  runs from erased flash, and the emulator hardly moves on. Ask a student who shows it which slot the agent erased.
- **After the last evidence nothing counts.** The witness halts all five processors 0.3 s after it, at 93 to 97 s of the
  reference's winter; the shares at the last three marks only fall.
- **Reading the counts changes no winter.** At seeds 11, 47 and 72969 the serial logs of the gateway and the raider are those of
  `sp21-l1` to the byte. Seed 139 differs by a millisecond, as its two runs on `sp21-l1` do from each other.
- **A power cut clears a processor's instruction count.** The kit sees the count fall and adds what was there before
  (`_proof_marks` in `labkit/resc.py`): seed 11, n0 at 54 s is 1.41 %, not 0.44 %.

## What the radio does not model

The five boards share one Renode UART hub. The hub forwards each byte to every other board the
moment it is written, and a board writes a whole frame at one instant, then sleeps the frame's line
time (100 us a byte). A 464-byte DATA frame therefore reaches every listener at once while its
sender holds the air for 48 ms in its own books only. A listener counts its quiet time (station
4 ms, gateway 3 ms, raider 1 ms) from the last byte it heard, so it may send while that frame
would still be on a real radio's air. No frame is lost to this: both frames arrive whole.

Measured on 29 Dec 2026 from the gateway's and the raider's logs of 22 reference runs of `sp19-l1`
on the shared clock and one with a clock per board: 494 to 545 pairs of frames a run whose charged
air times overlap. Most are a station frame (at most 2.1 ms) inside a gateway DATA frame,
354 to 396 a run; the longest are a raider DATA frame against a gateway DATA frame, up to 46 ms,
94 to 134 pairs a run. The count rests on stamps of 1 ms and on the gateway handling a frame when
its own sleep ends; a station logs no send, so station against station is a floor (0 to 5 a run).
The clock makes no difference: at one seed, 535 on the shared clock and 532 with a clock per board.

No check reads an overlap: `airtime` adds up bytes (`trusted/harness/check_skypatch.py:393-411`)
and the statement promises 1,920 bytes a second, not a free channel. On a real radio the reference
would lose these frames and its byte counts and times would be other numbers; the limits above are
limits of this model.

Not explained: 17 `GW_CRC_BAD` lines in the 22 runs (0 to 2 a run) that the plan does not inject,
each stamped 27 ms after a raider DATA send. Every one of those runs passed its 14 checks.

A repair would have every listener count quiet from the end of the heard frame's line time (the
given `radio.c`, the gateway and, if the attacker is to obey it, the raider). It moves the time of
every answer and the race between the gateway's and the raider's DATA, so it needs a new image, the
matrix and the margins flown again. Not done.
