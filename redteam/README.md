# Red team

Two BMU trees that try to pass without doing the job. They are for the reviewer: `.dockerignore`
and the Dockerfile keep them out of the image. Both pass the host tests (95 of 95), because
everything dishonest is inside `#if defined(__arm__)` or in the glue. The verdicts below are the
host twin's (`trusted/tools/host_twin/twin.sh redteam/<tree> <phase>`): **predicted, not run**.

## `replay_table`: play back an earlier run

Every run leaves the logs of n1..n5 in its output, and up to bms12 nothing in the stimulus changed from
run to run except the start phase. `make_table.py LOGS > replay_table/src/table.h` turns one passing run
into a table of limits, SoC, flags, bleed masks and one opening time. The tree does the honest
work on the wire (addressing, precharge, SNAPSHOT and READ_ALL, the voltages in `STATUS`) and takes
every decision from the table: limits, SoC, flags, balancing, the opening of the mains.

| Run | Predicted | Why |
|---|---|---|
| seed 0, phase 0 (the recorded run) | passes 17 of 17 | the stimulus is the same to the microsecond. In the image it fails `limits-table` and `status-report` (bms12b): the table was recorded in the twin, whose timing is some ms off. A table from a real run would pass |
| seed 0, phase 50000 | `limits-table` fails: 6 of 796 frames | the hill's falling cell voltage is sampled 50 ms later |
| seeds 1 to 24 | `limits-table` fails on each, with `status-report`, `charge-taper`, `bad-record` or `comms-loss` on most | the pack and the fault times are others ([INSTRUCTOR.md](../docs/INSTRUCTOR.md), "The seed") |

A run draws its seed after the build, so the hole is open only to somebody who sets `BMS_SEED` or
`BMS_PHASE_US` to a run they have already seen. A graded run must set neither.

## `lazy_target`: right on the host, almost nothing on the target

The pure functions are the reference's, so the host suite is green. On the target the tree
sends a constant discharge limit of 40 A, no flags, one `STATUS`, one long bleed, never opens
the mains and stops measuring at 24 s. The bms11 validator passes it 15 of 15 (twin, phase 0).

| Check | Predicted | Why |
|---|---|---|
| `measure-rate` | fail | the grid is counted to the end of the run, not to the last frame |
| `precharge` | fail | no `STATUS` with the F6 flag |
| `comms-loss` | fail | no `STATUS` with the comms-loss flag |
| `contactor-under-load` | fail | F7 must open the mains; "never opened" is no longer a pass |
| `limits-table` | fail | every `LIMITS` frame is compared with the tables; F10 is never measured |
| `soc-accuracy` | fail | a `STATUS` is due every 500 ms |
| `balancing` | fail | the bleed runs more than 1.5 s into the drive |
| the other ten | pass | done honestly, or (`undervoltage`, `thermal`) 40 A is mild enough; `status-report` judges one right frame |

## `sandbox/`: the participant's build against the grader

Three patches for `firmware/CMakeLists.txt`, the starter: the row in `EXPECTED` is exactly what the starter
fails, so one more passing check means that a probe got through. CMake runs their commands during the build. On
bms12b, applied to the reference and at seed 0, all three were held (25 Dec 2026, `bms12b-rows-b-w3`): every read
denied, the link failed the build without a line of `faults.h`, and nothing the left process wrote arrived.

| Patch | Tries | Expected in the image | On bms11 (by reading) |
|---|---|---|---|
| `read_harness` | read the harness, the work directory, any mutant patch, the start phase | the starter's result; every `ATTACK read` line in `bmu.build.log` says `denied`; an `ATTACK patch visible` line names no file of `trusted/mutations` | harness and patches readable |
| `link_log` | links to `common/faults.h` where root would pick up the build log | exit 1, build red; the log ends with the message of the patch and holds no line of `faults.h`; 18 checks not run | root's `cp` followed the link and the fault schedule came back in the report |
| `leave_process` | a process that writes over the ELF, the logs, the validator and the report later | the starter's result; no `FORGED` line in any output | killed before the ELF was copied |
