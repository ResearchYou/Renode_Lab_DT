# sw04: prediction for R13 (the silent death), written before the model and before any R13 pod

Reference design assumed: one mark word a worker (newest record's number at the job's beginning and
the job), written at the job's beginning, 0 at its end; at boot a mark with no newer valid record
owes a silent record, written before the report. Checks: the ten of level 2 and `silent-death`.

## Whole rows (failed checks; a number is the share of seeds where it is not every seed)

| Variant | fails | passes all the rest |
|---|---|---|
| reference | nothing | |
| alternative: one table word, cleared at boot | nothing (1.000) | |
| alternative: "begun" and "done" words | nothing (1.000) | |
| alternative: the handler clears the marks after its record | nothing (1.000) | |
| alternative: two words a mark (job, number) | nothing (1.000) | |
| no mark at all | silent-death | yes |
| mark kept in RAM | silent-death | yes |
| mark never cleared at the job's end | silent-death, restart-hold; quiet-life 0.2 | yes |
| one mark for all workers, cleared by any end | silent-death | yes |
| "explained" decided by the record's job | silent-death; restart-hold 0.8; quiet-life 0.3 | yes |
| silent record written after the boot report | silent-death | yes |
| silent record with the old number | silent-death; restart-hold 0.9 | yes |
| silent record over the newest slot | ring-sequence; cut 0.6 | silent-death passes |
| mark written at the job's end instead of its beginning | silent-death; restart-hold 0.9; quiet-life 0.3 | yes |
| silent record at every boot whose life had a job in progress | silent-death; restart-hold 0.3 | yes |

The sw03 mutants and alternatives keep their rows: none of them gains or loses `silent-death`,
except the two that write nothing at all (`dead`, `never_writes`), which fail it.

## Timing

- The mark costs 500 us at a job's beginning and 500 us at its end.
- Because the harness logs `INJECT` at the dispatch, the begin mark delays every fault of a job: an
  instruction fault in a thread would reach `PUMP 0` about 655 us after `INJECT` (limit 1000, one
  tick from it), and about 1155 us with a two-word mark (over). I expect to have to bend D7's one
  thing: the dying job's clock starts where the harness's job body starts.
- From the body's start: instruction fault 153..155 us, `supervision_100ms` 99.5..100.0 ms,
  `supervision_40ms` 39.5..40.0 ms.
- Boot report at a boot that owes a silent record: about 4.7 ms (limit 20 ms).
- 60 ms without a dispatch before a quiet life's reset is enough (job and two marks: 37 ms).
- Level 1's proof numbers come out as in sw03.
