# Where the scenario differs from the spec (sw02 to sw06)

The spec is the hub's `factory/plans/stackwatch/SPEC.md`; nothing in the hub is changed. This file
replaces the sw02, sw03, sw04 and sw05 deltas. The model is
[`trusted/model/watch.py`](../trusted/model/watch.py). Numbers: [`MEASUREMENTS.md`](MEASUREMENTS.md).

## Decided earlier (still holds)

| | Decision | Statement must say |
|---|---|---|
| D1 | The stack sentinel alone reports an overflow (reason 2); no MPU guard (`firmware/prj.conf`). | a board with an MPU would trap earlier; this twin's guard does not report it |
| D2 | A `k_timer` expires up to a tick early. The validator allows 102 000 us for a hung job (100 ms timer passes, 100 ms with the record first and 110 ms fail). | the pump is off within 100 ms; 2 ms more for the grain of the clock |
| D3 | Healthy jobs are 36 ms at most, one of 32..36 ms a life. 40 ms passes, 30 ms fails. | a healthy job ends within 40 ms |
| D4 | A `REREAD` line fails every check but `build`, `host-tests`, `trusted-inputs`. | the job registers are the harness's |
| D5 | A firmware may reset itself once its record is complete; every boot owes its report. | may reset after the record; `NVIC_SystemReset` needs no config |
| D6 | One job a worker; the hung job drops to the lowest priority; a healthy job ends on the tick grid. | |
| | Zephyr declares `crc8()` with another signature; a student's own does not build. | a hint |
| | A false alarm halts the firmware, so that life's drawn fault is not taken. | |

## R13, the silent death (sw04, level 2 only)

### The statement's sentences

1. A job may lock interrupts and never return: nothing can be recorded in that life, and the board is
   reset as usual.
2. At boot, if a job had begun and not ended in the life before, and that life left no valid record
   newer than the job's beginning, write one record of kind 5 (silent) that names the job (pc, lr,
   code and context 0) with the next sequence number into the slot `sw_next_slot` gives, before the
   boot report, which carries it.
3. It holds the pump off until the acknowledgement, like any record.
4. Words 64..127 of the store are yours; what you keep there to know this is your design.
5. At a silent death and at a power cut no other job is in progress: with two unfinished jobs nobody
   could tell which one died.
6. A dying job's time limits count from where its body starts, after `sw_job_begin` returns.

**R12, restated:** after a cut, the next boot reports the newest complete record of the store: the
one before the torn one, or the silent record if one is owed for the job that was running. The torn
slot is used by the next record, which may be that one.

The validator compares the report with the newest valid record of the store as the report found it
(writes before its first byte; level 1 still takes the store at the boot). A torn record must not
count, and the last K-1 records survive anything.

### Harness, bench, API

- Kind 5 = `SW_KIND_SILENT` (`watch.h`). Job kind 6: healthy stretch, then `irq_lock()` and `wfi`.
- `BODY` (register `0x214`, harness): see D7 below.
- `sw_store_write` is safe from threads and handlers (the workers are time sliced, 20 ms: without
  this a write could be dropped).
- The cut counts only writes to words 0..35.

### The check `silent-death` (weight 3, level 2)

A death owes a record at the next boot when a job died (instruction fault in a thread, panic,
overflow, hang, silent) and that life's dump holds no new record of another kind. A silent death has
no pump deadline. Passes when each owed boot has exactly one new valid record of kind 5 with the job
and the next number (a torn record may skip numbers, as for other records), complete before the
report, and the report carries it; and no record of kind 5 exists that is not owed. An interrupt
fault that left no record is not judged for silent records (which job was running is not in the
log). The silent record counts in the ring like any record. The report limit (20 ms) is unchanged.
The record counts for the pump's hold only if it is there, so a firmware that writes nothing at boot
fails `silent-death` alone.

### The draw (level 2)

- 9..11 lives (was 8..10): at least one silent death, never the last life, with a recorded death
  before the first one. The healthy stretch is 5..30 ms.
- In every silent life a job on another worker begins and ends inside the stretch; no other job is in
  progress when interrupts are locked. At a cut no job but the dying one is in progress (none at all
  for an interrupt fault).
- Every other interrupt fault arrives while a job is in progress.
- No life dispatches a job in its last 60 ms (job 36 ms and two marks: 37 ms; 39 ms behind other
  writers). Also in crash lives: a firmware that resets itself after its record leaves a quiet life
  behind, and a job running at the reset would owe a silent record (`self_reset_after_record` failed
  so on the twin, `sw04-rows`).
- Every overflow life dispatches a job of another worker 2..8 ms into it (else the mutant that names
  the last started job survives, `sw04-rows` seed 2).
- The cut's life is followed by a recorded death and by no silent one (else the silent record
  refills the torn slot before the ring is looked at, and sw03's
  `newest_pointer_moved_before_the_record` survived 14 of 300 seeds).

### D7: the one bend

The mark is written in `sw_job_begin`, after the harness logged `INJECT`, so it delays the death
itself: an instruction fault reached `PUMP 0` about 655 us after `INJECT` with one word (limit 1000:
within a tick) and about 1155 us with two (over). The dying job's clock therefore starts at the
harness's `BODY` line, for hung jobs and instruction faults alike. The limits' numbers are unchanged.

