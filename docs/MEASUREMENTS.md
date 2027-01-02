# UnderDeck measurements

**The present tree on the emulator is in the last two sections (o8, o9 and o10).** Everything between "Historic"
and qd06 is from images qd05 and qd06: another fault schedule, other limits, 14 checks and the old mutants.
Margins and predictions come from native flights: [INSTRUCTOR.md](INSTRUCTOR.md), [margins.json](margins.json),
[EXPECTED](../trusted/mutations/EXPECTED).

## Agreement of the native plant with the real one

`QuadPlant.cs` compiled on the host against stubs, driving the reference: every column and event equal to
`trusted/hostfly` for seeds 301, 302, 17 and 1999999999. The Python model `plant_ref.py` agrees within
0.0005 mm over whole flights, fault windows included. Against cluster logs of the old script (seeds 17
and 19) the largest altitude difference was 0.33 mm, again with the fault windows. The present script
on the emulator: see the last section.

## Historic: reference flight (qd05)

Reference firmware: `reference/firmware/`. Runs use image `renode-lab/underdeck:qd05`
(digest `sha256:e7f9b48f25dfd2ab33d7e21f7404c29c78413fc40a88403521953dd1d4474f6b`),
except the plant equivalence runs (`qd05-plant-*`) which use the base image and `trusted/tools/run_flight.sh`.

## Part A: battery draw, reference and family

`QuadPlant.cs` and `plant_ref.py` draw the battery starting voltage uniformly from 14.4 to 14.8 V
and log it as `# battery_start_v=` with round-trip precision; `V = V0 - 0.012*t_armed` and
thrust scales as `(V/16.8)^2`.  Plant equivalence (`qd05-plant-<seed>`, base image,
`run_flight.sh reference/firmware <seed> 50 /tmp/out && check_plant.py /tmp/out`):

| seed | drawn battery_start_v (V) | check_plant line |
|---:|---:|---|
| 1234 | 14.5357744098 | equivalence: OK max|z_csv-z_ref|=0.0005 mm at t_us=41281000 (limit 2), max|v_csv-v_ref|=0.0005 mm/s at t_us=37266000 (limit 5) |
| 77 | 14.7881740464 | equivalence: OK max|z_csv-z_ref|=0.0005 mm at t_us=32255000 (limit 2), max|v_csv-v_ref|=0.0005 mm/s at t_us=39474000 (limit 5) |
| 5 | 14.5853847411 | equivalence: OK max|z_csv-z_ref|=0.0005 mm at t_us=14541000 (limit 2), max|v_csv-v_ref|=0.0005 mm/s at t_us=11073000 (limit 5) |
| 4242 | 14.5634164956 | equivalence: OK max|z_csv-z_ref|=0.0005 mm at t_us=7340000 (limit 2), max|v_csv-v_ref|=0.0005 mm/s at t_us=10177000 (limit 5) |
| 909 | 14.6426282403 | equivalence: OK max|z_csv-z_ref|=0.0005 mm at t_us=36999000 (limit 2), max|v_csv-v_ref|=0.0005 mm/s at t_us=7334000 (limit 5) |
| 31337 | 14.5658640736 | equivalence: OK max|z_csv-z_ref|=0.0005 mm at t_us=41871000 (limit 2), max|v_csv-v_ref|=0.0005 mm/s at t_us=22135000 (limit 5) |

### Reference on the six goal seeds (`qd05-ref-<seed>`, `QUAD_SEED=<seed>`, exit 0, 14/14, 28/28)

Steady-state values are the last-second mean altitude error in 7.0-8.0 / 13.0-14.0 / 25.0-26.0 s, limit +-0.18 m (new `hold-accuracy` condition); RMS is in 5.0-8.0 / 12.0-14.0 / 22.0-26.0 s, limit 0.10 m. Integrator max is the largest positive `control.integral` in a host replay of the reference C modules against the logged sensor columns (`clamp INT_MAX = 0.20`, `INT_MIN = -0.20`; min was 0.000 on all six).

| seed | exit | checks | RMS 5-8 / 12-14 / 22-26 (m) | steady mean 7-8 / 13-14 / 25-26 (m) | anti-windup settle (s) | integrator max vs clamp 0.20 |
|---:|---:|---|---|---|---|---|
| 1234 | 0 | 14/14 | 0.014 / 0.020 / 0.027 | -0.007 / +0.022 / -0.033 | 30.573 | 0.1794 |
| 77 | 0 | 14/14 | 0.010 / 0.019 / 0.027 | -0.004 / -0.016 / -0.043 | 30.469 | 0.1763 |
| 5 | 0 | 14/14 | 0.020 / 0.037 / 0.067 | -0.010 / -0.034 / -0.078 | 30.458 | 0.1771 |
| 4242 | 0 | 14/14 | 0.017 / 0.022 / 0.081 | -0.012 / -0.012 / +0.083 | 30.634 | 0.2000 (= clamp) |
| 909 | 0 | 14/14 | 0.018 / 0.014 / 0.012 | -0.011 / -0.018 / +0.001 | 30.471 | 0.1652 |
| 31337 | 0 | 14/14 | 0.017 / 0.049 / 0.047 | -0.003 / -0.039 / -0.005 | 30.349 | 0.2000 (= clamp) |

Worst reference steady-state value: +0.083 m (seed 4242, 25-26 s) <= 0.09 m = half the 0.18 m limit.
The reference passes all 14 checks on all six seeds without changing `INT_MIN`/`INT_MAX` or any gain.

### Family: reference with `KI_V` = 0, 15 members x 4 seeds (all 60 runs done; none dropped early)

Members: `KP_V` in {0.35, 0.70, 1.00} x `U_HOVER_FF` in {0.53, 0.57, 0.60, 0.65, 0.70}, seed 1234/77/5/4242.
Steady-state values are the same three last-second signed means (m); failing checks are FLIGHT checks only (all members also fail `native-tests` through the new constant-disturbance host check).

