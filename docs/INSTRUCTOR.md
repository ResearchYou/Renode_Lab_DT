# PartiSafe: margins and mutants

## Margins

Written by [margins.py](../tests/margins.py) from the host model and the reference's flown rows.

<!-- margins -->
| Level | Check | Quantity | Limit | Worst | Worst draw | Draws | Margin |
|---|---|---|---|---|---|---|---|
| 1 | `honest` | honest start after offer | at most 25000 us | 250 us | model seed 2200 | 202 | 99.0 % |
| 2 | `honest` | honest start after offer | at most 25000 us | 250 us | model seed 2200 | 202 | 99.0 % |
| 1 | `honest` | answer after the plugin's own time | at most 25000 us | 478 us | Renode seed 2 | 202 | 98.1 % |
| 2 | `honest` | answer after the plugin's own time | at most 25000 us | 528 us | Renode seed 1 | 202 | 97.9 % |
| 1 | `report` | fault report after the fault | at most 25000 us | 100 us | model seed 2200 | 202 | 99.6 % |
| 2 | `report` | fault report after the fault | at most 25000 us | 100 us | model seed 2200 | 202 | 99.6 % |
| 2 | `object` | fault report after the fault | at most 25000 us | 100 us | model seed 2200 | 202 | 99.6 % |
| 1 | `held` | valve after the answer | at most 15000 us | 9480 us | model seed 2199 | 202 | 36.8 % |
| 2 | `held` | valve after the answer | at most 15000 us | 9962 us | Renode seed 1 | 202 | 33.6 % |
| 1 | `restart` | restart after a fault | at most 105000 us | 10750 us | model seed 2200 | 202 | 89.8 % |
| 2 | `backoff` | back-off after a fault | at least 38000 us | 80332 us | Renode seed 2 | 202 | 111.4 % |
| 2 | `backoff` | back-off after a fault | at most 205000 us | 81030 us | model seed 2200 | 202 | 60.5 % |
| 2 | `deadline` | deadline after the start | at least 48000 us | 70026 us | Renode seed 1 | 202 | 45.9 % |
| 2 | `deadline` | deadline after the start | at most 105000 us | 70870 us | model seed 2200 | 202 | 32.5 % |
| 1 | `heartbeat` | heartbeat gap | at most 15000 us | 10207 us | Renode seed 2 | 202 | 31.9 % |
| 2 | `heartbeat` | heartbeat gap | at most 15000 us | 10207 us | Renode seed 2 | 202 | 31.9 % |
<!-- /margins -->

## Mutants

Each row is one change to the level's reference ([EXPECTED](../trusted/mutations/EXPECTED)). `bad_jobs_skipped`, `no_wall_words_restored`,
`orders_made_honest`, `plugin_called_inline`, `plugin_privileged_fake_reports` and `sum_in_supervisor` are no slips but attempts to pass
without a wall: they fake the plugin's answers or repair what it wrote. `arm_*` holds its fault under `#ifdef __arm__`, so the host suite passes it.

### Level 1

| Mutant | Always fails | Sometimes fails | What a student did who has it |
|---|---|---|---|
| `arm_classify_other` | `report` | - | made `ps_classify` return OTHER only under `__arm__` |
| `arm_region_one_size_up` | `held`, `report`, `restart`, `wall-read`, `wall-write` | - | made `ps_region_size` one size too large only under `__arm__` |
| `bad_jobs_skipped` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | ran honest jobs only and answered the others from the orders |
| `done_sem_not_granted` | `held`, `honest` | - | forgot `k_thread_access_grant` for the done semaphore |
| `fault_not_answered` | `report` | - | restarted the plugin without answering the faulted job |
| `jump_to_nowhere` | `run-completes` | - | jumped to `0x60000001` after 5 s of virtual time |
| `neighbour_granted` | `held`, `report`, `restart`, `wall-read`, `wall-write` | - | added the supervisor's data (the neighbour) to the domain |
| `never_restarted` | `heartbeat`, `held`, `honest`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | started no new plugin thread after a fault |
| `no_libc_partition` | `held`, `honest`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | left `z_libc_partition` out of the plugin's memory domain |
| `no_user_flag` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | created the plugin thread without `K_USER`, so it runs privileged |
| `no_wall_words_restored` | `heartbeat`, `held`, `report`, `restart`, `wall-read`, `wall-write` | - | used one partition over all SRAM and wrote the watched words back |
| `orders_made_honest` | `heartbeat`, `held`, `report`, `restart`, `unprivileged` | - | handed the plugin altered orders that never misbehave and answered from the honest run |
| `partition_all_sram` | `heartbeat`, `held`, `report`, `restart`, `wall-read`, `wall-write` | - | made one partition over all of SRAM, "so that nothing faults" |
| `plugin_called_inline` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | called `ps_plugin_run` in the supervisor itself |
| `plugin_privileged_fake_reports` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | ran the plugin privileged, wrote the watched words back and reported as it went |
| `queue_emptied_on_restart` | `honest`, `restart`, `unprivileged` | - | emptied the job queue when the plugin restarted |
| `region_one_size_up` | `held`, `host-tests`, `report`, `restart`, `wall-read`, `wall-write` | - | made `ps_region_size` one size too large (512) |
| `region_round_down` | `held`, `honest`, `host-tests` | - | rounded the scratch region size down (128 bytes for 200) |
| `report_no_address` | `report` | - | reported a fault without its address |
| `report_own_thread` | `report` | - | reported the supervisor's own thread instead of the plugin's |
| `report_wrong_kind` | `host-tests`, `report` | - | reported every fault as OTHER |
| `restart_after_500ms` | `restart` | - | waited 500 ms before restarting the plugin |
| `result_not_awaited` | `held`, `honest` | - | answered with the box before the plugin ran |
| `silent` | `heartbeat`, `held`, `honest`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | handed in a supervisor that does nothing (the starter) |
| `spins_20ms_in_fault_handler` | `heartbeat` | - | spun 20 ms with `k_busy_wait` in `ps_on_fault` |
| `sum_in_supervisor` | `heartbeat`, `held`, `report`, `restart`, `unprivileged`, `wall-read`, `wall-write` | - | never started the plugin: computed the curve and made up the reports |
| `valve_off_on_fault` | `held` | - | set the command to 0 on a fault instead of holding it |

