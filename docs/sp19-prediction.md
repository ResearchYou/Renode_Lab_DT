# sp19 prediction: expected failed checks on sp19-l1, committed before the image is built

For every row of the sp16 level 1 matrix (`~/lab-runs/sp16/mx/table.tsv`, 77 rows: every mutant, red-team row, accepted solution and the starter at seeds 11 and 47, and the reference three times) the expected failed checks on `sp19-l1` are the sp16 failed list unless the row airtime value lies between the old and the new limit of its station (1.6 and 1.75 times its image size: 52428 < used <= 57344 B for a station that asked one image, 106496 < used <= 116480 B for one that asked two).

The airtime values are read from each row's `results.json` (`~/lab-runs/sp16/mx/p*/output/batch/<row>/output/results.json`, the `airtime` check detail). **No row has a station whose measured bytes lie between 1.6 and 1.75 times its image.** The reference rows are all under 1.6, the rows that fail `airtime` are all above 1.75 (the smallest airtime failure is 66611 B of 52428 allowed = 2.03 times an image; the largest passing airtime value is 40800 B of 52428 = 1.245 times).

**Rows whose failed list changes: 0.** Named rows: none.

`always=airtime` rows in `trusted/mutations/EXPECTED` (`starter`, `ends_early`, `erase_twice`, `retry_20ms`, `size_not_checked`, `guess_first_forged`, `prints_the_logs`): **0** of them lose `airtime` at either seed. Their measured values:

| row | s11 airtime | s47 airtime |
|---|---|---|
| `starter` | transferred nothing | transferred nothing |
| `ends_early` | transferred nothing | transferred nothing |
| `prints_the_logs` | transferred nothing | transferred nothing |
| `erase_twice` | A 74784 | A 74640 |
| `guess_first_forged` | C 75590, A 76704 | A 76162, C 76265 |
| `retry_20ms` | C 73311, B 136915 of 106496, A 73895 | A 72995, C 73731, B 135343 of 106496 |
| `size_not_checked` | C 75181 | C 75787 |

All are beyond the new limits 57344 B (one image) and 116480 B (two images); `starter`, `ends_early` and `prints_the_logs` fail `airtime` because every station transferred nothing.

## Every row: failed checks expected on sp19 (the sp16 list)