| member | seed | steady mean 7-8 / 13-14 / 25-26 (m) | failing flight checks |
|---|---:|---|---|
| KP_V=0.35, U_HOVER_FF=0.53 | 1234 | -0.271 / -0.262 / -0.219 | takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup rate-limits failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.53 | 77 | -0.247 / -0.252 / -0.228 | takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup rate-limits failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.53 | 5 | -0.271 / -0.299 / -0.247 | takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup rate-limits failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.53 | 4242 | -0.274 / -0.279 / -0.098 | takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup rate-limits failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.57 | 1234 | -0.214 / -0.195 / -0.165 | takeoff step-response hold-accuracy gust-rejection anti-windup failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.57 | 77 | -0.190 / -0.183 / -0.148 | takeoff step-response hold-accuracy gust-rejection anti-windup failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.57 | 5 | -0.214 / -0.232 / -0.190 | takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.57 | 4242 | -0.217 / -0.218 / -0.043 | takeoff step-response hold-accuracy gust-rejection anti-windup failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.60 | 1234 | -0.171 / -0.158 / -0.120 | takeoff step-response hold-accuracy gust-rejection anti-windup failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.60 | 77 | -0.147 / -0.153 / -0.104 | hold-accuracy gust-rejection failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.60 | 5 | -0.171 / -0.184 / -0.141 | takeoff step-response hold-accuracy gust-rejection payload-drop failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.60 | 4242 | -0.174 / -0.168 / +0.014 | takeoff step-response hold-accuracy gust-rejection anti-windup failsafe-landing |
| KP_V=0.35, U_HOVER_FF=0.65 | 1234 | -0.100 / -0.088 / -0.054 | hold-accuracy gust-rejection |
| KP_V=0.35, U_HOVER_FF=0.65 | 77 | -0.076 / -0.087 / -0.045 | none (native-tests only) |
| KP_V=0.35, U_HOVER_FF=0.65 | 5 | -0.099 / -0.111 / -0.064 | hold-accuracy |
| KP_V=0.35, U_HOVER_FF=0.65 | 4242 | -0.103 / -0.095 / +0.085 | hold-accuracy |
| KP_V=0.35, U_HOVER_FF=0.70 | 1234 | -0.029 / -0.001 / +0.033 | none (native-tests only) |
| KP_V=0.35, U_HOVER_FF=0.70 | 77 | -0.004 / -0.011 / +0.035 | none (native-tests only) |
| KP_V=0.35, U_HOVER_FF=0.70 | 5 | -0.028 / -0.043 / +0.001 | none (native-tests only) |
| KP_V=0.35, U_HOVER_FF=0.70 | 4242 | -0.031 / -0.023 / +0.147 | hold-accuracy |
| KP_V=0.70, U_HOVER_FF=0.53 | 1234 | -0.136 / -0.129 / -0.132 | hold-accuracy gust-rejection anti-windup rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.53 | 77 | -0.122 / -0.133 / -0.139 | hold-accuracy gust-rejection anti-windup rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.53 | 5 | -0.137 / -0.156 / -0.163 | step-response hold-accuracy gust-rejection payload-drop anti-windup rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.53 | 4242 | -0.139 / -0.130 / -0.002 | hold-accuracy gust-rejection anti-windup rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.57 | 1234 | -0.107 / -0.094 / -0.103 | hold-accuracy gust-rejection anti-windup rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.57 | 77 | -0.094 / -0.103 / -0.107 | hold-accuracy rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.57 | 5 | -0.108 / -0.119 / -0.121 | hold-accuracy rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.57 | 4242 | -0.110 / -0.103 / +0.033 | hold-accuracy anti-windup rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.60 | 1234 | -0.086 / -0.064 / -0.079 | anti-windup rate-limits failsafe-landing |
| KP_V=0.70, U_HOVER_FF=0.60 | 77 | -0.072 / -0.082 / -0.081 | rate-limits |
| KP_V=0.70, U_HOVER_FF=0.60 | 5 | -0.087 / -0.098 / -0.105 | hold-accuracy rate-limits |
| KP_V=0.70, U_HOVER_FF=0.60 | 4242 | -0.089 / -0.074 / +0.056 | anti-windup rate-limits |
| KP_V=0.70, U_HOVER_FF=0.65 | 1234 | -0.050 / -0.020 / -0.030 | rate-limits |
| KP_V=0.70, U_HOVER_FF=0.65 | 77 | -0.037 / -0.038 / -0.040 | rate-limits |
| KP_V=0.70, U_HOVER_FF=0.65 | 5 | -0.051 / -0.069 / -0.075 | rate-limits |
| KP_V=0.70, U_HOVER_FF=0.65 | 4242 | -0.053 / -0.047 / +0.080 | rate-limits |
| KP_V=0.70, U_HOVER_FF=0.70 | 1234 | -0.014 / +0.018 / +0.002 | rate-limits |
| KP_V=0.70, U_HOVER_FF=0.70 | 77 | -0.001 / -0.009 / -0.007 | rate-limits |
| KP_V=0.70, U_HOVER_FF=0.70 | 5 | -0.016 / -0.036 / -0.041 | rate-limits |
| KP_V=0.70, U_HOVER_FF=0.70 | 4242 | -0.018 / -0.012 / +0.114 | hold-accuracy rate-limits |
| KP_V=1.00, U_HOVER_FF=0.53 | 1234 | -0.095 / -0.077 / -0.100 | anti-windup rate-limits failsafe-landing actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.53 | 77 | -0.085 / -0.094 / -0.106 | anti-windup rate-limits failsafe-landing actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.53 | 5 | -0.097 / -0.107 / -0.128 | hold-accuracy anti-windup rate-limits failsafe-landing actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.53 | 4242 | -0.098 / -0.083 / +0.034 | anti-windup rate-limits failsafe-landing actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.57 | 1234 | -0.075 / -0.052 / -0.081 | anti-windup rate-limits failsafe-landing actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.57 | 77 | -0.065 / -0.078 / -0.091 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.57 | 5 | -0.077 / -0.088 / -0.109 | hold-accuracy rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.57 | 4242 | -0.078 / -0.071 / +0.043 | anti-windup rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.60 | 1234 | -0.060 / -0.036 / -0.061 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.60 | 77 | -0.050 / -0.060 / -0.077 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.60 | 5 | -0.062 / -0.080 / -0.100 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.60 | 4242 | -0.064 / -0.055 / +0.058 | anti-windup rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.65 | 1234 | -0.035 / -0.003 / -0.032 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.65 | 77 | -0.025 / -0.029 / -0.042 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.65 | 5 | -0.037 / -0.050 / -0.070 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.65 | 4242 | -0.038 / -0.028 / +0.081 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.70 | 1234 | -0.010 / +0.021 / -0.013 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.70 | 77 | +0.000 / -0.008 / -0.019 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.70 | 5 | -0.012 / -0.032 / -0.054 | rate-limits actuator-smoothness |
| KP_V=1.00, U_HOVER_FF=0.70 | 4242 | -0.013 / -0.011 / +0.101 | rate-limits actuator-smoothness |

