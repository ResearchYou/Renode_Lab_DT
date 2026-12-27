# Where the scenario differs from the spec (sw02 and sw03)

The spec is the hub's `factory/plans/stackwatch/SPEC.md`; nothing in the hub is changed. This file
replaces [`SPEC-DELTA-sw02.md`](SPEC-DELTA-sw02.md). The tree's model,
[`trusted/model/watch.py`](../trusted/model/watch.py) (from the hub at `e627963e`), is now the model;
the hub copy is history. Numbers: [`MEASUREMENTS.md`](MEASUREMENTS.md).

## Decided (reviewer, after sw02)

| | Decision | In the tree | Statement must say |
|---|---|---|---|
| D1 | The stack sentinel alone reports an overflow (reason 2); no MPU guard. The guard on this twin ends the job in a usage fault (reason `0x24`, PC `0xa5a5a5a4`), which no firmware can tell from an illegal instruction (`sw02-q1`, again `sw03-first2`). Kconfig cannot build both. | `firmware/prj.conf`: `STACK_SENTINEL=y`, `MPU_STACK_GUARD=n`, `HW_STACK_PROTECTION=n` | a board with an MPU would trap earlier; this twin's guard does not report it |
| D2 | A `k_timer` expires up to a tick early (-497..-1 us), so a 100 ms timer is inside 100 ms. The validator allows 102 000 us. A 100 ms timer is accepted; 100 ms with the record before the pump, and 110 ms, fail (`sw03-q2`, 10 of 10 seeds each). | `watch.HANG_US` | the pump is off within 100 ms; 2 ms more are allowed for the grain of the clock |
| D3 | Healthy jobs are drawn at 36 ms at most, one of 32..36 ms a life. A 40 ms timer is accepted, 30 ms fails on every seed (`sw03-q2`). | `watch.HEALTHY_MAX_US`, `LONG_MIN_US` | a healthy job ends within 40 ms |
| D4 | A `REREAD` line (a job or pointer register read a second time) fails every check but `build`, `host-tests`, `trusted-inputs`, quoting the line. | `watch.evaluate`; row `job_register_read_by_the_firmware` | the job registers are the harness's |
| D5 | A firmware may reset itself once its record is complete. Every boot of a life owes its report and holds the pump while the newest record is owed. | `watch.evaluate`, `run`; rows `self_reset_after_record` (accepted), `self_reset_before_record` (mutant: all checks but `run-completes`) | may reset after the record; `NVIC_SystemReset` needs no config |
| D6 | A worker does one job at a time; the hung job drops to the lowest application priority; a healthy job ends on the tick grid, up to 975 us short. | `watch.dispatched`, `ran_us`; `jobs.c` | |

Other constants the model now has (sw02): fault to handler 153..155 us (thread), 147..149 (interrupt),
116..118 (panic); last `DEPTH` to handler 111..114; 13 levels; boot 118 us; cut to reset 37 us;
report byte and store read under 1 us.

## Found by sw03

1. **The sentinel needs room below the first worker's stack** (section 7, harness `jobs.c`). The
   overflowing level is written before the sentinel is looked at. `stacks` began right after `.bss`,
   with `_kernel` 52 bytes below (`sw03-nm`): an overflow on worker 1 broke the kernel and arrived as
   an MPU fault, recorded as kind 1, on 17 of 40 seeds (`sw03-proof-l2`: every seed with such a life,
   no other). sw02's 30 of 30 was with another layout. The harness now has one unused stack below the
   workers'; then 40 of 40 (`sw03-proof2-l2`). An overflow of worker 2 or 3 writes into the top of the
   stack below it, before the sentinel ends the run of that life. Section 6 rows: none.
2. **Zephyr declares `crc8()`** (`zephyr/sys/crc.h`), with another signature than the report's: a
   student's `static uint8_t crc8(...)` does not build (`sw03-first`). The references call it
   `frame_crc`. A hint or the statement can say so.
3. **A false alarm halts the firmware**, so the drawn fault of that life is not taken. The model took
   it; now as the twin. Rows 27 (`supervision_30ms`) and 30 (`supervision_not_stopped_at_job_end`):
   the "also fails" list has `safe-state` and no longer `record-written`; both still caught by
   `supervision` on every seed.
4. **Level 2 is 31 typed lines, under the gate's 60** (sections 1, 8 gate (a)). Level 1 is 108.
   The given `sw_job_current()` removes the sketch's thread-to-worker table, which was about half of
   its 62. Open: a decision whether level 2 gets more content or the given function goes.
5. The references write no pump line at a boot that owes an acknowledgement (the model's reference
   writes `PUMP 0` first). Both pass.

## Still holds from sw02, for step 4

- A never-sleeping firmware costs about 95 processor seconds a virtual second and 2.7 GB after
  3.3 virtual s (`sw02-load`): the budget and the memory limit must allow for it.
- About 8 MB of Renode memory stays per reset; a run of 8..10 lives peaks at 0.8 GB.

## Section 6 after D1 to D6

Model, 300 seeds a level: reference 1.000; 22 of 22 (L1) and 37 of 37 (L2) mutants caught on every
seed; every accepted alternative passes on every seed. New rows: `supervision_40ms`,
`supervision_100ms`, `self_reset_after_record` accepted; `supervision_100ms_record_first`,
`supervision_110ms`, `self_reset_before_record`, `job_register_read_by_the_firmware` mutants.
`torn_slot_taken_as_occupied` is caught by `ring-sequence` on every seed and by `cut` on 0.607.
