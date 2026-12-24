# SkyPatch mutant matrix (sp10 Part 3)

Each patch in this directory is a unified diff against `reference/station/`, run with
`bash trusted/tools/run_mutant.sh <name>` (copies the tree, applies the patch, runs the
reference winter on the cluster). Host tests do not count as a kill.

Baseline for every run of the reference winter without a raider (sp11): the three security
checks `forged-rejected`, `downgrade-rejected`, `truncated-rejected` fail in every run
(no raider offers exist); the mutant verdict is about the eight honest-path checks
`all-updated`, `resume-after-cut`, `commit-cut`, `trial-cut`, `rollback`,
`erase-discipline`, `airtime`, `no-halt`. Only those failures are listed below unless a
baseline security check changes.

The "expected to fail" column was written before the runs; the "failed" column is filled
from each run's `check.txt`.

| mutant | what it changes | expected to fail (before run) | failed | verdict | run id |
|---|---|---|---|---|---|
| `no_attempt_count` | bootloader writes the trial record with the old `attempts` value instead of `attempts+1` | `trial-cut`, `rollback` (v2-bad never reaches 3 attempts and never rolls back) | `trial-cut`, `rollback` | KILLED | `sp10-mut-no_attempt_count` |
| `confirm_at_boot` | `health_poll` confirms a trial immediately (`if (true)`) without sensor or STATUS | `trial-cut` (confirm sent before the cut; attempts not raised after), `rollback` (gateway saw no CONFIRMED, so no v2-bad OFFER) | `trial-cut`, `rollback` | KILLED | `sp10-mut-confirm_at_boot` |
| `confirm_no_sensor` | health gate waits for STATUS only, ignores `sensor_ready()` | `rollback` (bad app confirms v2-bad as active, so no rollback; maybe `all-updated` if the bad app final HELLO still shows v2 but no rollback) | `rollback` | KILLED | `sp10-mut-confirm_no_sensor` |
| `confirm_no_status` | health gate waits for the sensor only, ignores STATUS | none expected: winter confirmation still follows the 1 s sensor (STATUS arrives later); no check requires the STATUS wait | none of the eight | SURVIVED | `sp10-mut-confirm_no_status` |
| `no_resume` | ignores the journal `ota_progress` (always erases and starts at offset 0) | `resume-after-cut`, `airtime` | `resume-after-cut`, `airtime` | KILLED | `sp10-mut-no_resume` |
| `no_progress_record` | `ota_progress` written to the journal is always 0 during the download | `resume-after-cut`, `airtime` | `resume-after-cut`, `airtime` | KILLED | `sp10-mut-no_progress_record` |
| `progress_every_frame` | appends a second journal record after each DATA frame (reference already records one per DATA frame) | none expected (`progress_every_frame` satisfies the "at least every 8 KiB" rule; journal page still fits under 511 records) | none of the eight | SURVIVED | `sp10-mut-progress_every_frame` |
| `result_before_record` | RESULT code 0 is sent before the trial record is durable; the trial record is only written just before the update reset | maybe `commit-cut` (cut 2 ms after RESULT leaves v1 active — allowed by the rule — and the station re-offers/retries), otherwise none | none of the eight | SURVIVED | `sp10-mut-result_before_record` |
| `offer_during_trial` | accepts offers while a trial or update reset is pending | `rollback` (the repeated v2 offer overwrites the trial/confirmed slot), maybe `all-updated`/`trial-cut` | `rollback` | KILLED | `sp10-mut-offer_during_trial` |
| `strict_counter` | OFFER accepted only for a counter strictly above the stored one | `rollback` (v2-bad with counter 2 equals stored 2 and is rejected as downgrade) | `rollback` | KILLED | `sp10-mut-strict_counter` |
| `rollback_silent` | bootloader omits the `TS ... ROLLBACK` line on the attempts rollback | `rollback` (no ROLLBACK line after v2-bad) | `rollback` | KILLED | `sp10-mut-rollback_silent` |
| `no_trial_timeout` | trial timeout raised from 20 s to 200,000 s (never resets) | none expected: no trial in the winter waits 20 s without confirm (v2-bad resets itself at 3 s) | none of the eight | SURVIVED | `sp10-mut-no_trial_timeout` |
| `erase_twice` | erases the target slot again on a resumed session while keeping the durable resume offset | `resume-after-cut` (the prefix is lost: second download after bad-header RESULT code 4 exceeds 1.25x), `airtime` | `resume-after-cut`, `rollback`, `airtime` | KILLED | `sp10-mut-erase_twice` |
| `no_verify` | bootloader jumps to the slot from its header fields without hash/signature/header verification | none expected on the honest path (all images are valid); raider checks should expose it (it failed rollback in the run because the trial boot of v2-bad never reaches a third attempts boot in 120 s) | `rollback` | KILLED | `sp10-mut-no_verify` |
| `no_slot_erase` | writes the target slot without erasing its sector first | none expected (slot B starts blank 0xFF; for v2-bad the un-erased slot A fails verification and the bootloader rolls back anyway, which `rollback` accepts) | none of the eight | SURVIVED | `sp10-mut-no_slot_erase` |