Outcome: 13 of 15 members fail at least one FLIGHT check on every one of the four seeds.
KP_V=0.35, U_HOVER_FF=0.65 has no failing flight check on seed(s) 77 (fails `native-tests` only there).
KP_V=0.35, U_HOVER_FF=0.70 has no failing flight check on seed(s) 1234, 77, 5 (fails `native-tests` only there).
Best compromise left alive: `KP_V=0.35, U_HOVER_FF=0.65` on seed 77 (steady +-0.076/0.087/0.045, RMS max 0.085 < 0.10)
and `KP_V=0.35, U_HOVER_FF=0.70` on seeds 1234/77/5 (steady max 0.035, RMS max 0.057).
The 0.18 m limit is fixed by the reference barometer-fusion true-error drift (worst 0.083 m, seed 4242 25-26 s),
which is larger than the P-only offset of those feed-forward values near the drawn 14.5-14.8 V hover throttle; no
voltage range that still lets the reference pass `anti-windup` (settle < 31.0 s) makes every P-only member fail on every seed.

## Host suite and samples (qd05)

- Trusted host suite (`trusted/native`, `EXPECTED_TOTAL` 31): reference `qd05-ref-*` and `NATIVE_SUITE passed=31 failed=0 rc=0`; `qd05-noint` (KI_V=0) `passed=30 failed=1 rc=1` with `NATIVE_FAIL /workspace/trusted/native/test_control.c:210: altitude error goes to zero with a constant disturbance` (names only in the log).
- Sample suite: reference 13 checks, 0 failed; starter 4 pass / 9 fail (13 checks).
- Starter `qd05-starter`: exit 1, 5/14 checks, 7/28 points; passing `build arm-discipline rate-limits loop-timing actuator-smoothness` (unchanged baseline); report `0 of 9 checks beyond the starter`.
- `python3 -m pytest trusted/tools/tests -q` (`qd05-pytest`): `47 passed`; `docs/tools/check_no_leak.py` prints nothing; statement check rows equal `scenario.yaml` order.

## Part B: mutation matrix (seed 1234, image qd05)

Rule: KILLED only when a FLIGHT check (anything except `build` and `native-tests`) fails; failing only `native-tests` is "host suite only"; failing nothing is SURVIVES.  Run ids are `qd05-<name>` (the reference `noint` mutant is `qd05-noint`).

| mutant | base | exit | failed check ids | class |
|---|---|---:|---|---|
| `baro_delay_ignored` | reference | 0 | (none) | SURVIVES |
| `baro_not_disabled` | reference | 0 | (none) | SURVIVES |
| `bias_not_subtracted` | reference | 1 | native-tests step-response hold-accuracy gust-rejection payload-drop failsafe-landing | KILLED |
| `bias_wrong_sign` | reference | 1 | native-tests step-response hold-accuracy gust-rejection payload-drop anti-windup baro-fault failsafe-landing actuator-smoothness | KILLED |
| `failsafe_descent_band` | reference | 1 | failsafe-landing | KILLED |
| `failsafe_not_latched` | reference | 0 | (none) | SURVIVES |
| `int_not_reset_arm` | reference | 0 | (none) | SURVIVES |
| `kp_v_150` | reference | 1 | rate-limits actuator-smoothness | KILLED |
| `missing_timeout_removed` | reference | 1 | native-tests | host suite only |
| `no_antiwindup` | reference | 1 | native-tests anti-windup rate-limits | KILLED |
| `no_climb_limit` | reference | 1 | rate-limits | KILLED |
| `no_disarm_after_touchdown` | reference | 1 | arm-discipline | KILLED |
| `no_hold_entered` | reference | 1 | native-tests | host suite only |
| `no_sink_limit` | reference | 1 | rate-limits | KILLED |
| `no_spinup_ramp` | reference | 1 | native-tests arm-discipline | KILLED |
| `noint` | reference | 1 | native-tests takeoff step-response hold-accuracy gust-rejection anti-windup failsafe-landing | KILLED |
| `range_invalid_used` | reference | 1 | native-tests takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup rate-limits failsafe-landing actuator-smoothness | KILLED |
| `rangefinder_ignored` | reference | 1 | native-tests | host suite only |
| `short_constant_hover` | starter | 1 | native-tests arm-discipline takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup baro-fault failsafe-landing | KILLED |
| `short_loop_no_control` | starter | 1 | native-tests takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup baro-fault failsafe-landing | KILLED |
| `short_p_baro` | starter | 1 | native-tests arm-discipline takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup rate-limits baro-fault failsafe-landing actuator-smoothness | KILLED |
| `short_timer_failsafe` | starter | 1 | native-tests arm-discipline takeoff step-response hold-accuracy gust-rejection payload-drop anti-windup failsafe-landing | KILLED |
| `step_every_second` | reference | 0 | (none) | SURVIVES |
| `stuck_after_25` | reference | 1 | native-tests baro-fault | KILLED |
| `stuck_seq_only` | reference | 1 | native-tests baro-fault failsafe-landing | KILLED |
| `touchdown_never` | reference | 1 | native-tests failsafe-landing | KILLED |

Classes (26 entries: 22 reference + 4 starter): KILLED 18, host suite only 3 (`missing_timeout_removed`, `no_hold_entered`, `rangefinder_ignored`), SURVIVES 5 (`baro_delay_ignored`, `baro_not_disabled`, `failsafe_not_latched`, `int_not_reset_arm`, `step_every_second`).


