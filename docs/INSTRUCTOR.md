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
| `run-completes` | end marker, time stamps of n3 and n4, end line of the witness | Renode, n3, n4, witness | no; it can make a run slow, which fails this check |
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

`docs/margins.json` is written by `trusted/tools/margins.py` from winters of the reference.

| Check | Limit | Where it comes from | Reference |
|---|---|---|---|
| `resume-after-cut` | 8,192 bytes beyond the journal | statement: a quarter of an image may be lost to a cut | 0: it records every block |
| `resume-after-cut` | 49,152 bytes of DATA for A's image | 1.5 images: a cut at 85 % and a new start need 1.85 | about 33,700 |
| `airtime` | 1.6 | the same, frames and repeats included | 1.17 |
| `no-silence` | 25 s between two frames | five HELLO periods | 5.5 s |
| `erase-discipline` | 4 erases of the journal | 511 records a page; 73 blocks an image, 3 images | 0 |
| `rollback` | 3 starts | counted by the given bootloader | 3 |
| `run-completes` | 1000 s of processor time | about 3 times the reference | 301 to 318 s |

The slowest and most sparing correct designs stand in `accepted/`: a repeat after 1 s, a record every 7,888 bytes, erase at the
first block, size compared at the end.

A run of the reference takes about 316 s: about 311 s in Renode, 2.4 s for three builds, the rest for comparing 105,000 trusted
files. One processor is enough, because Renode runs the five machines in turn. Memory peaks at 1.17 to 1.29 GB including file
cache, close to a limit of 1280 MiB. The real-time hold of Renode is lifted (`lift_realtime_hold`).
