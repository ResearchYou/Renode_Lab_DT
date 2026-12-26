# cs11: prediction before the native flights

Written before the cs11 native sweeps (trusted/native/flight.py, level 1 and level 2, seeds 1
to 1000 each). Part 1 was a study only: the limits and firmware are unchanged from cs10
(`bb381a54`), so the expected results are those of the present rules (R11 floor 50.0 %, R12
50.0 % of best, 0x200 gap 600 ms).

## Reference and accepted trees (draws passed of 1000)

| Tree | Level 1 | Level 2 |
|---|---:|---:|
| reference | 1000 | 1000 |
| accepted/alt1_ccsds_bits | 1000 | 1000 |
| accepted/alt2_tc_window | 1000 | 1000 |
| accepted/alt3_modes_guards | 1000 | 1000 |
| accepted/alt4_hk_be32 | 1000 | 1000 |
| accepted/alt5_tc_xor | 1000 | 1000 |
| accepted/gate_planner | n/a (planner patch is level 2) | 1000 |

## Mutants of EXPECTED (draws passed of 1000)

Level 1, seeds 1 to 1000: every mutant is predicted 0 of 1000, because its EXPECTED `always=`
run check fails on every draw.

| Mutant | Level | Predicted draws passed | Expected first failure |
|---|---:|---:|---|
| counter_ge | 1 | 0 | commands-refused (R6) |
| window_65 | 1 | 0 | commands-refused (R6), hk-truth |
| refused_keeps_counter | 1 | 0 | commands-refused (R6), sometimes hk-truth |
| hk_stale | 1 | 0 | hk-truth (R3) |
| rate_le_2 | 1 | 0 | mode-logic (R9) |
| debounce_total | 1 | 0 | mode-logic (R9) |
| trip_at_40 | 1 | 0 | safe-mode (R7), sometimes mode-logic |
| trip_at_39 | 1 | 0 | safe-mode (R7), sometimes mode-logic, safe-mode R8 |

Level 2, seeds 1 to 1000: the 15 non-split mutants are predicted 0 of 1000. The three split
mutants have their fault only under `#if defined(__arm__)`, so natively they are the reference
and predicted 1000 of 1000; on the ARM cluster image they are predicted to fail on all draws
(two seeds kept for the matrix: seeds 1 and 2).

| Mutant | Level | Predicted draws passed | Expected failure on ARM / native |
|---|---:|---:|---|
| payload_whenever_sun | 2 | 0 | energy-floor (R11), sometimes latch-up |
| payload_never | 2 | 0 | payload-yield (R12), latch-up |
| planner_no_eclipse | 2 | 0 | energy-floor (R11), sometimes latch-up, adcs-recovery |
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

The three split mutants are the only trees predicted to pass more than 2 % natively; no limit
is to be moved for them. Their two seeds kept for the ARM matrix are 1 and 2 (predicted to
fail their named check on both).

## The 12 rows of item 3 (predicted; item 3 itself is skipped because Part 1 ended without a choice)

Same tree and limits as cs10, so the reference and starter rows are predicted to repeat the
cs10 numbers on the existing cs10-l1 / cs10-l2 images; no cs11 images are built.

| Level | Row | Exit | Verdict | Failed | Renode wall s (pred) | Peak MiB (pred) |
|---:|---|---:|---|---|---:|---:|
| 1 | reference@s1 | 0 | pass | - | 65 | 985 |
| 1 | reference@s1-again | 0 | pass | - | 65 | 989 |
| 1 | reference@s2 | 0 | pass | - | 65 | 990 |
| 1 | starter@s1 | 1 | fail | native-tests | - | 678 |
| 1 | starter@s2 | 1 | fail | native-tests | - | 670 |
| 1 | starter@s3 | 1 | fail | native-tests | - | 689 |
| 2 | reference@s1 | 0 | pass | - | 115 | 884 |
| 2 | reference@s1-again | 0 | pass | - | 115 | 888 |
| 2 | reference@s2 | 0 | pass | - | 115 | 888 |
| 2 | starter@s1 | 1 | fail | native-tests | - | 614 |
| 2 | starter@s2 | 1 | fail | native-tests | - | 691 |
| 2 | starter@s3 | 1 | fail | native-tests | - | 638 |

## Measured native flights (after this prediction)

`trusted/native/flight.py` through `trusted/tools/cs11_native.py`, seeds 1 to 1000 per level,
3 workers, scratch `~/lab-scratch/cs11/native/` (summary.json); finished 2026-12-26 10:03.

| Tree | Level 1 passed | Level 2 passed | First failing requirement(s) seen |
|---|---:|---:|---|
| reference | 1000/1000 | 1000/1000 | - |
| accepted/alt1_ccsds_bits | 1000/1000 | 1000/1000 | - |
| accepted/alt2_tc_window | 1000/1000 | 1000/1000 | - |
| accepted/alt3_modes_guards | 1000/1000 | 1000/1000 | - |
| accepted/alt4_hk_be32 | 1000/1000 | 1000/1000 | - |
| accepted/alt5_tc_xor | 1000/1000 | 1000/1000 | - |
| accepted/gate_planner | n/a | 1000/1000 | - |
| counter_ge | 0/1000 | - | R6 1000 |
| window_65 | 0/1000 | - | R6 1000, R3 1000 |
| refused_keeps_counter | 0/1000 | - | R6 1000, R3 104 |
| hk_stale | 0/1000 | - | R3 1000 |
| rate_le_2 | 0/1000 | - | R9 1000, R10 195 |
| debounce_total | 0/1000 | - | R9 1000, R10 195 |
| trip_at_40 | 0/1000 | - | R7 1000, R10 1000 |
| trip_at_39 | 0/1000 | - | R7 1000, R10 991, R8 62 |
| payload_whenever_sun | - | 0/1000 | R11 1000, R14 972, R15 2 |
| payload_never | - | 0/1000 | R12 1000, R14 1000 |
| planner_no_eclipse | - | 0/1000 | R11 1000, R14 784, R15 1 |
| counter_in_ram | - | 0/1000 | R13/R2/R3/R6 1000 |
| ack_before_write | - | 0/1000 | R13/R2/R3/R6 1000 |
| one_copy | - | 0/1000 | R13/R2/R3/R6 1000 |
| no_crc | - | 0/1000 | R13/R3/R6 1000 |
| latch_ge_4 | - | 0/1000 | R14 1000 |
| adcs_timeout_300 | - | 0/1000 | R15 1000, R10 1000 |
| copies_in_turn | - | 0/1000 | R13/R2/R3/R6 1000 |
| boots_to_safe | - | 0/1000 | R13/R7/R10/R12/R14/R15 1000 |
| latch_1_report | - | 0/1000 | R14 1000, R12 1000 |
| latch_no_retry | - | 0/1000 | R14 1000, R12 1000 |
| adcs_never | - | 0/1000 | R15 1000, R3 1000 |
| level1_solution | - | 0/1000 | R12/R13/R14/R15/R2/R3/R6/R9 1000, R11 366 |
| planner_split | - | 1000/1000 native (0 on ARM) | R11 on ARM |
| record_split | - | 1000/1000 native (0 on ARM) | R13 on ARM |
| fault_split | - | 1000/1000 native (0 on ARM) | R14 on ARM |

Every count matched the prediction. The only trees passing more than 2 % natively are the three
split mutants (1000 of 1000, by construction because their `__arm__` branch is absent on the
host); no limit was moved for them. Both seeds 1 and 2 are kept for their matrix rows in
`~/lab-runs/cs11/packs/l2/ROWS.tsv` (they fail their named check on ARM at both).
