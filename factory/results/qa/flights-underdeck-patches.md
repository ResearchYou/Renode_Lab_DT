# Hand-written UnderDeck mutants, offline

Reference `7c11d1d`, offline flights at seeds 301, 302: 20 mutants, 4 survived, 16 killed.

| Mutant | Outcome | Checks that fail in the first failed flight (seed) |
|---|---|---|
| baro_delay_ignored | survived | none |
| failsafe_not_latched | survived | none |
| int_not_reset_arm | survived | none |
| no_hold_entered | survived | none |
| bias_not_subtracted | killed | actuator-smoothness (301), failsafe-landing (301), gust-rejection (301), hold-accuracy (301), payload-drop (301), step-response (301) |
| bias_wrong_sign | killed | actuator-smoothness (301), failsafe-landing (301), gust-rejection (301), hold-accuracy (301), payload-drop (301), rate-limits (301), step-response (301), takeoff (301) |
| failsafe_descent_band | killed | failsafe-landing (301) |
| kp_v_150 | killed | actuator-smoothness (301) |
| missing_timeout_removed | killed | baro-fault (302), failsafe-landing (302) |
| no_antiwindup | killed | baro-fault (301), failsafe-landing (301), rate-limits (301) |
| no_climb_limit | killed | rate-limits (301) |
| no_disarm_after_touchdown | killed | arm-discipline (301) |
| no_sink_limit | killed | rate-limits (302) |
| no_spinup_ramp | killed | arm-discipline (301) |
| noint | killed | failsafe-landing (301), gust-rejection (301) |
| range_invalid_used | killed | actuator-smoothness (301), failsafe-landing (301), gust-rejection (301), hold-accuracy (301), payload-drop (301), rate-limits (301), step-response (301), takeoff (301) |
| rangefinder_ignored | killed | failsafe-landing (301) |
| stuck_after_25 | killed | baro-fault (301) |
| stuck_seq_only | killed | baro-fault (301), failsafe-landing (301), rate-limits (301) |
| touchdown_never | killed | failsafe-landing (301) |
