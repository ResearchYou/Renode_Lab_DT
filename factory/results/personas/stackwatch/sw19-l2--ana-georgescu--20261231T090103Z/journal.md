# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md, README and the starter. Level 1 code is clean. Level 2 needs:
- per-worker job tracking via sw_job_begin/end (jobs 10..99),
- overflow (kind 3) from fatal stack check, pump off first,
- hang watchdog per worker (kind 4), threshold well above 36 ms and below 100 ms,
- persistent in-progress marker in store words 65+ for silent death (kind 5) and cut,
- boot path writes owed silent record before report, clears markers, leaves ack word 64 alone.

Realism notes to keep: record write is 9 * ~523 us = ~4.7 ms, so the 3000 us R9 budget cannot be for the
whole record; it must be for pump-off after last DEPTH. Also k_sleep tick check is the only overflow
detector here (no MPU guard), which is why the job sleeps a tick per recursion level.

Baseline starter run (run 1): confirmed bench resets ~177 ms after a death (watchdog), BODY n w gives
the worker 1..3, fatal overflow reason arrives in our handler with the right worker, and illegal_t/panic
need the job id from the hook rather than worker number. Cut tears slot 1 after 7 words.

## Block 1, run 2 (~min 25)
Doing: wrote per-worker active_job + k_timer 90 ms hang watchdog, persistent markers at store words
65..70 {commit, begin_seq}, boot-time owed-silent check into sw_next_slot before report, overflow
reason mapped to kind 3 with zero fields.
Expect: all level-1 checks plus overflow/supervision/cut/silent-death green.
Result: all 15/15 checks pass, 36/36, task 5/5 (seed 1145633573). Overflow pump-off was fast,
hang detected by the 90 ms timer, cut recovered the previous record and silent-death got kind 5
before the boot report.
Feeling: confidence 5/5; pleasantly clean task.

Mentor notes / realism issues:
- R9's 3000 us limit cannot include writing the 9-word record (~4.7 ms at 523 us/word); it is
  really the pump-off deadline, and the record lands later. The wording could mislead students.
- No MPU stack guard here: overflow is only caught at the next k_sleep sentinel check, so the
  job has to sleep per recursion level. On real nRF52/STM32 with HW stack protection the fault
  would fire immediately with a real stacked PC/LR; here pc/lr for kind 3 are forced to 0.
- The twin resets ~177 ms after a death via its own watchdog; a real board would need a real
  watchdog/reset policy (we rely on the bench reset while idling).
- Workers time-slice and several jobs can run at once; store hooks cost ~0.5-1 ms per job.
- Students will struggle most with the begin-sequence comparison for silent death vs. torn cut
  records, and with per-worker (not global) job/watchdog state.

BLOCK DONE