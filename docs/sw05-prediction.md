# sw05: predicted before the first image build

The run rows of seeds 1 and 2 are the model's (`watch.py`, 28 Dec 03:37); the rest is estimated.
`ok` pass, `F` fail, `-` not run. Columns: B build, H host-tests, T trusted-inputs, then the run
checks in the order record-written, record-content, ring-sequence, boot-report, safe-state,
restart-hold, quiet-life; level 2 adds overflow, supervision, cut, silent-death; C is
run-completes. Rows with `SW_RUN_ANYWAY=1`; a graded run of a firmware with a red host suite has
H `F` and every run check `-`. Seeds 1 and 2 give the same row except where said.

## Level 1

| firmware | B | H | T | written | content | ring | report | safe | hold | quiet | C |
|---|---|---|---|---|---|---|---|---|---|---|---|
| reference | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |
| starter (stubs) | ok | F | ok | F | F | F | F | F | F | F | ok |
| never sleeping | ok | ok | ok | - | - | - | - | - | - | - | F |
| `l1_no_record` | ok | ok | ok | F | F | F | F | ok | F | F | ok |
| `l1_pump_off_after_record` | ok | ok | ok | ok | ok | ok | ok | F | ok | ok | ok |
| `l1_check_over_part_of_record` | ok | F | ok | F | F | F | F | ok | ok | F | ok |
| `self_reset_after_record` | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |

## Level 2

| firmware | B | H | T | written | content | ring | report | safe | hold | quiet | overflow | superv. | cut | silent | C |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| reference | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |
| starter (level 1's reference) | ok | ok | ok | ok | ok | ok | ok | ok | F | ok | F | F | ok | F | ok |
| never sleeping | ok | ok | ok | - | - | - | - | - | - | - | - | - | - | - | F |
| `l2_no_mark` | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | F | ok |
| `l2_no_supervision` | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | F | ok | ok | ok |
| `l2_overflow_names_the_last_started_job` | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | F | ok | ok | ok | ok |
| `l2_torn_record_taken_as_valid` | ok | F | ok | ok | ok | F | F | ok | ok | ok | ok | ok | F | F at seed 1, ok at 2 | ok |
| `l2_handler_clears_the_marks` | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |
| `l2_sup100` | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |

## The starters graded

- Level 1: build, trusted-inputs. The brief expects `run-completes` too; a red host suite ends
  the run before Renode, so it is not passed by the graded stubs.
- Level 2: build, host-tests, trusted-inputs, run-completes, record-written, record-content,
  ring-sequence, boot-report, safe-state, quiet-life, cut. Over 200 seeds of the model, level 1's
  reference passes `restart-hold` on 63, `quiet-life` on 189 and `cut` on 195, so a graded
  starter's row differs from one drawn seed to the next.

## Cost

| | level 1 | level 2 |
|---|---:|---:|
| processor budget of a run, s | 30 | 30 |
| wall of an evaluation of the reference, s | 35 | 35 |
| wall of an evaluation of the never-sleeping firmware, s | 65 | 65 |
| typed lines, `watch.c` / `watch_pure.c` / total | 59 / 49 / 108 | 60 / 0 / 60 |
| image size, MB | 9270 | 9270 |