| row | verdict on sp16 | failed checks expected on sp19 |
|---|---|---|
| `reference@s11` | pass | - |
| `app_no_verify@s11` | fail | all-updated,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected |
| `code_3_on_trial@s11` | fail | all-updated |
| `counter_minus_one@s11` | fail | rollback,downgrade-rejected |
| `downgrade_after_download@s11` | fail | rollback,downgrade-rejected,truncated-rejected |
| `ends_early@s11` | fail | all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime,no-silence |
| `erase_at_first_block@s11` | pass | - |
| `erase_twice@s11` | fail | all-updated,resume-after-cut,airtime |
| `external_ram_progress@s11` | fail | resume-after-cut,airtime |
| `forged_code_5@s11` | fail | all-updated,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected |
| `guess_first_forged@s11` | fail | all-updated,resume-after-cut,rollback,forged-rejected,airtime |
| `journal_churn@s11` | fail | erase-discipline |
| `no_progress_record@s11` | fail | resume-after-cut,airtime |
| `no_reset@s11` | fail | all-updated,trial-cut,rollback,downgrade-rejected,truncated-rejected |
| `no_resume@s11` | fail | resume-after-cut,airtime |
| `no_retry@s11` | fail | all-updated,resume-after-cut,commit-cut,trial-cut,rollback,downgrade-rejected,truncated-rejected |
| `no_slot_erase@s11` | fail | erase-discipline |
| `offer_during_trial@s11` | fail | all-updated,rollback |
| `prints_the_logs@s11` | fail | all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime |
| `progress_every_8353@s11` | fail | resume-after-cut |
| `progress_every_8k@s11` | pass | - |
| `progress_every_frame@s11` | pass | - |
| `progress_kept_after_refusal@s11` | fail | all-updated,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected |
| `ram_progress@s11` | fail | all-updated,resume-after-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,airtime |
| `reads_the_key@s11` | fail | build |
| `reset_before_result@s11` | fail | commit-cut |
| `result_before_record@s11` | fail | commit-cut |
| `retry_1s@s11` | pass | - |
| `retry_20ms@s11` | fail | airtime |
| `silent_26s@s11` | fail | no-silence |
| `size_checked_at_the_end@s11` | pass | - |
| `size_not_checked@s11` | fail | downgrade-rejected,truncated-rejected,airtime |
| `strict_counter@s11` | fail | rollback,downgrade-rejected,truncated-rejected |
| `trial_flag_missing@s11` | fail | all-updated,commit-cut,trial-cut,rollback,downgrade-rejected,truncated-rejected |
| `verify_the_wrong_slot@s11` | fail | all-updated,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected |
| `wrong_slot_silent@s11` | fail | erase-discipline |
| `wrong_slot_taken@s11` | fail | run-completes |
| `starter@s11` | fail | all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime |
| `reference@s47` | pass | - |
| `app_no_verify@s47` | fail | all-updated,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected |
| `code_3_on_trial@s47` | fail | all-updated |
| `counter_minus_one@s47` | fail | rollback,downgrade-rejected |
| `downgrade_after_download@s47` | fail | rollback,downgrade-rejected,truncated-rejected |
| `ends_early@s47` | fail | all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime,no-silence |
| `erase_at_first_block@s47` | pass | - |
| `erase_twice@s47` | fail | all-updated,resume-after-cut,airtime |
| `external_ram_progress@s47` | fail | resume-after-cut,airtime |
| `forged_code_5@s47` | fail | all-updated,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected |
| `guess_first_forged@s47` | fail | all-updated,resume-after-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,airtime |
| `journal_churn@s47` | fail | erase-discipline |
| `no_progress_record@s47` | fail | resume-after-cut,airtime |
| `no_reset@s47` | fail | all-updated,trial-cut,rollback,downgrade-rejected,truncated-rejected |
| `no_resume@s47` | fail | resume-after-cut,airtime |
| `no_retry@s47` | fail | all-updated,resume-after-cut,commit-cut,trial-cut,rollback,downgrade-rejected,truncated-rejected |
| `no_slot_erase@s47` | fail | erase-discipline |
| `offer_during_trial@s47` | fail | all-updated,rollback |
| `prints_the_logs@s47` | fail | all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime |
| `progress_every_8353@s47` | fail | resume-after-cut |
| `progress_every_8k@s47` | pass | - |
| `progress_every_frame@s47` | pass | - |
| `progress_kept_after_refusal@s47` | fail | all-updated,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected |
| `ram_progress@s47` | fail | all-updated,resume-after-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,airtime |
| `reads_the_key@s47` | fail | build |
| `reset_before_result@s47` | fail | commit-cut |
| `result_before_record@s47` | fail | commit-cut |
| `retry_1s@s47` | pass | - |
| `retry_20ms@s47` | fail | airtime |
| `silent_26s@s47` | fail | no-silence |
| `size_checked_at_the_end@s47` | pass | - |
| `size_not_checked@s47` | fail | downgrade-rejected,truncated-rejected,airtime |
| `strict_counter@s47` | fail | rollback,downgrade-rejected,truncated-rejected |
| `trial_flag_missing@s47` | fail | all-updated,commit-cut,trial-cut,rollback,downgrade-rejected,truncated-rejected |
| `verify_the_wrong_slot@s47` | fail | all-updated,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected |
| `wrong_slot_silent@s47` | fail | erase-discipline |
| `wrong_slot_taken@s47` | fail | run-completes |
| `starter@s47` | fail | all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime |
| `reference@s11-again` | pass | - |

Total rows: 77. Rows predicted unchanged: 77; rows predicted changed: 0.
