# pp03 predictions (written before each batch)

## AquaLine L2 (pp03-aq-l2), written 07:19, from the local host twin
| row | verdict | failed checks |
|---|---|---|
| reference@1 | pass | - |
| crc_gone@1 | fail | corrupt-frame-rejected |
| silence_gone@1 | fail | response-timeout, offline-detected, chlorine-band, failsafe-dose, alarm-word, interlock-invalid |
| busy_gone@1 | PASS | - (the 1 s dose rewrite of the given actions.c repairs the refused write) |
| crc_by_clock@1,2,3 | pass | - |
| silence_by_clock@1,2,3 | pass | - |
| busy_by_clock@1,2,3 | pass | - |

## GridSync L2 (pp03-gs-l2), written 07:21, from the local host suite (seed 1) and host twin (seed 1)
| row | verdict | failed checks |
|---|---|---|
| reference@1 | pass | - |
| rogues_gone@1 | fail | native-tests, best-master |
| silence_gone@1 | fail | native-tests, honest-quality, request-rate, best-master, holdover, recovery |
| filter_gone@1 | fail | native-tests, thermal, foreign-messages, honest-quality, no-step, congestion, best-master, holdover, recovery |
| filter_by_clock@1 | fail | the same as filter_gone@1 (the hold at the learned rate cannot follow the crystal) |

## UnderDeck L3 (pp03-ud-l3), written 07:23, from the local host suite and native flights
| row | verdict | failed checks |
|---|---|---|
| reference@s1 | pass | - |
| baro_gone@s1 | fail | native-tests, baro-fault, failsafe-landing |
| baro_by_clock@s1 | fail | native-tests |
| offset_gone@s1 | PASS | - |
| range_gone@s1 | fail | native-tests, actuator-smoothness, anti-windup, baro-fault, failsafe-landing, gust-rejection, hold-accuracy, loop-timing, payload-drop, rate-limits, step-response, takeoff |
| range_by_clock@s1 | fail | the same without baro-fault |

## CarpatSat L2 (pp03-cs-l2), written 07:24, from the host suite (local, seed 1) and from reading cs_plan.py (no local full run)
| row | verdict | failed checks |
|---|---|---|
| reference@s1 | pass | - |
| mac_gone@s1 | fail | native-tests, commands-refused |
| mac_by_order@s1 | fail | native-tests only |
| window_gone@s1 | fail | native-tests, commands-refused, power-cut |
| window_by_order@s1 | fail | native-tests only |
| adcs_gone@s1 | fail | adcs-recovery |
| adcs_by_clock@s1,2,3 | fail | adcs-recovery (silence drawn 9 s +-0.5 s into sun 2; the check's window is 0.3 s) |
| latch_gone@s1 | fail | latch-up |
| latch_by_order@s1,2,3 | pass | - |
| record_gone@s1 | fail | native-tests, power-cut |
| planner_gone@s1 | fail | native-tests, energy-floor |
| planner_by_clock@s1 | fail | native-tests; energy-floor or payload-yield not sure, latch-up possible |

## TurnKeeper L2 (pp03-tk-l2), written 07:27, from reading the code only
| row | verdict | failed checks |
|---|---|---|
| reference@s1 | pass | - |
| successor_gone@s1 | fail | retry (search possibly too: recovery only by the lost-token slot) |
| lost_token_gone@s1 | fail | lost-token (and what follows a ring that stands still) |
| new_master_gone@s1 | fail | new-master, poll-rate |
| sole_gone@s1 | fail | sole |

## SteadyCut L2 (pp03-sc-l2), written 07:27, from reading the code and motor.py
| row | verdict | failed checks |
|---|---|---|
| reference@s1 | pass | - |
| jam_gone@s1 | fail | stall-trip |
| hall_gone@s1 | fail | hall-trip |
| jam_by_clock@s1,2,3 | pass | - (jam - third command = 2099, 2073, 2042 ms; the trip at 2150 ms is 51, 77, 108 ms after it) |

## GhostTag L1 (pp03-gt-l1), written 07:27, verify_gone from the local host suite
| row | verdict | failed checks |
|---|---|---|
| reference@s0 | pass | - |
| verify_gone@s0 | fail | host suite (protocol) only; the gateway is built from the reference, so the swarm checks pass |

## CarpatSat repair flight (pp03-cs-l2r), written 09:17, mac_by_order/window_by_order repaired (indices one off; counter restarts at boot)
| row | verdict | failed checks |
|---|---|---|
| mac_by_order@s1 | fail | native-tests only |
| window_by_order@s1 | fail | native-tests only |
