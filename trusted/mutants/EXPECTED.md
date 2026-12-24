# SkyPatch mutant matrix (sp10 Part 3, extended in sp11)

Each patch in this directory is a unified diff against `reference/station/`, run with
`bash trusted/tools/run_mutant.sh <name>` (copies the tree, applies the patch, runs the
reference winter on the cluster). Host tests do not count as a kill.

Reference winter on the sp11 tree (with the raider and the two STATUS holds): all 11 checks
pass at the default cuts (A 40 %, B 0 ms, C 2 ms) and at the second setting used for the
matrix (A 55 %, B 450 ms, C 15 ms). The expected columns below were written before the
matrix runs and are kept as written; the failed columns are filled from each run's
`check.txt`.

`result_before_record` is left as SURVIVED with a spec-change note: SPEC section 7
`commit-cut` explicitly allows "v1 active or v2 trial" after the cut, and no section of the
spec requires RESULT ok to follow the durable trial record (the proposed tightening would
change section 5 item 1/5 and section 7). `progress_every_frame` is equivalent on the
spec requirement (progress at least every 8 KiB; journal-sector erases <= 4 per station),
with the measured erase and record counts filled in below.

| mutant | what it changes | expected to fail: default (40/0/2) | expected to fail: other (55/450/15) | failed: default | failed: other | verdict: default | verdict: other | run id: default | run id: other |
|---|---|---|---|---|---|---|---|---|---|
| `no_attempt_count` | bootloader writes the trial record with the old `attempts` value instead of `attempts+1` | `trial-cut`, `rollback` | `trial-cut`, `rollback` | | | | | | |
| `confirm_at_boot` | `health_poll` confirms a trial immediately (`if (true)`) without sensor or STATUS | `all-updated`, `trial-cut`, `rollback` | `all-updated`, `trial-cut`, `rollback` | | | | | | |
| `confirm_no_sensor` | health gate waits for STATUS only, ignores `sensor_ready()` | `rollback` | `rollback` | | | | | | |
| `confirm_no_status` | health gate waits for the sensor only, ignores STATUS | `all-updated` | `all-updated` | | | | | | |
| `no_resume` | ignores the journal `ota_progress` (always erases and starts at offset 0) | `resume-after-cut`, `airtime` | `resume-after-cut`, `airtime` | | | | | | |
| `no_progress_record` | `ota_progress` written to the journal is always 0 during the download | `resume-after-cut`, `airtime` | `resume-after-cut`, `airtime` | | | | | | |
| `progress_every_frame` | appends a second journal record after each DATA frame (reference already records one per DATA frame) | none (equivalent on this requirement) | none (equivalent on this requirement) | | | | | | |
| `result_before_record` | RESULT code 0 is sent before the trial record is durable; the trial record is only written just before the update reset | none (SURVIVED: spec change to be decided) | none (SURVIVED: spec change to be decided) | | | | | | |
| `offer_during_trial` | accepts offers while a trial or update reset is pending | `rollback` | `rollback` | | | | | | |
| `strict_counter` | OFFER accepted only for a counter strictly above the stored one | `rollback` | `rollback` | | | | | | |
| `rollback_silent` | bootloader omits the `TS ... ROLLBACK` line on the attempts rollback | `rollback` | `rollback` | | | | | | |
| `no_trial_timeout` | trial timeout raised from 20 s to 200,000 s (never resets) | `all-updated` | `all-updated` | | | | | | |
| `erase_twice` | erases the target slot again on a resumed session while keeping the durable resume offset | `resume-after-cut`, `rollback`, `airtime` | `resume-after-cut`, `rollback`, `airtime` | | | | | | |
| `no_verify` | bootloader jumps to the slot from its header fields without hash/signature/header verification | `forged-rejected` | `forged-rejected` | | | | | | |
| `no_slot_erase` | writes the target slot without erasing its sector first | `erase-discipline` | `erase-discipline` | | | | | | |
| `attempts5` | rolls back after five attempts instead of three (reviewer's sp10 mutant) | `rollback` | `rollback` | | | | | | |
| `nocounter` | the confirm record keeps the old security counter (reviewer's sp10 mutant) | `commit-cut`, `downgrade-rejected` | `commit-cut`, `downgrade-rejected` | | | | | | |
