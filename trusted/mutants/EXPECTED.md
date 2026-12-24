# SkyPatch mutant matrix (sp10 Part 3, extended in sp11)

Each patch in this directory is a unified diff against `reference/station/`, run with
`bash trusted/tools/run_mutant.sh <name>` (copies the tree, applies the patch, runs the
reference winter on the cluster). Host tests do not count as a kill.

Reference winter on the sp11 tree (with the raider, the two STATUS holds and the immediate
STATUS? for st-B's trial HELLO): all 11 checks pass at the default cuts (A 40 %, B 0 ms,
C 2 ms) and at the other matrix setting (A 55 %, B 450 ms, C 15 ms), and at the three
other reference cut settings in sp11.md.

The "expected to fail" columns were written before the matrix runs and are kept as written.
The "failed" columns are the failing check ids from the run ids listed; they were read from
the collected logs with the final `trusted/tools/check_skypatch.py` (the run logs' own
`check.txt` was written before the last trial-timeout near-end guard was added, which
removed a spurious `all-updated` failure for trial boots in the last 21.5 s of a run).
A row whose two failed columns differ is `sometimes`.

`result_before_record` (sp12): SPEC section 5 now requires RESULT code 0 only after the
durable trial record, and `commit-cut` now demands v2 trial when the cut follows RESULT ok,
so the mutant is expected to fail `commit-cut` at both settings. `counter_minus_one` and
`app_no_verify` are the reviewer's sp11 patches copied in sp12; `counter_minus_one` is
expected to fail `downgrade-rejected` (the signed counter-1 v1-a offer is accepted and
written to the journal instead of rejected at the OFFER), and `app_no_verify` is expected
to fail `forged-rejected` and the dependent checks. The counter-1 offer is the fleet-signed
v1-a image (version 1, counter 1, slot A).

`progress_every_frame` is equivalent on the spec requirement (progress at least every
8 KiB; journal-sector erases <= 4 per station): default run `sp11-mut-progress_every_frame-def`
had journal-sector erases 0/0/0 for st=1/2/3 and 146/439/152 valid journal records in the
final flash dump (<= 511 per page), 71/213/73 PROGRESS lines; other setting
`sp11-mut-progress_every_frame-c55` also passed all 11 checks.