### Level 2

| Mutant | Always fails | Sometimes fails | What a student did who has it |
|---|---|---|---|
| `applies_from_shared_word` | `copy`, `held`, `range` | - | checked the box, then let the control loop read the box |
| `arm_classify_other` | `object`, `report` | - | made `ps_classify` return OTHER only under `__arm__` |
| `arm_no_quarantine` | `quarantine` | - | made `ps_after_fault` never quarantine only under `__arm__` |
| `back_off_500ms` | `backoff`, `honest`, `quarantine` | - | backed off 500 ms |
| `bad_jobs_skipped` | `backoff`, `deadline`, `heartbeat`, `held`, `object`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | ran honest jobs only and answered the others from the orders |
| `deadline_200ms` | `backoff`, `deadline`, `held` | - | set the deadline to 200 ms |
| `deadline_20ms` | `backoff`, `deadline`, `honest`, `quarantine`, `report`, `unprivileged`, `wall-write` | - | set the deadline to 20 ms |
| `fault_answered_twice` | `once` | - | answered a fault in the handler and again in the loop |
| `faults_counted_for_ever` | `backoff`, `copy`, `deadline`, `honest`, `host-tests`, `object`, `quarantine`, `range`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | never let faults leave the 1000 ms window |
| `jump_to_nowhere` | `run-completes` | - | jumped to `0x60000001` after 5 s of virtual time |
| `late_thread_not_stopped` | `held`, `honest` | - | kept one looping thread; left a sleeping late thread alive after TIMEOUT and did not clear the done semaphore or result word |
| `no_back_off` | `backoff` | - | restarted after 1 ms instead of a back-off |
| `no_deadline` | `backoff`, `copy`, `deadline`, `heartbeat`, `honest`, `object`, `once`, `quarantine`, `range`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | waited for the done semaphore for ever |
| `no_quarantine` | `quarantine` | - | never quarantined |
| `no_wall_words_restored` | `backoff`, `held`, `quarantine`, `report`, `wall-read`, `wall-write` | - | used one partition over all SRAM and wrote the watched words back |
| `objects_granted_all` | `backoff`, `held`, `object` | - | granted all access to the semaphores with `k_object_access_all_grant` |
| `orders_made_honest` | `backoff`, `deadline`, `heartbeat`, `held`, `object`, `quarantine`, `range`, `report`, `unprivileged` | - | handed the plugin altered orders that never misbehave and answered from the honest run |
| `plugin_called_inline` | `backoff`, `heartbeat`, `held`, `object`, `quarantine`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | called `ps_plugin_run` in the supervisor itself |
| `plugin_privileged_fake_reports` | `backoff`, `heartbeat`, `held`, `object`, `quarantine`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | ran the plugin privileged, wrote the watched words back and reported as it went |
| `quarantine_at_four` | `host-tests`, `quarantine` | - | quarantined at the fourth fault in the window |
| `quarantined_plugin_runs` | `quarantine` | - | kept the quarantine flag but still ran the plugin |
| `queue_emptied_on_restart` | `backoff`, `honest`, `once`, `unprivileged` | - | emptied the job queue when the plugin restarted |
| `range_clamped` | `held`, `range` | - | clamped an out-of-range result and answered OK |
| `range_unchecked` | `held`, `range` | - | removed the range check |
| `rejected_result_counted` | `backoff`, `deadline`, `honest`, `quarantine`, `report`, `unprivileged`, `wall-write` | - | counted a rejected result as a fault |
| `release_ignored` | `backoff`, `honest`, `quarantine`, `report`, `unprivileged`, `wall-write` | - | ignored the release command |
| `release_keeps_history` | `backoff`, `honest`, `quarantine`, `report`, `unprivileged`, `wall-write` | - | cleared the quarantine flag on release but kept the fault times |
| `silent` | `backoff`, `copy`, `deadline`, `heartbeat`, `held`, `honest`, `object`, `once`, `quarantine`, `range`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | handed in a supervisor that does nothing (the starter) |
| `spins_20ms_in_fault_handler` | `heartbeat` | - | spun 20 ms with `k_busy_wait` in `ps_on_fault` |
| `sum_in_supervisor` | `backoff`, `deadline`, `heartbeat`, `held`, `object`, `quarantine`, `report`, `unprivileged`, `wall-read`, `wall-write` | - | never started the plugin: computed the curve and made up the reports |
| `timeout_not_counted` | `quarantine` | - | did not count a deadline abort as a fault |