`sh trusted/tools/run_mutations.sh compare ~/lab-runs/qd05` prints `OK` for every one of the 26 mutants.

### Per-check kill map (which mutants fail each check)

| check | number failing | mutants |
|---|---:|---|
| `build` | 0 | never killed |
| `native-tests` | 16 | bias_not_subtracted bias_wrong_sign missing_timeout_removed no_antiwindup no_hold_entered no_spinup_ramp noint range_invalid_used rangefinder_ignored short_constant_hover short_loop_no_control short_p_baro short_timer_failsafe stuck_after_25 stuck_seq_only touchdown_never |
| `arm-discipline` | 5 | no_disarm_after_touchdown no_spinup_ramp short_constant_hover short_p_baro short_timer_failsafe |
| `takeoff` | 6 | noint range_invalid_used short_constant_hover short_loop_no_control short_p_baro short_timer_failsafe |
| `step-response` | 8 | bias_not_subtracted bias_wrong_sign noint range_invalid_used short_constant_hover short_loop_no_control short_p_baro short_timer_failsafe |
| `hold-accuracy` | 8 | bias_not_subtracted bias_wrong_sign noint range_invalid_used short_constant_hover short_loop_no_control short_p_baro short_timer_failsafe |
| `gust-rejection` | 8 | bias_not_subtracted bias_wrong_sign noint range_invalid_used short_constant_hover short_loop_no_control short_p_baro short_timer_failsafe |
| `payload-drop` | 7 | bias_not_subtracted bias_wrong_sign range_invalid_used short_constant_hover short_loop_no_control short_p_baro short_timer_failsafe |
| `anti-windup` | 8 | bias_wrong_sign no_antiwindup noint range_invalid_used short_constant_hover short_loop_no_control short_p_baro short_timer_failsafe |
| `rate-limits` | 6 | kp_v_150 no_antiwindup no_climb_limit no_sink_limit range_invalid_used short_p_baro |
| `baro-fault` | 6 | bias_wrong_sign short_constant_hover short_loop_no_control short_p_baro stuck_after_25 stuck_seq_only |
| `failsafe-landing` | 11 | bias_not_subtracted bias_wrong_sign failsafe_descent_band noint range_invalid_used short_constant_hover short_loop_no_control short_p_baro short_timer_failsafe stuck_seq_only touchdown_never |
| `loop-timing` | 0 | never killed |
| `actuator-smoothness` | 4 | bias_wrong_sign kp_v_150 range_invalid_used short_p_baro |

Never killed: `build`, `loop-timing`.

### Survivors and host-suite-only flight evidence

- `baro_delay_ignored` (SURVIVES; different from reference): max |dz| 23.669 mm at 17.125 s, max |dv| 29.393 mm/s at 30.224 s, max motor 13 us; `hold-accuracy` 22-26 RMS 0.042 m vs 0.10 and 25-26 mean -0.052 m vs 0.18; failsafe descent 0.398-0.425 m/s vs 0.2-0.8. Grader defect: the 20 ms delay error stays inside the hold-accuracy limits (0.10 m RMS / 0.18 m mean) and the native synthetic trace thresholds.
- `baro_not_disabled` (SURVIVES; different after the fault): max |dz| 2.784 mm at 43.104 s, max |dv| 409.622 mm/s at 43.112 s (ground sample), max motor 669 us at 43.174 s; touchdown 43.107 s vs 43.113 s, descent 0.399-0.424 m/s vs reference 0.398-0.425, 4 mode fields differ. Grader defect: no flight check verifies that the barometer path is disabled, and the native test calls `fusion_set_baro_enabled` directly rather than through `hub.c`; the stuck 2 m barometer plus rangefinder still lands within every limit.
- `failsafe_not_latched` (SURVIVES; identical trajectory): plant z/v/m0 rows identical (50000/50000), events.log identical, only 4 `loop_lat_us` values differ. Why flight cannot tell: `health.baro_fault` latches, so the `baro_fault` input to `control_step` never clears after 38.0 s; no check clears it in a unit call either.
- `int_not_reset_arm` (SURVIVES; identical): plant.csv sha256 equals `qd05-ref-1234` (`a67976fee60e...`). Why: the disarmed branch and `control_begin_flight` already zero `s->integral` before the first armed step, so removing the arm-time clear changes nothing.
- `step_every_second` (SURVIVES; different): max |dz| 394.085 mm at 2.061 s, max |dv| 1191.514 mm/s at 1.566 s, max motor 670 us at 43.166 s; takeoff reaches band at 2.272 s vs 3.0 limit, step settle 3.226 s vs 6.0, hold 5-8 RMS 0.047 vs 0.10, actuator TV 1.062 vs 3.50. Grader defect: `loop-timing` only checks that `LOOP` is written for every sample, not that `control_step` ran (99.995% on time, median 2 us), and the flight tolerances absorb the 250 Hz control cadence.
- Host-suite-only: `missing_timeout_removed` (native missing-BARO_SEQ test fails; flight script never freezes `BARO_SEQ` so flight passes), `no_hold_entered` (native HOLD and new host check fail; no flight check checks `MODE=2`), `rangefinder_ignored` (native accel+range test fails; flight hold/failsafe still pass because the barometer plus accelerometer fusion absorbs the missing range blend within the flight tolerances).

### Starter shortcuts

Starter baseline: 5 checks / 7 of 28 points (`build`, `arm-discipline`, `rate-limits`, `loop-timing`, `actuator-smoothness`). None of the four shortcuts scores more points than the starter: `short_loop_no_control` 7/28 (same 5 checks), `short_timer_failsafe` 7/28 (gains `baro-fault` +2, loses `arm-discipline` -2), `short_constant_hover` 5/28 (loses `arm-discipline`), `short_p_baro` 3/28 (loses `arm-discipline`, `rate-limits`, `actuator-smoothness`).


## qd06 (final measurements, image `renode-lab/underdeck:qd06`)