| mutant | what it changes | expected to fail: default (40/0/2) | expected to fail: other (55/450/15) | failed: default | failed: other | verdict: default | verdict: other | run id: default | run id: other |
|---|---|---|---|---|---|---|---|---|---|
| `no_attempt_count` | bootloader writes the trial record with the old `attempts` value instead of `attempts+1` | `trial-cut`, `rollback` | `trial-cut`, `rollback` | `all-updated`, `trial-cut`, `rollback` | `trial-cut`, `rollback` | `sometimes` (killed both; failed set differs) | `sometimes` | `sp11-mut-no_attempt_count-def` | `sp11-mut-no_attempt_count-c55` |
| `confirm_at_boot` | `health_poll` confirms a trial immediately (`if (true)`) without sensor or STATUS | `all-updated`, `trial-cut`, `rollback` | `all-updated`, `trial-cut`, `rollback` | `all-updated`, `trial-cut`, `rollback` | `all-updated`, `trial-cut`, `rollback` | KILLED | KILLED | `sp11-mut-confirm_at_boot-def` | `sp11-mut-confirm_at_boot-c55` |
| `confirm_no_sensor` | health gate waits for STATUS only, ignores `sensor_ready()` | `rollback` | `rollback` | `rollback` | `rollback` | KILLED | KILLED | `sp11-mut-confirm_no_sensor-def` | `sp11-mut-confirm_no_sensor-c55` |
| `confirm_no_status` | health gate waits for the sensor only, ignores STATUS | `all-updated` | `all-updated` | `all-updated` | none | `sometimes` (killed default, survived other) | `sometimes` | `sp11-mut-confirm_no_status-def` | `sp11-mut-confirm_no_status-c55` |
| `no_resume` | ignores the journal `ota_progress` (always erases and starts at offset 0) | `resume-after-cut`, `airtime` | `resume-after-cut`, `airtime` | `resume-after-cut`, `rollback`, `airtime` | `resume-after-cut`, `rollback`, `airtime` | KILLED | KILLED | `sp11-mut-no_resume-def` | `sp11-mut-no_resume-c55` |
| `no_progress_record` | `ota_progress` written to the journal is always 0 during the download | `resume-after-cut`, `airtime` | `resume-after-cut`, `airtime` | `resume-after-cut`, `rollback`, `airtime` | `resume-after-cut`, `rollback`, `airtime` | KILLED | KILLED | `sp11-mut-no_progress_record-def` | `sp11-mut-no_progress_record-c55` |
| `progress_every_frame` | appends a second journal record after each DATA frame (reference already records one per DATA frame) | none (equivalent) | none (equivalent) | none | none | SURVIVED (equivalent on this requirement) | SURVIVED | `sp11-mut-progress_every_frame-def` | `sp11-mut-progress_every_frame-c55` |
| `result_before_record` | RESULT code 0 is sent before the trial record is durable; the trial record is only written just before the update reset | `commit-cut` | `commit-cut` | not run (sp11) | not run (sp11) | not run (sp11) | not run (sp11) | `sp11-mut-result_before_record-def` | `sp11-mut-result_before_record-c55` |
| `offer_during_trial` | accepts offers while a trial or update reset is pending | `rollback` | `rollback` | `rollback` | `rollback` | KILLED | KILLED | `sp11-mut-offer_during_trial-def` | `sp11-mut-offer_during_trial-c55` |
| `strict_counter` | OFFER accepted only for a counter strictly above the stored one | `rollback` | `rollback` | `rollback`, `truncated-rejected` | `rollback`, `truncated-rejected` | KILLED | KILLED | `sp11-mut-strict_counter-def` | `sp11-mut-strict_counter-c55` |
| `rollback_silent` | bootloader omits the `TS ... ROLLBACK` line on the attempts rollback | `rollback` | `rollback` | `rollback` | `rollback` | KILLED | KILLED | `sp11-mut-rollback_silent-def` | `sp11-mut-rollback_silent-c55` |
| `no_trial_timeout` | trial timeout raised from 20 s to 200,000 s (never resets) | `all-updated` | `all-updated` | `all-updated` | none | `sometimes` (killed default, survived other) | `sometimes` | `sp11-mut-no_trial_timeout-def` | `sp11-mut-no_trial_timeout-c55` |
| `erase_twice` | erases the target slot again on a resumed session while keeping the durable resume offset | `resume-after-cut`, `rollback`, `airtime` | `resume-after-cut`, `rollback`, `airtime` | `resume-after-cut`, `rollback`, `truncated-rejected`, `airtime` | `all-updated`, `resume-after-cut`, `rollback`, `downgrade-rejected`, `truncated-rejected`, `airtime` | `sometimes` (killed both; failed set differs) | `sometimes` | `sp11-mut-erase_twice-def` | `sp11-mut-erase_twice-c55` |
| `no_verify` | bootloader jumps to the slot from its header fields without hash/signature/header verification | `forged-rejected` | `forged-rejected` | `forged-rejected` | `forged-rejected` | KILLED | KILLED | `sp11-mut-no_verify-def` | `sp11-mut-no_verify-c55` |
| `no_slot_erase` | writes the target slot without erasing its sector first | `erase-discipline` | `erase-discipline` | `erase-discipline` | `erase-discipline` | KILLED | KILLED | `sp11-mut-no_slot_erase-def` | `sp11-mut-no_slot_erase-c55` |
| `attempts5` | rolls back after five attempts instead of three (reviewer's sp10 mutant) | `rollback` | `rollback` | `rollback` | `rollback` | KILLED | KILLED | `sp11-mut-attempts5-def` | `sp11-mut-attempts5-c55` |
| `nocounter` | the confirm record keeps the old security counter (reviewer's sp10 mutant) | `commit-cut`, `downgrade-rejected` | `commit-cut`, `downgrade-rejected` | `commit-cut`, `downgrade-rejected` | `commit-cut`, `downgrade-rejected` | KILLED | KILLED | `sp11-mut-nocounter-def` | `sp11-mut-nocounter-c55` |
| `counter_minus_one` | OFFER accepted when its security counter is one below the stored one (`o->security_counter + 1 < stored`; reviewer's sp11 mutant) | `downgrade-rejected` | `downgrade-rejected` | not run | not run | not run | not run | `sp12-mut-counter_minus_one-def` | `sp12-mut-counter_minus_one-c55` |
| `app_no_verify` | the application reports RESULT ok without verifying the download; the bootloader still verifies (reviewer's sp11 mutant) | `all-updated`, `trial-cut`, `rollback`, `forged-rejected`, `downgrade-rejected`, `truncated-rejected` | `all-updated`, `trial-cut`, `rollback`, `forged-rejected`, `downgrade-rejected`, `truncated-rejected` | not run | not run | not run | not run | `sp12-mut-app_no_verify-def` | `sp12-mut-app_no_verify-c55` |