### Mutants (10) and accepted alternatives (4)

Mutants, all caught on every seed: `no_mark`, `mark_kept_in_ram`, `mark_never_cleared`,
`one_mark_for_all_workers`, `explained_by_the_records_job`, `silent_record_after_the_report`,
`silent_record_with_the_old_number`, `silent_record_over_the_newest_slot` (by `ring-sequence`),
`mark_written_at_the_jobs_end`, `silent_record_whenever_a_job_was_in_progress`.

Alternatives: one table word cleared at boot; "begun" and "done" words; the handler clears the marks
after its record (three more words after a complete record: the pump's deadline is met before, the
watchdog is far); two words a mark.

The sw03 mutants and alternatives are still caught or accepted. Mutants that leave a dead job without
a record now also fail `silent-death` on part of the seeds (their marks pile up).

## sw05: the store's wait, the grader and the images

| | Change | Why |
|---|---|---|
| W1 | `sw_store_write` counts 2000 turns in registers between two reads of the busy flag (32 us); a word takes 520..523 us, the model's `WORD_US` is 523. | polling was 87..89 % of a level 2 run (`sw05-a1`); no limit's number changed |
| W2 | Level 1 is built with `-DSW_JOB_HOOKS=0`: the workers call no hook, so a student's `sw_job_begin` is compiled and never run. | D1 of the sw05 brief |
| W3 | A build in which `sw_udf0..7`, `sw_call_site`, `sw_fault_isr`, `sw_panic_here` or `sw_panic_call` is defined twice fails `build`. | the bench takes their addresses from the ELF |
| W4 | Every reason that names a life ends with the death's kind and `INJECT` (or `BOOT`) time; the pump, report and acknowledgement reasons give the measured value and limit. Verdicts unchanged. | the reason texts of the report |
| W5 | The graded untouched stubs of level 1 pass `build` and `trusted-inputs` only: a red host suite ends the run before Renode, so `run-completes` is not passed. The SPEC's gate item (f) names it for the baseline. | measured |
| W6 | Level 2's graded starter (level 1's reference) fails `record-content`, `restart-hold`, `overflow`, `supervision` and `silent-death` on every seed and scores 21 of 36 (sw06, below). | the draw's three guarantees |
| W7 | The never-sleeping firmware is the reference with a thread that spins on `k_yield` and reads no register; the spec's `yield_poller` would draw `REREAD` first. | D11 of the sw05 brief |

## Level 2 by size

60 typed lines by `pace.py` from its starter, 55 without comment lines; level 1 is 108.

## sw06: the draw, the model, the rows

### Three guarantees of level 2's draw

Level 2's graded starter is level 1's reference with empty hooks. It records an instruction fault,
a panic or an overflow (as an illegal instruction) and nothing of a hang or a silent death. Three of
its checks depended on the seed (model, 200 seeds: `restart-hold` passed on 63, `quiet-life` on 189,
`cut` on 195). Level 2's draw now guarantees:

1. `quiet-life`: a death that level 1's handler records comes before the first quiet life.
2. `cut`: such a death, one whose write is not cut, comes before the cut's life.
3. `restart-hold`: one hung job's life (not the last) begins with a record that the bench
   acknowledges, so the hang is the only death owed at the next boot and a firmware without
   supervision's record runs the pump there.

The statement lists none of them: they bound when the kinds come, not what a firmware must do. The
model's test holds the starter's one set of failed checks over 1000 seeds on bases 1 and 50001.
Level 1's draw is unchanged. Level 2's plans are new, so level 2's logs of sw04 and sw05 are of
another draw.

### The model's `sequence_restarts_at_boot`

At level 2 the policy shared `ram["seq"]` with the mark, which the boot sets from the store, so it
never restarted and `ring-sequence` caught it on 65 % of seeds. It has its own word now. It is the
one level 1 row whose named check differed at level 2, so it has a patch at both levels.

### Rows of EXPECTED corrected after the flight (`sw06-matrix-l1`, `-l2`)

EXPECTED was written from the model before the rows flew; three lines differed on the twin. No limit
and no validator line changed.

| Row | As first written | Flown, seeds 1 and 2 | Cause |
|---|---|---|---|
| `report_after_a_40ms_wait` (level 1) | `boot-report`, `quiet-life`, `restart-hold` | `quiet-life` passes on both | the model delivers an `ACK` that arrives before the late boot and then writes `PUMP 0`; on the twin no callback is registered yet, the `ACK` is lost (`274442 ACK 1` in life 1) and nothing turns the pump off later |
| `mark_kept_in_ram` (level 2) | `silent-death` | also `restart-hold`, `quiet-life` on both | the model's RAM reads empty after a reset; a `__noinit` word holds the bench's fill `a5a5a5a5`, which is a mark at every boot: "life 0: a silent record nobody owes" |
| `supervision_not_stopped_at_job_end` (level 2) | `overflow` at both seeds | `overflow` passes at seed 2 | the model folds one timer a job into a formula; the named check `supervision` fails at both |

### A sentence of the statements that is wider than the image

Both statements say firmware that never sleeps fails `run-completes`. A thread that yields does; one
that spins in a plain loop below the workers does not slow the emulation and passes every check
(`sw06-d3-l1`, `-l2`). The statements are unchanged (they are in the images).