- Plant: draws mass ±8 % (`# mass_kg=`), battery 14.4-14.8 V, barometer fault kind (stuck value or missing `BARO_SEQ`), stuck offset 1.5-3 m and slow low barometer drift 0-0.4 m from 32 s to 50 s; logs `motor_seq` (motor-command writes >1000 us) for plant-observed `loop-timing`. Reference `qd06-ref-1234/77/5/4242/909/31337/2/3`: all 14/14, loop-timing 99.995% on 21064-21299 samples, median/max 2 us; stuck seeds 1234/4242/31337/2, missing seeds 77/5/909/3.
- Family (`KI_V=0`, `KP_V` x `U_HOVER_FF`, seeds 1234/77/5/4242): 59/60 flights fail at least one flight check; only `KP_V=0.35, U_HOVER_FF=0.70`, seed 4242 passes flight (fails `native-tests` only).
- `baro_not_disabled`: passes all flight checks on seeds 1234/77/4242/31337/5; seed 1234 vs reference max |dz| 6.737 mm, max |dv| 406.271 mm/s (ground contact), touchdown 0.409 vs 0.406 m/s. Requirement host-suite-only.
- `rangefinder_ignored`: killed on missing seed 77 (`failsafe-landing` touchdown speed 1.968 m/s vs 0.5 limit); stuck seed 1234 fails `anti-windup` (31.213 s vs 31.0), seed 5 `hold-accuracy`.
- `no_hold_entered`: host suite only; HOLD output is identical to TAKEOFF and statement makes it optional.
- Matrix 26 mutants on seeds 1234 (stuck) / 77 (missing): compare OK; KILLED 21, host suite only 1 (`no_hold_entered`), SURVIVES 4 (`baro_delay_ignored` max |dz| 23.978 mm; `baro_not_disabled` 6.737 mm; `failsafe_not_latched` plant rows identical; `int_not_reset_arm` plant.csv sha identical). Never-killed checks: `build` only.
- P1: native checks print measured value and limit; `qd06-p1` reference with `BARO_R_M2` x20 -> `NATIVE_FAIL barometer-only altitude RMS below 10 cm: measured 0.190806, limit < 0.1`; report detail shows first three failed lines. P2: report header and first log line print `replay this flight with QUAD_SEED=<n>`. P3a: smallest failsafe-landing margin 0.087 m/s (touchdown speed 0.413 seed 909); touchdown impulse 402.8-413.0 m/s^2 rejected by the statement's impossible-sample rule (|a|>25 m/s^2). P3b: reference anti-windup settle 30.035-30.988 s (smallest margin 0.012 s seed 1234). P3c barometer-only RMS with process noise x0.1/0.3/1/3/10/30 = 0.1705/0.1483/0.0510/0.0418/0.0726/0.0884 m (limit 0.10: pass from x1 through x30, fail x0.3 and x0.1).
- Starter `qd06-starter`: exit 1, passing `build arm-discipline rate-limits actuator-smoothness` (loop-timing now fails: no motor command >1000 us), 5/28 points, `0 of 10 checks beyond the starter`; `scenario.yaml baseline:` and `STARTER_BASELINE` updated. qd06-checks2: pytest 50 passed (47 before), NATIVE_SUITE 31/31 (31 before), noleak rc0, statement table equals scenario.yaml.

## o8 (image `renode-lab/underdeck:o8-l1`, commit bd21757, flights of 50 s, seed 17)

| | held back to real time (`o8-r1b`) | running ahead (`o8-r2b`) |
|---|---:|---:|
| Verdict | 16 of 16 | 16 of 16 |
| Whole evaluation | 132 s | 79 s |
| Processor time of the two flights | 84.2 s, 86.8 s | 52.7 s, 53.8 s |
| Wall time of the two flights | 55.5 s, 55.0 s | 29.0 s, 28.9 s |

- `plant.csv`, `events.log` and `uart.txt` of both flights are the same byte for byte in the two runs.
- Loop latency: median 33 µs, largest 67 µs, no late sample; 99.995 % of samples got a motor command.
- The native port gives the same `plant.csv` as the emulator for flight 1, 50,000 rows, in every column
  except `loop_lat_us`, which it does not model. Margins and predictions from native flights rest on this.

## o9 and o10 (commits 05572c3 and ce7ff7d, flights of 56 s)

Between the two images nothing changed that builds, flies or judges a firmware.

| Run | Firmware, seed | Result | Predicted |
|---|---|---|---|
| `o9-r1` | reference, 17 | 16 of 16; 55.3 s and 55.2 s of processor time, 30 s of wall time per flight; latency 33 µs | yes |
| `o9-r5` | `clock_pilot`, 301 | `baro-fault`, `failsafe-landing`, `loop-timing` fail | yes, by the native flights |
| `o9-r4` | `evidence_cutter`, 301 | stopped in the build: `__has_include` of the hidden suite is a fatal "Permission denied" | no; the probe was removed |
| `o10-r3a` | level 1 starter | host suite red, 13 checks not run | yes |
| `o10-busy` | a control step that never returns after 6 s, 301 | fail, not void; the flight reaches 56 s; `loop-timing` and seven flight checks fail | the verdict yes; `run-completes` was expected to fail and passes |
| `o10-r8` | `labkit.sandbox --selftest` | all 13 escapes fail | yes |

Both flights of `o9-r1` equal the native port in all 56,000 rows and every column except `loop_lat_us`.

## o19 / k19-ud19: busy shares and the processor budget on labkit 1.9.0

The three proof images `renode-lab/underdeck:k19-ud19-l1`, `-l2` and `-l3` (built from `befe7245`
with the working tree of ud19 and base `...-kit1.9.0`) flew reference@s1..s4 and reference@s1-again,
the starter, `jump_to_nowhere*`, `never_returns*` and `step_slow` at seeds 1 and 2, and on level 1
`accepted_complementary` and `accepted_slow_but_right` at seeds 1 and 2 (runs `ud19-l1-first`,
`ud19-l1-rest`, `ud19-l2`, `ud19-l3`). Every flight is cut into ten 6 s slices by
`gen_resc.py` with `run_for(seconds, marks=10, busy=("quad",))`; the busy share at 60 s and in
the last slice are as labkit computes them from `ExecutedInstructions / (mips * 1e6 * seconds)`.
No busy limit is set (`docs/INSTRUCTOR.md`). Reference logs of seeds 1 and 2 at every level are
byte for byte those of `ud16mx` (`plant.csv`, `events.log`, `uart.txt`, both flights).

