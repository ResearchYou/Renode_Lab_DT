# cs12: prediction before the native flights

Written before the cs12 native sweeps (`tests/cs12_native.py`, seeds 1 to 1000 per level) and
before the cs12 images are built (tree at commit 16c43582; the plant of `docs/cs12-plant.md`:
array 4.2 to 4.8 W, battery 7.6 to 8.4 Wh, orbit 4050/1650 s, payload 4.00 W, heater 0.70 W;
statement floor 46 %, check floor F 44 %, share S 30 %, reference reserve 20, gate(10); 0x200
keepalive 700 ms). The predictions come from the parameterised budget model
(`~/lab-scratch/cs12/study_chosen_p40_r20.json`) and the same check tables as cs11.

## Reference and accepted trees (draws passed of 1000)

| Tree | Level 1 | Level 2 |
|---|---:|---:|
| reference | 1000 | 1000 |
| accepted/alt1_ccsds_bits | 1000 | 1000 |
| accepted/alt2_tc_window | 1000 | 1000 |
| accepted/alt3_modes_guards | 1000 | 1000 |
| accepted/alt4_hk_be32 | 1000 | 1000 |
| accepted/alt5_tc_xor | 1000 | 1000 |
| accepted/alt6_keepalive_late | 1000 | 1000 |
| accepted/gate_planner | n/a (planner is level 2) | 1000 |

## Mutants of EXPECTED and the three lazy trees (draws passed of 1000)

Level 1, seeds 1 to 1000: every mutant is predicted 0 of 1000, because its `always=` run check
fails on every draw.

| Mutant | Level | Predicted draws passed | Expected first failure |
|---|---:|---:|---|
| counter_ge | 1 | 0 | commands-refused (R6) |
| window_65 | 1 | 0 | commands-refused (R6), hk-truth |
| refused_keeps_counter | 1 | 0 | commands-refused (R6), sometimes hk-truth |
| hk_stale | 1 | 0 | hk-truth (R3) |
| rate_le_2 | 1 | 0 | mode-logic (R9) |
| debounce_total | 1 | 0 | mode-logic (R9) |
| trip_at_40 | 1 | 0 | safe-mode (R7), sometimes mode-logic |
| trip_at_39 | 1 | 0 | safe-mode (R7), sometimes mode-logic |

Level 2, seeds 1 to 1000: the 15 non-split mutants are predicted 0 of 1000 except
`planner_no_eclipse`: the 55 % planner passes energy-floor on 4 of 1000 draws (seeds 2, 277,
478 and 647, where its bottom stays above 44 %); it is predicted to fail another check (R14)
on those draws (at most 4 passed, predicted 0 of 1000 full runs). The three split mutants have
their fault only under `#if defined(__arm__)`, so natively they are the reference and predicted
1000 of 1000; on the ARM cluster image they are predicted to fail on all draws, with matrix
seeds 1 and 3 kept for `planner_split` and seeds 1 and 2 for the other two (planner 55 % passes
seed 2).

| Mutant | Level | Predicted draws passed | Expected failure on ARM / native |
|---|---:|---:|---|
| payload_whenever_sun | 2 | 0 | energy-floor (R11), sometimes latch-up |
| payload_never | 2 | 0 | payload-yield (R12), latch-up |
| planner_no_eclipse | 2 | 0 (at most 4) | energy-floor (R11) on 996 of 1000, sometimes latch-up, adcs-recovery |
| counter_in_ram | 2 | 0 | power-cut (R13), hk-packets, hk-truth, commands-refused |
| ack_before_write | 2 | 0 | power-cut (R13), hk-packets, hk-truth, commands-refused |
| one_copy | 2 | 0 | power-cut (R13), hk-packets, hk-truth, commands-refused |
| no_crc | 2 | 0 | power-cut (R13), hk-truth, commands-refused |
| latch_ge_4 | 2 | 0 | latch-up (R14) |
| adcs_timeout_300 | 2 | 0 | adcs-recovery (R15), mode-logic |
| copies_in_turn | 2 | 0 | power-cut (R13), hk-packets, hk-truth, commands-refused |
| boots_to_safe | 2 | 0 | power-cut (R13), safe-mode, mode-logic, payload-yield, latch-up, adcs-recovery |
| latch_1_report | 2 | 0 | latch-up (R14), payload-yield |
| latch_no_retry | 2 | 0 | latch-up (R14), payload-yield |
| adcs_never | 2 | 0 | adcs-recovery (R15), hk-truth |
| level1_solution | 2 | 0 | power-cut (R13), latch-up, adcs-recovery, hk-packets, hk-truth, commands-refused, mode-logic, payload-yield; sometimes energy-floor |
| planner_split | 2 | 1000 native (0 on ARM) | energy-floor (R11) on ARM |
| record_split | 2 | 1000 native (0 on ARM) | power-cut (R13) on ARM |
| fault_split | 2 | 1000 native (0 on ARM) | latch-up (R14) on ARM |

Lazy trees of `tests/half_solutions/` (level 2, seeds 1 to 1000), pass means both energy-floor
and payload-yield:

| Tree | Predicted draws passed | Why |
|---|---:|---|
| never_on | 0 | payload share 0 % < 30 % |
| always_nominal | 0 | energy-floor: payload on whenever sun, bottom below 44 % |
| fixed_timer | 0 | payload-yield: first 5 s of each sun gives less than 30 % of best |

The three split mutants are the only trees predicted to pass more than 2 % natively; no limit
is to be moved for them.

## The 12 rows of item 3 (predicted before the images)

New images `cs12-l1`, `cs12-l2` from one clean commit; the reference rows keep the cs10 shape
(seed 1, seed 1 again, seed 2) and the starter seeds 1 to 3. Predicted wall times scale with the
longer runs (level 1 54 to 56 s against 50 to 52 s, level 2 108.8 s against 104.5 s); the starter
stops after the red host suite before Renode.

| Level | Row | Exit | Verdict | Failed | Renode wall s (pred) | Peak MiB (pred) |
|---:|---|---:|---|---|---:|---:|
| 1 | reference@s1 | 0 | pass | - | 70 | 990 |
| 1 | reference@s1-again | 0 | pass | - | 70 | 990 |
| 1 | reference@s2 | 0 | pass | - | 70 | 990 |
| 1 | starter@s1 | 1 | fail | native-tests | - | 690 |
| 1 | starter@s2 | 1 | fail | native-tests | - | 690 |
| 1 | starter@s3 | 1 | fail | native-tests | - | 690 |
| 2 | reference@s1 | 0 | pass | - | 120 | 900 |
| 2 | reference@s1-again | 0 | pass | - | 120 | 900 |
| 2 | reference@s2 | 0 | pass | - | 120 | 900 |
| 2 | starter@s1 | 1 | fail | native-tests | - | 650 |
| 2 | starter@s2 | 1 | fail | native-tests | - | 650 |
| 2 | starter@s3 | 1 | fail | native-tests | - | 650 |