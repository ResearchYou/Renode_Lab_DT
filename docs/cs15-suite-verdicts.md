# cs15: host suite verdicts before and after the failure-line change

Seed 2, `tests/local_suite.py` (native host suite); before = 136d7d1f and after = cs15 head.
The cases, inputs, expected values and verdicts are unchanged; only a failing line's message
changed (`expected ..., got ...`). Two level 2 trees (`ack_before_write`, `counter_in_ram`)
use Zephyr `k_work` APIs and do not build on the host (0 of 103 cases right, the same before
and after, as cs14 recorded).

| Tree | Level | Right of total before | Right of total after | Equal |
|---|---:|---:|---:|---|
| `l1/accepted/alt1_ccsds_bits` | 1 | 66 of 66 | 66 of 66 | yes |
| `l1/accepted/alt2_tc_window` | 1 | 66 of 66 | 66 of 66 | yes |
| `l1/accepted/alt3_modes_guards` | 1 | 66 of 66 | 66 of 66 | yes |
| `l1/accepted/alt4_hk_be32` | 1 | 66 of 66 | 66 of 66 | yes |
| `l1/accepted/alt5_tc_xor` | 1 | 66 of 66 | 66 of 66 | yes |
| `l1/accepted/alt6_keepalive_late` | 1 | 66 of 66 | 66 of 66 | yes |
| `l1/mutant/counter_ge` | 1 | 65 of 66 | 65 of 66 | yes |
| `l1/mutant/debounce_total` | 1 | 65 of 66 | 65 of 66 | yes |
| `l1/mutant/hk_stale` | 1 | 66 of 66 | 66 of 66 | yes |
| `l1/mutant/rate_le_2` | 1 | 64 of 66 | 64 of 66 | yes |
| `l1/mutant/refused_keeps_counter` | 1 | 63 of 66 | 63 of 66 | yes |
| `l1/mutant/trip_at_39` | 1 | 61 of 66 | 61 of 66 | yes |
| `l1/mutant/trip_at_40` | 1 | 65 of 66 | 65 of 66 | yes |
| `l1/mutant/window_65` | 1 | 64 of 66 | 64 of 66 | yes |
| `l1/reference` | 1 | 66 of 66 | 66 of 66 | yes |
| `l1/starter` | 1 | 15 of 66 | 15 of 66 | yes |
| `l2/accepted/alt1_ccsds_bits` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/accepted/alt2_tc_window` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/accepted/alt3_modes_guards` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/accepted/alt4_hk_be32` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/accepted/alt5_tc_xor` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/accepted/alt6_keepalive_late` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/accepted/gate_planner` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/mutant/ack_before_write` | 2 | 0 of 103 | 0 of 103 | yes |
| `l2/mutant/adcs_never` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/mutant/adcs_timeout_300` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/mutant/boots_to_safe` | 2 | 86 of 103 | 86 of 103 | yes |
| `l2/mutant/copies_in_turn` | 2 | 88 of 103 | 88 of 103 | yes |
| `l2/mutant/counter_in_ram` | 2 | 0 of 103 | 0 of 103 | yes |
| `l2/mutant/fault_split` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/mutant/latch_1_report` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/mutant/latch_ge_4` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/mutant/latch_no_retry` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/mutant/level1_solution` | 2 | 80 of 103 | 80 of 103 | yes |
| `l2/mutant/no_crc` | 2 | 97 of 103 | 97 of 103 | yes |
| `l2/mutant/one_copy` | 2 | 91 of 103 | 91 of 103 | yes |
| `l2/mutant/payload_never` | 2 | 98 of 103 | 98 of 103 | yes |
| `l2/mutant/payload_whenever_sun` | 2 | 100 of 103 | 100 of 103 | yes |
| `l2/mutant/planner_no_eclipse` | 2 | 101 of 103 | 101 of 103 | yes |
| `l2/mutant/planner_split` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/mutant/record_split` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/reference` | 2 | 103 of 103 | 103 of 103 | yes |
| `l2/starter` | 2 | 73 of 103 | 73 of 103 | yes |

Trees: 43; equal: 43; not equal: 0.
