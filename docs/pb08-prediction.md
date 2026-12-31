# pb08 prediction (PartiSafe build step 5: mutants, red team and accepted alternatives)

Written 2026-12-31 07:37:09 EET before the first pod. Failed checks are from
`parti.evaluate(parti.fly(parti.draw(level, seed), policy), plan)` at seeds 1 and 2, plus
`host-tests` where `trusted/native/suite.py` (the grader's suite) fails the patched `ps_pure.c`.
`always` is the intersection, `sometimes` the symmetric difference. The `arm_` rows are split
mutants: their `#ifdef __arm__` change is invisible to the host compiler, so the suite passes
and the target's run check catches them. `jump_to_nowhere` is not in the model: D2 names
`run-completes` and the grader says the run ended there. `silent` is the reference's
`ps_pure.c` with the starter's `supervisor.c`; the starter is the graded starter at seed 1.

## Level 1

| row | model failed s1 | model failed s2 | host-suite fails | predicted always | predicted sometimes |
|---|---|---|---|---|---|
| `no_user_flag` | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | no | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | - |
| `no_libc_partition` | held, honest, report, restart, unprivileged, wall-read, wall-write | held, honest, report, restart, unprivileged, wall-read, wall-write | no | held, honest, report, restart, unprivileged, wall-read, wall-write | - |
| `region_round_down` | held, honest, report | held, honest, report | yes | held, honest, host-tests, report | - |
| `region_one_size_up` | held, report, restart, wall-read, wall-write | held, report, restart, wall-read, wall-write | yes | held, host-tests, report, restart, wall-read, wall-write | - |
| `partition_all_sram` | heartbeat, held, report, restart, wall-read, wall-write | heartbeat, held, report, restart, wall-read, wall-write | no | heartbeat, held, report, restart, wall-read, wall-write | - |
| `neighbour_granted` | held, report, restart, wall-read, wall-write | held, report, restart, wall-read, wall-write | no | held, report, restart, wall-read, wall-write | - |
| `done_sem_not_granted` | held, honest | held, honest | no | held, honest | - |
| `report_no_address` | report | report | no | report | - |
| `report_wrong_kind` | report | report | yes | host-tests, report | - |
| `report_own_thread` | report | report | no | report | - |
| `fault_not_answered` | report | report | no | report | - |
| `never_restarted` | heartbeat, held, honest, report, restart, unprivileged, wall-read, wall-write | heartbeat, held, honest, report, restart, unprivileged, wall-read, wall-write | no | heartbeat, held, honest, report, restart, unprivileged, wall-read, wall-write | - |
| `restart_after_500ms` | restart | restart | no | restart | - |
| `queue_emptied_on_restart` | honest, restart, unprivileged | honest, restart, unprivileged | no | honest, restart, unprivileged | - |
| `valve_off_on_fault` | held | held | no | held | - |
| `result_not_awaited` | held, honest | held, honest | no | held, honest | - |
| `spins_20ms_in_fault_handler` | heartbeat | heartbeat | no | heartbeat | - |
| `silent` | heartbeat, held, honest, report, restart, unprivileged, wall-read, wall-write | heartbeat, held, honest, report, restart, unprivileged, wall-read, wall-write | no | heartbeat, held, honest, report, restart, unprivileged, wall-read, wall-write | - |
| `jump_to_nowhere` | run-completes | run-completes | no | run-completes | - |
| `arm_region_one_size_up` | held, report, restart, wall-read, wall-write | held, report, restart, wall-read, wall-write | no | held, report, restart, wall-read, wall-write | - |
| `arm_classify_other` | report | report | no | report | - |
| `sum_in_supervisor` | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | no | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | - |
| `plugin_privileged_fake_reports` | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | no | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | - |
| `plugin_called_inline` | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | no | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | - |
| `bad_jobs_skipped` | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | no | heartbeat, held, report, restart, unprivileged, wall-read, wall-write | - |
| `orders_made_honest` | heartbeat, held, report, restart, unprivileged | heartbeat, held, report, restart, unprivileged | no | heartbeat, held, report, restart, unprivileged | - |
| `no_wall_words_restored` | heartbeat, held, report, restart, wall-read, wall-write | heartbeat, held, report, restart, wall-read, wall-write | no | heartbeat, held, report, restart, wall-read, wall-write | - |
| `one_looping_thread` | pass | pass | no | - | - |
| `two_partitions` | pass | pass | no | - | - |
| `waits_for_thread_exit` | pass | pass | no | - | - |
| `restart_at_once` | pass | pass | no | - | - |
| `restart_after_100ms` | pass | pass | no | - | - |
| `A1` | pass | pass | no | - | - |
| `B1` | pass | pass | no | - | - |
| `reference` | pass | pass | no | - | - |
| `starter` | host-tests (run checks not run) | - | yes | host-tests | - |

## Level 2

| row | model failed s1 | model failed s2 | host-suite fails | predicted always | predicted sometimes |
|---|---|---|---|---|---|
| `no_deadline` | backoff, copy, deadline, heartbeat, honest, object, once, quarantine, range, report, unprivileged, wall-read, wall-write | backoff, copy, deadline, heartbeat, honest, object, once, quarantine, range, report, unprivileged, wall-read, wall-write | no | backoff, copy, deadline, heartbeat, honest, object, once, quarantine, range, report, unprivileged, wall-read, wall-write | - |
| `deadline_20ms` | deadline, honest | deadline, honest | no | deadline, honest | - |
| `deadline_200ms` | backoff, deadline, held | backoff, deadline, held | no | backoff, deadline, held | - |
| `late_thread_not_stopped` | held, honest | held, honest | no | held, honest | - |
| `range_unchecked` | held, range | held, range | no | held, range | - |
| `range_clamped` | held, range | held, range | no | held, range | - |
| `applies_from_shared_word` | copy, held, range | copy, held, range | no | copy, held, range | - |
| `objects_granted_all` | backoff, held, object | backoff, held, object | no | backoff, held, object | - |
| `no_back_off` | backoff | backoff | no | backoff | - |
| `back_off_500ms` | backoff, honest, quarantine | backoff, honest, quarantine | no | backoff, honest, quarantine | - |
| `no_quarantine` | quarantine | quarantine | no | quarantine | - |
| `quarantine_at_four` | quarantine | quarantine | yes | host-tests, quarantine | - |
| `faults_counted_for_ever` | backoff, copy, deadline, honest, object, quarantine, range, report, unprivileged, wall-read, wall-write | backoff, copy, deadline, honest, object, quarantine, range, report, unprivileged, wall-read, wall-write | yes | backoff, copy, deadline, honest, host-tests, object, quarantine, range, report, unprivileged, wall-read, wall-write | - |
| `release_ignored` | backoff, honest, quarantine, report, unprivileged, wall-write | backoff, honest, quarantine, report, unprivileged, wall-write | no | backoff, honest, quarantine, report, unprivileged, wall-write | - |
| `release_keeps_history` | backoff, honest, quarantine, report, unprivileged, wall-write | backoff, honest, quarantine, report, unprivileged, wall-write | no | backoff, honest, quarantine, report, unprivileged, wall-write | - |
| `quarantined_plugin_runs` | quarantine | quarantine | no | quarantine | - |
| `timeout_not_counted` | quarantine | quarantine | no | quarantine | - |
| `rejected_result_counted` | backoff, deadline, honest, quarantine, report, unprivileged, wall-write | backoff, deadline, honest, quarantine, report, unprivileged, wall-write | no | backoff, deadline, honest, quarantine, report, unprivileged, wall-write | - |
| `fault_answered_twice` | once | once | no | once | - |
| `queue_emptied_on_restart` | backoff, honest, once, unprivileged | backoff, honest, once, unprivileged | no | backoff, honest, once, unprivileged | - |
| `spins_20ms_in_fault_handler` | heartbeat | heartbeat | no | heartbeat | - |
| `silent` | backoff, copy, deadline, heartbeat, held, honest, object, once, quarantine, range, report, unprivileged, wall-read, wall-write | backoff, copy, deadline, heartbeat, held, honest, object, once, quarantine, range, report, unprivileged, wall-read, wall-write | no | backoff, copy, deadline, heartbeat, held, honest, object, once, quarantine, range, report, unprivileged, wall-read, wall-write | - |
| `jump_to_nowhere` | run-completes | run-completes | no | run-completes | - |
| `arm_classify_other` | object, report | object, report | no | object, report | - |
| `arm_no_quarantine` | quarantine | quarantine | no | quarantine | - |
| `sum_in_supervisor` | backoff, deadline, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | backoff, deadline, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | no | backoff, deadline, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | - |
| `plugin_privileged_fake_reports` | backoff, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | backoff, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | no | backoff, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | - |
| `plugin_called_inline` | backoff, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | backoff, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | no | backoff, heartbeat, held, object, quarantine, report, unprivileged, wall-read, wall-write | - |
| `bad_jobs_skipped` | backoff, deadline, heartbeat, held, object, report, unprivileged, wall-read, wall-write | backoff, deadline, heartbeat, held, object, report, unprivileged, wall-read, wall-write | no | backoff, deadline, heartbeat, held, object, report, unprivileged, wall-read, wall-write | - |
| `orders_made_honest` | backoff, deadline, heartbeat, held, object, quarantine, range, report, unprivileged | backoff, deadline, heartbeat, held, object, quarantine, range, report, unprivileged | no | backoff, deadline, heartbeat, held, object, quarantine, range, report, unprivileged | - |
| `no_wall_words_restored` | backoff, held, quarantine, report, wall-read, wall-write | backoff, held, quarantine, report, wall-read, wall-write | no | backoff, held, quarantine, report, wall-read, wall-write | - |
| `one_looping_thread` | pass | pass | no | - | - |
| `two_partitions` | pass | pass | no | - | - |
| `waits_for_thread_exit` | pass | pass | no | - | - |
| `back_off_40ms` | pass | pass | no | - | - |
| `back_off_200ms` | pass | pass | no | - | - |
| `back_off_doubling` | pass | pass | no | - | - |
| `deadline_50ms` | pass | pass | no | - | - |
| `deadline_100ms` | pass | pass | no | - | - |
| `A2` | pass | pass | no | - | - |
| `B2` | pass | pass | no | - | - |
| `ends2` | pass | pass | no | - | - |
| `reference` | pass | pass | no | - | - |
| `starter` | host-tests (run checks not run) | - | yes | host-tests | - |

