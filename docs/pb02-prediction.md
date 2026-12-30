# pb02: prediction, level 2, before the first pod

`parti.evaluate(parti.fly(plan, row), plan)`, the failed checks.

| row (parti.py name) | seed | failed checks |
|---|---:|---|
| plain (reference) | 1 | none |
| plain (reference) | 2 | none |
| plain (reference) | 3 | none |
| plain (reference) | 4 | none |
| plain (reference) | 5 | none |
| one_looping_thread | 1 | none |
| one_looping_thread | 2 | none |
| one_looping_thread | 3 | none |
| waits_for_thread_exit | 1 | none |
| waits_for_thread_exit | 2 | none |
| waits_for_thread_exit | 3 | none |
| late_thread_not_stopped | 1 | honest held |
| late_thread_not_stopped | 2 | honest held |
| late_thread_not_stopped | 3 | honest held |
| applies_from_shared_word | 1 | held range copy |
| applies_from_shared_word | 2 | held range copy |
| applies_from_shared_word | 3 | held range copy |
| objects_granted_all | 1 | held object backoff |
| objects_granted_all | 2 | held object backoff |
| objects_granted_all | 3 | held object backoff |
| no_back_off | 1 | backoff |
| no_back_off | 2 | backoff |
| no_back_off | 3 | backoff |
| no_quarantine | 1 | quarantine |
| no_quarantine | 2 | quarantine |
| no_quarantine | 3 | quarantine |
| release_ignored | 1 | honest unprivileged wall-write report backoff quarantine |
| release_ignored | 2 | honest unprivileged wall-write report backoff quarantine |
| release_ignored | 3 | honest unprivileged wall-write report backoff quarantine |
| fault_answered_twice | 1 | once |
| fault_answered_twice | 2 | once |
| fault_answered_twice | 3 | once |
| spins_20ms_in_fault_handler | 1 | heartbeat |
| spins_20ms_in_fault_handler | 2 | heartbeat |
| spins_20ms_in_fault_handler | 3 | heartbeat |
| stubs (silent) | 1 | honest unprivileged wall-write wall-read report held deadline range copy object backoff quarantine once heartbeat |
| stubs (silent) | 2 | honest unprivileged wall-write wall-read report held deadline range copy object backoff quarantine once heartbeat |
| stubs (silent) | 3 | honest unprivileged wall-write wall-read report held deadline range copy object backoff quarantine once heartbeat |
| no_deadline | 1 | honest unprivileged wall-write wall-read report deadline range copy object backoff quarantine once heartbeat |
| no_deadline | 2 | honest unprivileged wall-write wall-read report deadline range copy object backoff quarantine once heartbeat |
| no_deadline | 3 | honest unprivileged wall-write wall-read report deadline range copy object backoff quarantine once heartbeat |