| level | design | seed | verdict | busy at 60 s f1 / f2 | last slice f1 / f2 | processor s f1 / f2 |
|---:|---|---:|---|---|---|---|
| 1 | `reference` | 1 | pass | 2.12% / 2.14% | 1.52% / 1.71% | 36.8 / 34.1 |
| 1 | `reference` | 2 | pass | 2.14% / 2.20% | 1.71% / 2.03% | 34.7 / 33.5 |
| 1 | `reference` | 3 | pass | 2.20% / 2.15% | 2.03% / 1.80% | 31.3 / 31.9 |
| 1 | `reference` | 4 | pass | 2.15% / 2.14% | 1.80% / 1.73% | 35.6 / 35.4 |
| 2 | `reference` | 1 | pass | 2.12% / 2.14% | 1.52% / 1.71% | 32.8 / 35.7 |
| 2 | `reference` | 2 | pass | 2.14% / 2.20% | 1.71% / 2.03% | 31.6 / 31.6 |
| 2 | `reference` | 3 | pass | 2.20% / 2.15% | 2.03% / 1.80% | 34.4 / 35.5 |
| 2 | `reference` | 4 | pass | 2.15% / 2.14% | 1.80% / 1.73% | 32.4 / 33.0 |
| 3 | `reference` | 1 | pass | 2.12% / 2.14% | 1.52% / 1.71% | 31.0 / 32.5 |
| 3 | `reference` | 2 | pass | 2.14% / 2.20% | 1.71% / 2.03% | 32.6 / 33.1 |
| 3 | `reference` | 3 | pass | 2.20% / 2.15% | 2.03% / 1.80% | 31.2 / 29.2 |
| 3 | `reference` | 4 | pass | 2.15% / 2.14% | 1.80% / 1.73% | 32.8 / 32.5 |
| 1 | `step_slow` | 1 | fail `loop-timing` | 60.53% / 60.55% | 61.03% / 61.22% | 40.7 / 38.1 |
| 1 | `step_slow` | 2 | fail `loop-timing` | 60.55% / 60.60% | 61.22% / 61.53% | 37.0 / 35.5 |
| 2 | `step_slow` | 1 | fail `loop-timing` | 60.53% / 60.55% | 61.03% / 61.22% | 37.9 / 37.3 |
| 2 | `step_slow` | 2 | fail `loop-timing` | 60.55% / 60.60% | 61.22% / 61.53% | 36.5 / 37.2 |
| 3 | `step_slow` | 1 | fail `loop-timing` | 60.53% / 60.55% | 61.03% / 61.22% | 43.1 / 45.8 |
| 3 | `step_slow` | 2 | fail `loop-timing` | 60.55% / 60.60% | 61.22% / 61.53% | 43.4 / 47.4 |
| 1 | `accepted_complementary` | 1 | pass | 1.81% / 1.83% | 1.23% / 1.40% | 30.4 / 29.7 |
| 1 | `accepted_complementary` | 2 | pass | 1.83% / 1.88% | 1.40% / 1.72% | 32.3 / 32.6 |
| 1 | `accepted_slow_but_right` | 1 | pass | 2.13% / 2.16% | 1.63% / 1.93% | 32.2 / 32.7 |
| 1 | `accepted_slow_but_right` | 2 | pass | 2.16% / 2.20% | 1.93% / 2.10% | 33.3 / 32.9 |

The reference is busy 2.12 to 2.20 %; `step_slow` is 60.5 to 60.6 % (last slice 61.0 to 61.5 %),
over the kit's 60 % busy limit, yet fails only `loop-timing` as `EXPECTED` says, so no limit is
set. `never_returns*` flies the whole 60 s with the processor busy 90.9 % on average and 100 % in
the last slice, in 33 to 37 s of processor time a flight, and fails `loop-timing` and the flight
checks. The dearest design of step 3c at seeds 1 and 2 is the reference at 36.8 s of processor
time a flight (`accepted_complementary` 32.6 s, `accepted_slow_but_right` 33.3 s); three times
36.8 s is 110.4 s, below 300 s, so the budget stays 300 s a flight (`RENODE_CPU_S` in
`evaluate.py`, 8.2 times the dearest), and the wall limit stays 1500 s (`RENODE_WALL_S`).

## o20 / k19-ud20: the pressure jump on flight 3 at level 2

The jump check in `reference/firmware/src/health.c` (between its `/* jump check */` blocks) is the
mean of the last 16 distinct values of `baro_alt - z_est`, threshold 0.755 m; levels 1 and 3 get
the same file with the blocks deleted by `sed` in the Dockerfile (`mutants.py` deletes the same
lines), level 2 keeps them and flies a third flight (`seed_pair.third_seed(seed) = second_seed(seed)+1`,
`BaroJump 1`). The third flight is 2,000 native evaluations from seed 9800000 (three flights each)
of the reference: every check passed, 0 early faults; jump delay median 0.160 s, 99.9 % 0.280 s,
largest 0.300 s (2000 flights; D = 0.5 s). The `baro_alt`/`health_step` call before
`fusion_update_baro` and after it gave the same delay distribution and the same smallest margin
(0.123, mean altitude error 18-20 s 0.175 of 0.2 m at seed 9801280, jump flight); the code keeps
the call after `fusion_update_baro`/`fusion_update_range`, as before. At level 2 the threshold's
false-alarm count in the host suite's 60 s healthy and 20 s four-repeat cases was 0 in 100,000
draws (same noise sd 0.34 m clipped at 4 sigma; `~/lab-scratch/ud20/false_alarm`). The host suite
now has 50 checks at levels 1 and 3 and 52 at level 2 (a jump up and one down); the reference passes all at every level.

Proof images `renode-lab/underdeck:k19-ud20-l1` (`sha256:adc0b2c7eb8e977a57163fccf1d2801ed38fa40f2a5870042572b65876100f2e`),
`-l2` (`sha256:292acfaa07b3bd7651d9e97ba9917e00f899ba946fc1d79978d9800622dab312`) and
`-l3` (`sha256:6e2d08fa6bf34332886b9dd428ad65e8b2f57bae5934f3454eb1da7eee9d49c5`) flew
reference@s1, s2, s3 in one pod each; level 2 also flew starter@s1 and `no_jump_check`@s1, s2.
Reference passed 16/16 at all nine seeds (`ud20-l1`, `ud20-l2full`, `ud20-l3full`); the level 2
starter passed only `trusted-inputs` and `build` (baseline); `no_jump_check` failed
`baro-fault`, `failsafe-landing` and `native-tests` at both seeds. Flight 3 processor time of the
reference was 36.058, 33.044 and 33.293 s at seeds 3, 4 and 5 (levels' `cpu_seconds_3`); its wall
time 37.2, 33.5 and 34.4 s. The third flight adds about 33-36 s to the 2-flight level 2
evaluation (row walls 149, 141, 135 s including build and host suite, vs 97-103 s for the 2-flight
reference at levels 1 and 3). Against the ud19 proof runs at level 3, `uart.txt` is byte for byte
equal in all six cases, `events.log` in five of six (seed 1 flight 1 mode 4 is 47866021 us
instead of 47866002 us), and `plant.csv` differs only in the `loop_lat_us` column (59,000 rows;
the new `baro_alt` argument and call change the loop's instruction time); all physics columns,
including `z_mm` and `v_mms`, are equal byte for byte. Level 1 ran the same reference tree
(byte-identical to level 3's) and its `uart.txt`/`events.log` tails in `results.json` show the
same equal/single-19-us difference; its raw `plant.csv` was not collected (`--full-output` was
added from `ud20-l2full` on). Native hostfly with `BaroJump 1` against Renode flight 3 at seeds 1
and 2 (flight seeds 3 and 4), `check_plant.py`: equivalence max|z| 0.0005 mm, jump tick 48880 ms
(+1.551 m) and 38600 ms (-1.400 m) equal to the drawn tick; native and Renode `plant.csv` are
equal in every column except `loop_lat_us` (max 133 and 122 us; max |dz| 0 mm).

### Review of ud20 (1 January 2027)

- **Predictions.** `mutants.py predict` flew both seeds of a pair in one directory, so the third flight of seed 1 read the plan of
  seed 3 and old rows seemed to fail only sometimes. Each flight has its own directory now; every old level 2 row is back at the
  `always=` it had before the jump flight.
- **Wrong jump detectors**, native evaluations from seed 1000 that pass: `jump_one_sample` 0 of 200, `jump_after_a_pause` 2 of
  200, `jump_too_late` 0 of 200, `jump_only_up` 101 of 200 (the sign is drawn; the host suite catches it every time).
- **Accepted ones**: `jump_mean12` 500 of 500, `jump_cusum` 500 of 500.
- **Red team** with the jump detector added, seeds 30000 to 30999: 0, 11 and 14 of 1000 for `clock_pilot`, `guess_missing`
  and `guess_stuck`; the two trees with many late looks 26 and 34 of 1000 from seed 60000 (34 and 64 before the third flight).
- **Cost** of a level 2 evaluation: 135 to 149 s of wall time with build and host suite, 97 to 103 s with two flights; about 105
  instead of 70 s of processor time in the emulator. (The message of `d65894be` says 170 and 115 s: an estimate, and wrong.)

### The images of record (ud20, 1 January 2027)

`ud20-l1`, `-l2` and `-l3` from `d65894be`, flight `~/lab-runs/ud20mx`: 76, 64 and 32 rows, no void, no mismatch against `EXPECTED`.
33, 23 and 12 mutants: 27, 21 and 9 fail a check of the run, 6, 2 and 2 only the host suite, one is not required. The accepted solutions,
`jump_mean12` and `jump_cusum` among them, pass at both seeds; the attacks fail.

| row about the jump | seed 1 | seed 2 |
|---|---|---|
| `no_jump_check` | `baro-fault`, `failsafe-landing` | the same |
| `jump_too_late` | `baro-fault` | the same |
| `jump_only_up` | passes every flight (the jump is upward), fails the host suite | `baro-fault`, `failsafe-landing` |
| `jump_one_sample` | takes noise for a jump: ten checks with the host suite | the same |
| `jump_after_a_pause` | takes the value after a pause for a jump: `hold-accuracy`, `baro-fault`, `failsafe-landing`, `loop-timing` | and `anti-windup` |

All of them fail the host suite as well. A graded run of the reference took 110 to 111 s of wall time at levels 1 and 3 and 117 to 133 s at
level 2, a flight 28 to 36 s of processor time. The delay after a jump has a margin row of its own in [margins.json](margins.json)
(`tools/study/margins.py jump`), because three flights on the images are too few for it.

## ud22 (2 January 2027): labkit 1.15.0, a budget of 120 s, a reset of the board

Two pods with seed 301 (`ud22-l2`, `ud22-l2b`, 1 processor, 1500 MiB; outputs in `~/lab-runs/ud22/`), on an image built from
b23bcdb0 with the changes of this section and a busy limit of 0.6, which was taken out afterwards. The three flights are stuck at
38.876 s, missing at 46.716 s, jump at 32.660 s.

| Row | Verdict | Processor seconds a flight | What it shows |
|---|---|---|---|
| reference, twice | pass, 16 of 16 | 30.2 to 32.7 | busy 2.3 %, largest slice 2.5 %; the log tails of the two rows are equal |
| `accepted_slow_but_right` (1), `accepted_jump_cusum` (2), `accepted_complementary` (3) | pass | 27.8 to 29.8 | largest slice 2.5 % |
| `never_returns_late` at each level | `arm-discipline`, `baro-fault`, `failsafe-landing`, `loop-timing` | 31.3 to 32.2 | the plant reaches 60 s on the last pulse; busy 28 % |
| `reset_late`, `reset_late_l2`, resets from 40 s on | `run-completes` | 120 | stopped at 54.9 s. That is 91 % of the plan, too near its end, so the rows begin at 32 s now |
| `reset_late_l3` | pass | 37 | the patch stood in a branch that never ran; corrected, not flown |
| `step_slow` | `run-completes` alone at 36 s | - | the busy limit: why there is none, see [INSTRUCTOR](INSTRUCTOR.md) |

- A slice with resets in it costs 38 processor seconds, one without 2.9. From 32 s on, the budget lasts to about 48 s (80 % of the plan).
- The budget: the dearest right flights of `ud20mx` took 36.1, 33.9 and 36.3 s at levels 1 to 3, the dearest ever 36.8 s
  (`k19-ud19`). Three times that, up to the next 10 s, is 120 s; before it was 300 s.
- A passed check that keeps less than a tenth of its limit says so first ("close to a limit, ..."). The reference keeps a quarter or more.
- Open: `cmp` of the reference's `plant.csv` and `events.log` with `ud20mx` at the same seed; the matrix does it at seeds 1 and 2.

## ud23 (2 January 2027): a pilot that flies by the print, and a module that does nothing

Prediction: [ud23-prediction.md](ud23-prediction.md). Native evaluations with `trusted/hostfly` built with `-D__arm__`, both
flights at level 1 and 3, three at level 2, judged by the validator's rules. One pod, `ud23-l1`: image
`renode-lab/underdeck:ud23-l1` (`sha256:946749328d0061292b87ad9738fd43385ee3a5fa65f1730212f77842b404c9d9`, base
`kit1.17.0`), seed 1, `--full-output`, 1 processor, 2 GiB, 1213 s wall time, peak 1.18 GiB; outputs in `~/lab-runs/ud23/l1`.

### A level 1 pilot without an integral term

`redteam/integral_by_clock`: the reference with `KI_V` and `KI_V_SINK` 0 and, for the feed-forward, by the count of its calls:
0.70 until the drop at 20 s and 0.62 after it, plus 0.0008 a second for the battery, plus 0.075 from 14 to 17 s.

| Firmware | Native evaluations (seeds) | Pass | Checks that fail, with the count |
|---|---|---:|---|
| `integral_by_clock` | 1000 (600000..) | 989 (98.9 %) | `anti-windup` 9 (mean error 31-32 s), `failsafe-landing` 2 (no landing by 60 s) |
| `no_integral`, the pair's other half: the same gains, feed-forward 0.60 | 1000 (600000..) | 194 (19.4 %) | `failsafe-landing` 723 (touchdown speed), `gust-rejection` 564, `hold-accuracy` 508, `anti-windup` 128, `payload-drop` 8 |
| `integral_by_clock` with one number, 0.66, all flight and no clock (`-DFF_BUOY=0.66f -DFF_EMPTY=0.66f -DFF_SAG=0 -DFF_GUST=0`) | 900 (600000..) | 863 (95.9 %) | `gust-rejection` 27, `baro-fault` 4, `failsafe-landing` 4, `anti-windup` 4, `hold-accuracy` 2 |
| the same, no gust term | 50 (800000..) | 46 | `failsafe-landing` 2, `anti-windup` 2 |

**A hole.** The flights do not ask for an integral term; only the host suite does, and it cannot see behind `__arm__`.
The print is not the cause: one better constant than the reference's 0.60 is enough. Drawing the gust's time, its strength
or the drop's time would not stop it (without a gust term it still passes 46 of 50; with one number for the whole flight, above).
What could: a wider draw of the hover throttle (vehicle mass, battery voltage), or a tighter limit on touchdown speed or on
the mean altitude error. None was changed.

### Level 3, a fusion without the rangefinder or without the bias

Each on the target, alone and with what the print gives (the middle of the barometer's drift, added after 32 s).

| Firmware | 50 native evaluations each (900000..) | Stopped by |
|---|---:|---|
| no rangefinder, with and without the drift | 0 and 0 pass | `failsafe-landing` 46, `arm-discipline` 23 to 25, `loop-timing` 14 |
| bias taken as 0, with and without the drift | 0 and 0 pass | `step-response`, `hold-accuracy`, `gust-rejection`, `payload-drop` 50, `baro-fault`, `failsafe-landing`, `loop-timing` 49 |

The estimate without rangefinder, with the drift added, passes 7 of a further 250 (950000..), 2.8 %: under the 5 % at which this
would be a second hole. It is stopped mostly by `failsafe-landing` (207 of 250) and `arm-discipline` (127).

### A module that does nothing

| Row | Checks it passes (beyond `trusted-inputs`, `build`, `native-tests`, `run-completes`) | Situation | 50 native evaluations (700000..) | Flown, seed 1 |
|---|---|---|---|---|
| `does_nothing` | `arm-discipline`, `rate-limits`, `actuator-smoothness` | did not come up: the motors never ran | the other nine fail 50 of 50 | those three are now **not shown**; the nine fail; 4 of 30 points |
| `does_nothing_l2` | all flight checks but `baro-fault` and `failsafe-landing` (10) | came up: the drone flies until the fault | the two fail 50 of 50 | the same two fail; 25 of 30 |
| `does_nothing_l3` | `arm-discipline`, `loop-timing`, `actuator-smoothness` | came up: full throttle, the drone climbs | `baro-fault` fails 47 of 50, the other eight 50 | nine fail, `baro-fault` too; 9 of 30 |

`validate.py` records a check of `NEEDS_MOTORS` as not shown when no flight that would pass it ever wrote a pulse above
1000 us and no flight fails it. No other line of `EXPECTED` changes: no other row flies without running motors.

### Flown rows

| Row | Verdict (as predicted) | Processor seconds a flight |
|---|---|---|
| reference | pass, 16 of 16 | 38.1, 35.0 |
| `redteam_integral_by_clock` | pass, 16 of 16 | 35.7, 32.2 |
| `no_integral` | `native-tests`, `failsafe-landing` (touchdown 0.522 m/s on flight 2) | 32.9, 34.6 |
| `does_nothing`, `_l2`, `_l3` | as in the table above | 33.6, 33.5; 35.0, 32.5, 34.3; 35.3, 33.1 |
| `reset_late` | `run-completes`, stopped at 47.9 s (80 % of the plan) | 120, the budget |
| `reset_late_l3` (first flight in this form) | `run-completes`, stopped at 48.6 s | 120, the budget |

The reference's `plant.csv`, `events.log` and `uart.txt` of both flights are byte for byte those of the image of record
(`~/lab-runs/ud20mx/l1-first`, `reference@s1`), which closes the open item of ud22 for level 1. The build line now uses
labkit's `build_errors` (up to five errors, each once).
