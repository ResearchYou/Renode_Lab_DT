# Generated mutants: underdeck

Reference `7c11d1d`, trusted host suite. 583 mutants: 0 do not compile, 28 have the object code of the reference or of another mutant, 555 judged: 209 killed, 346 survived (score 38 %). Of the survivors 172 change the logic and the rest a constant.

| Function | Judged | Survived | On lines the suite never runs | Hand-written mutants touch it |
|---|---|---|---|---|
| `control.c` control_step | 142 | 97 | 40 | yes |
| `fusion.c` fusion_update_baro | 70 | 43 | 7 | yes |
| `fusion.c` fusion_finish_calibration | 50 | 34 | 5 | no |
| `fusion.c` fusion_predict | 57 | 26 | 2 | no |
| `control.c` (file scope) | 32 | 26 | 0 | yes |
| `fusion.c` fusion_update_position | 37 | 22 | 6 | no |
| `health.c` health_step | 56 | 21 | 0 | yes |
| `fusion.c` (file scope) | 18 | 14 | 0 | yes |
| `health.c` health_begin_flight | 14 | 12 | 0 | no |
| `fusion.c` fusion_update_range | 17 | 10 | 0 | no |
| `control.c` control_begin_flight | 10 | 10 | 10 | no |
| `fusion.c` fusion_calibrate_baro | 13 | 7 | 0 | no |
| `control.c` control_init | 7 | 7 | 0 | no |
| `fusion.c` fusion_init | 8 | 5 | 0 | yes |
| `fusion.c` fusion_set_baro_enabled | 4 | 4 | 0 | no |
| `fusion.c` fusion_calibrate_acc | 7 | 2 | 0 | no |
| `control.c` clampf | 4 | 2 | 0 | no |
| `health.c` (file scope) | 2 | 2 | 0 | no |
| `health.c` health_init | 2 | 2 | 0 | no |
| `fusion.c` fusion_push_history | 5 | 0 | 0 | yes |

## Survivors

| Mutant | Function | Change | Line after the change |
|---|---|---|---|
| fusion_35_1_sdl | fusion_init | `baro_offset_sum = 0.0;` to `;` | `;` |
| fusion_36_1_sdl | fusion_init | `baro_offset_n = 0u;` to `;` | `;` |
| fusion_42_20_ror | fusion_calibrate_acc | `<` to `<=` | `if (s->acc_calib_n <= 100000u) {` |
| fusion_51_39_ror | fusion_calibrate_baro | `<` to `<=` | `if (baro_raw != 0u && s->baro_calib_n <= 100000u) {` |
| fusion_51_14_ror | fusion_calibrate_baro | `!=` to `==` | `if (baro_raw == 0u && s->baro_calib_n < 100000u) {` |
| fusion_51_20_lcr | fusion_calibrate_baro | `&&` to `\|\|` | `if (baro_raw != 0u \|\| s->baro_calib_n < 100000u) {` |
| fusion_51_1_neg | fusion_calibrate_baro | `if (` to `if (!(` | `if (!(baro_raw != 0u && s->baro_calib_n < 100000u)) {` |
| fusion_53_2_sdl | fusion_calibrate_baro | `s->baro_calib_n++;` to `;` | `;` |
| fusion_59_20_ror | fusion_finish_calibration | `>` to `>=` | `if (s->acc_calib_n >= 0u) {` |
| fusion_64_2_sdl (never run) | fusion_finish_calibration | `s->bias_ms2 = 0.0f;` to `;` | `;` |
| fusion_66_21_ror | fusion_finish_calibration | `>` to `>=` | `if (s->baro_calib_n >= 0u) {` |
| fusion_66_1_neg | fusion_finish_calibration | `if (` to `if (!(` | `if (!(s->baro_calib_n > 0u)) {` |
| fusion_69_2_sdl (never run) | fusion_finish_calibration | `s->p0_pa = 101325.0f;` to `;` | `;` |
| fusion_72_1_sdl | fusion_finish_calibration | `s->z = 0.0f;` to `;` | `;` |
| fusion_73_1_sdl | fusion_finish_calibration | `s->vz = 0.0f;` to `;` | `;` |
| fusion_74_1_sdl | fusion_finish_calibration | `s->baro_offset = 0.0f;` to `;` | `;` |
| fusion_75_1_sdl | fusion_finish_calibration | `s->p00 = INIT_Z_VAR;` to `;` | `;` |
| fusion_76_1_sdl | fusion_finish_calibration | `s->p01 = 0.0f;` to `;` | `;` |
| fusion_77_1_sdl | fusion_finish_calibration | `s->p11 = INIT_VZ_VAR;` to `;` | `;` |
| fusion_78_19_ror | fusion_finish_calibration | `<` to `<=` | `for (int i = 0; i <= FUSION_HIST_LEN; i++) {` |
| fusion_79_2_sdl | fusion_finish_calibration | `s->z_hist[i] = 0.0f;` to `;` | `;` |
| fusion_81_1_sdl | fusion_finish_calibration | `s->hist_idx = 0;` to `;` | `;` |
| fusion_82_1_sdl | fusion_finish_calibration | `s->range_recent_s = 1.0f;` to `;` | `;` |
| fusion_83_1_sdl | fusion_finish_calibration | `s->baro_updates = 0u;` to `;` | `;` |
| fusion_84_1_sdl | fusion_finish_calibration | `s->range_updates = 0u;` to `;` | `;` |
| fusion_85_1_sdl | fusion_finish_calibration | `baro_offset_sum = 0.0;` to `;` | `;` |
| fusion_86_1_sdl | fusion_finish_calibration | `baro_offset_n = 0u;` to `;` | `;` |
| fusion_92_1_sdl | fusion_set_baro_enabled | `s->baro_enabled = enabled ? 1 : 0;` to `;` | `;` |
| fusion_110_20_ror | fusion_predict | `<` to `<=` | `if (a > 25.0f \|\| a <= -25.0f) {` |
| fusion_110_7_ror | fusion_predict | `>` to `>=` | `if (a >= 25.0f \|\| a < -25.0f) {` |
| fusion_111_2_sdl (never run) | fusion_predict | `a = 0.0f;` to `;` | `;` |
| fusion_114_20_aor | fusion_predict | `+` to `-` | `s->z += s->vz * dt - 0.5f * a * dt2;` |
| fusion_117_31_aor | fusion_predict | `*` to `/` | `const float q = ACC_SIGMA_MS2 / ACC_SIGMA_MS2;` |
| fusion_118_21_aor | fusion_predict | `*` to `/` | `const float qzz = q / 0.25f * dt2 * dt2;` |
| fusion_119_21_aor | fusion_predict | `*` to `/` | `const float qzv = q / 0.5f * dt * dt2;` |
| fusion_119_28_aor | fusion_predict | `*` to `/` | `const float qzv = q * 0.5f / dt * dt2;` |
| fusion_121_47_aor | fusion_predict | `+` to `-` | `const float p00 = s->p00 + 2.0f * dt * s->p01 - dt2 * s->p11 + qzz;` |
| fusion_121_62_aor | fusion_predict | `+` to `-` | `const float p00 = s->p00 + 2.0f * dt * s->p01 + dt2 * s->p11 - qzz;` |
| fusion_122_40_aor | fusion_predict | `+` to `-` | `const float p01 = s->p01 + dt * s->p11 - qzv;` |
| fusion_128_19_aor | fusion_predict | `+=` to `-=` | `s->range_recent_s -= dt;` |
| fusion_128_1_sdl | fusion_predict | `s->range_recent_s += dt;` to `;` | `;` |
| fusion_138_12_ror | fusion_update_position | `<=` to `<` | `if (s_term < 1.0e-12f) {` |
| fusion_143_22_aor | fusion_update_position | `/` to `*` | `const float k1 = ph1 * s_term;` |
| fusion_146_1_sdl | fusion_update_position | `s->vz += k1 * innov;` to `;` | `;` |
| fusion_147_1_sdl | fusion_update_position | `s->p00 -= k0 * ph0;` to `;` | `;` |
| fusion_148_1_sdl | fusion_update_position | `s->p01 -= k0 * ph1;` to `;` | `;` |
| fusion_149_14_aor | fusion_update_position | `*` to `/` | `s->p11 -= k1 / ph1;` |
| fusion_149_1_sdl | fusion_update_position | `s->p11 -= k1 * ph1;` to `;` | `;` |
| fusion_150_12_ror | fusion_update_position | `<` to `<=` | `if (s->p00 <= 1.0e-9f) {` |
| fusion_151_2_sdl (never run) | fusion_update_position | `s->p00 = 1.0e-9f;` to `;` | `;` |
| fusion_153_12_ror | fusion_update_position | `<` to `<=` | `if (s->p11 <= 1.0e-9f) {` |
| fusion_153_1_neg | fusion_update_position | `if (` to `if (!(` | `if (!(s->p11 < 1.0e-9f)) {` |
| fusion_154_2_sdl (never run) | fusion_update_position | `s->p11 = 1.0e-9f;` to `;` | `;` |
| fusion_160_20_lcr | fusion_update_baro | `\|\|` to `&&` | `if (!s->calibrated && !s->baro_enabled) {` |
| fusion_166_15_aor | fusion_update_baro | `-` to `+` | `(s->hist_idx + 1 - FUSION_BARO_DELAY_STEPS + 2 * FUSION_HIST_LEN) % FUSION_HIST_LEN;` |
| fusion_166_19_aor | fusion_update_baro | `-` to `+` | `(s->hist_idx - 1 + FUSION_BARO_DELAY_STEPS + 2 * FUSION_HIST_LEN) % FUSION_HIST_LEN;` |
| fusion_169_23_ror | fusion_update_baro | `<=` to `<` | `if (s->range_recent_s < RANGE_RECENT_WINDOW_S) {` |
| fusion_172_18_aor | fusion_update_baro | `+=` to `-=` | `baro_offset_sum -= (double)baro_alt - (double)delayed_z;` |
| fusion_172_2_sdl | fusion_update_baro | `baro_offset_sum += (double)baro_alt - (d` to `;` | `;` |
| fusion_173_15_aor | fusion_update_baro | `++` to `--` | `baro_offset_n--;` |
| fusion_174_20_ror | fusion_update_baro | `>` to `>=` | `if (baro_offset_n >= BARO_OFFSET_WINDOW_SAMPLES) {` |
| fusion_174_2_neg | fusion_update_baro | `if (` to `if (!(` | `if (!(baro_offset_n > BARO_OFFSET_WINDOW_SAMPLES)) {` |
| fusion_176_44_aor | fusion_update_baro | `+` to `-` | `((double)BARO_OFFSET_WINDOW_SAMPLES - 1.0);` |
| fusion_177_3_sdl (never run) | fusion_update_baro | `baro_offset_n = BARO_OFFSET_WINDOW_SAMPL` to `;` | `;` |
| fusion_179_2_sdl | fusion_update_baro | `s->baro_offset = (float)(baro_offset_sum` to `;` | `;` |
| fusion_183_34_aor | fusion_update_baro | `-` to `+` | `const float corrected = baro_alt + s->baro_offset;` |
| fusion_189_12_ror | fusion_update_baro | `>` to `>=` | `if (s_term >= 1.0e-12f) {` |
| fusion_191_23_aor | fusion_update_baro | `/` to `*` | `const float k1 = ph1 * s_term;` |
| fusion_194_2_sdl | fusion_update_baro | `s->vz += k1 * offset_innov;` to `;` | `;` |
| fusion_195_2_sdl | fusion_update_baro | `s->p00 -= k0 * ph0;` to `;` | `;` |
| fusion_196_9_aor | fusion_update_baro | `-=` to `+=` | `s->p01 += k0 * ph1;` |
| fusion_196_2_sdl | fusion_update_baro | `s->p01 -= k0 * ph1;` to `;` | `;` |
| fusion_197_9_aor | fusion_update_baro | `-=` to `+=` | `s->p11 += k1 * ph1;` |
| fusion_197_2_sdl | fusion_update_baro | `s->p11 -= k1 * ph1;` to `;` | `;` |
| fusion_198_13_ror | fusion_update_baro | `<` to `<=` | `if (s->p00 <= 1.0e-9f) {` |
| fusion_199_3_sdl (never run) | fusion_update_baro | `s->p00 = 1.0e-9f;` to `;` | `;` |
| fusion_201_13_ror | fusion_update_baro | `<` to `<=` | `if (s->p11 <= 1.0e-9f) {` |
| fusion_202_3_sdl (never run) | fusion_update_baro | `s->p11 = 1.0e-9f;` to `;` | `;` |
| fusion_205_16_aor | fusion_update_baro | `++` to `--` | `s->baro_updates--;` |
| fusion_205_1_sdl | fusion_update_baro | `s->baro_updates++;` to `;` | `;` |
| fusion_213_41_ror | fusion_update_range | `<` to `<=` | `if (range_mm == 0xFFFFFFFFu \|\| range_mm <= 50u \|\| range_mm > 4000u) {` |
| fusion_213_59_ror | fusion_update_range | `>` to `>=` | `if (range_mm == 0xFFFFFFFFu \|\| range_mm < 50u \|\| range_mm >= 4000u) {` |
| fusion_213_29_lcr | fusion_update_range | `\|\|` to `&&` | `if (range_mm == 0xFFFFFFFFu && range_mm < 50u \|\| range_mm > 4000u) {` |
| fusion_213_47_lcr | fusion_update_range | `\|\|` to `&&` | `if (range_mm == 0xFFFFFFFFu \|\| range_mm < 50u && range_mm > 4000u) {` |
| fusion_219_1_sdl | fusion_update_range | `s->range_recent_s = 0.0f;` to `;` | `;` |
| fusion_220_17_aor | fusion_update_range | `++` to `--` | `s->range_updates--;` |
| fusion_220_1_sdl | fusion_update_range | `s->range_updates++;` to `;` | `;` |
| control_48_7_ror | clampf | `<` to `<=` | `if (v <= lo) {` |
| control_51_7_ror | clampf | `>` to `>=` | `if (v >= hi) {` |
| control_59_1_sdl | control_init | `memset(s, 0, sizeof(*s));` to `;` | `;` |
| control_61_1_sdl | control_init | `s->pulse_us = 1000u;` to `;` | `;` |
| control_67_1_sdl (never run) | control_begin_flight | `s->mode = MODE_DISARMED;` to `;` | `;` |
| control_68_1_sdl (never run) | control_begin_flight | `s->landed = 0;` to `;` | `;` |
| control_69_1_sdl (never run) | control_begin_flight | `s->integral = 0.0f;` to `;` | `;` |
| control_70_1_sdl (never run) | control_begin_flight | `s->throttle = 0.0f;` to `;` | `;` |
| control_71_1_sdl (never run) | control_begin_flight | `s->pulse_us = 1000u;` to `;` | `;` |
| control_80_1_sdl | control_step | `memset(out, 0, sizeof(*out));` to `;` | `;` |
| control_83_2_sdl | control_step | `s->mode = MODE_DISARMED;` to `;` | `;` |
| control_84_2_sdl | control_step | `s->landed = 0;` to `;` | `;` |
| control_85_2_sdl | control_step | `s->integral = 0.0f;` to `;` | `;` |
| control_86_2_sdl | control_step | `s->throttle = 0.0f;` to `;` | `;` |
| control_87_2_sdl | control_step | `s->pulse_us = 1000u;` to `;` | `;` |
| control_88_2_sdl | control_step | `out->mode = s->mode;` to `;` | `;` |
| control_89_37_ror | control_step | `!=` to `==` | `out->mode_changed = (previous_mode == s->mode);` |
| control_89_2_sdl | control_step | `out->mode_changed = (previous_mode != s-` to `;` | `;` |
| control_95_2_sdl (never run) | control_step | `s->mode = MODE_LANDED;` to `;` | `;` |
| control_96_2_sdl (never run) | control_step | `s->throttle = 0.0f;` to `;` | `;` |
| control_97_2_sdl (never run) | control_step | `s->pulse_us = 1000u;` to `;` | `;` |
| control_98_2_sdl (never run) | control_step | `out->mode = s->mode;` to `;` | `;` |
| control_99_37_ror (never run) | control_step | `!=` to `==` | `out->mode_changed = (previous_mode == s->mode);` |
| control_99_2_sdl (never run) | control_step | `out->mode_changed = (previous_mode != s-` to `;` | `;` |
| control_100_2_sdl (never run) | control_step | `out->pulse_us = s->pulse_us;` to `;` | `;` |
| control_106_2_sdl (never run) | control_step | `s->mode = MODE_LANDED;` to `;` | `;` |
| control_107_2_sdl (never run) | control_step | `s->throttle = 0.0f;` to `;` | `;` |
| control_108_2_sdl (never run) | control_step | `s->pulse_us = 1000u;` to `;` | `;` |
| control_109_2_sdl (never run) | control_step | `out->mode = s->mode;` to `;` | `;` |
| control_110_37_ror (never run) | control_step | `!=` to `==` | `out->mode_changed = (previous_mode == s->mode);` |
| control_110_2_sdl (never run) | control_step | `out->mode_changed = (previous_mode != s-` to `;` | `;` |
| control_111_2_sdl (never run) | control_step | `out->pulse_us = s->pulse_us;` to `;` | `;` |
| control_117_2_sdl | control_step | `s->integral = 0.0f;` to `;` | `;` |
| control_118_2_sdl | control_step | `s->throttle = 0.0f;` to `;` | `;` |
| control_119_2_sdl | control_step | `s->pulse_us = 1000u;` to `;` | `;` |
| control_123_2_sdl (never run) | control_step | `s->mode = MODE_FAILSAFE;` to `;` | `;` |
| control_126_41_ror | control_step | `>=` to `>` | `} else if (s->mode == MODE_TAKEOFF && z > setpoint_m - 0.05f) {` |
| control_126_36_lcr | control_step | `&&` to `\|\|` | `} else if (s->mode == MODE_TAKEOFF \|\| z >= setpoint_m - 0.05f) {` |
| control_126_8_neg | control_step | `if (` to `if (!(` | `} else if (!(s->mode == MODE_TAKEOFF && z >= setpoint_m - 0.05f)) {` |
| control_132_2_sdl (never run) | control_step | `vz_cmd = clampf(failsafe_vz, -0.80f, -0.` to `;` | `;` |
| control_139_38_aor | control_step | `+` to `-` | `float u_raw = U_HOVER_FF + KP_V * ev - s->integral;` |
| control_140_44_ror | control_step | `>` to `>=` | `const int sat_high = (u_raw >= U_MAX && ev >= 0.0f);` |
| control_140_29_ror | control_step | `>=` to `>` | `const int sat_high = (u_raw > U_MAX && ev > 0.0f);` |
| control_141_43_ror | control_step | `<` to `<=` | `const int sat_low = (u_raw <= U_MIN && ev <= 0.0f);` |
| control_141_28_ror | control_step | `<=` to `<` | `const int sat_low = (u_raw < U_MIN && ev < 0.0f);` |
| control_142_54_ror | control_step | `<` to `<=` | `if (!sat_high && !sat_low && ev > -EV_INT_BAND && ev <= EV_INT_BAND) {` |
| control_142_33_ror | control_step | `>` to `>=` | `if (!sat_high && !sat_low && ev >= -EV_INT_BAND && ev < EV_INT_BAND) {` |
| control_142_15_lcr | control_step | `&&` to `\|\|` | `if (!sat_high \|\| !sat_low && ev > -EV_INT_BAND && ev < EV_INT_BAND) {` |
| control_142_27_lcr | control_step | `&&` to `\|\|` | `if (!sat_high && !sat_low \|\| ev > -EV_INT_BAND && ev < EV_INT_BAND) {` |
| control_142_48_lcr | control_step | `&&` to `\|\|` | `if (!sat_high && !sat_low && ev > -EV_INT_BAND \|\| ev < EV_INT_BAND) {` |
| control_143_42_aor | control_step | `*` to `/` | `s->integral = clampf(s->integral + KI_V / ev * dt, INT_MIN, INT_MAX);` |
| control_144_2_sdl | control_step | `u_raw = U_HOVER_FF + KP_V * ev + s->inte` to `;` | `;` |
| control_147_1_sdl | control_step | `s->throttle = u_cmd;` to `;` | `;` |
| control_152_2_sdl (never run) | control_step | `pulse = 1000u;` to `;` | `;` |
| control_155_2_sdl (never run) | control_step | `pulse = 2000u;` to `;` | `;` |
| control_160_10_ror | control_step | `>` to `>=` | `if (step >= max_step) {` |
| control_161_44_aor | control_step | `+` to `-` | `pulse = s->pulse_us + (uint32_t)(max_step - 0.5f);` |
| control_163_3_sdl (never run) | control_step | `pulse = 2000u;` to `;` | `;` |
| control_165_17_ror | control_step | `<` to `<=` | `} else if (step <= -1000.0f) {` |
| control_166_2_sdl (never run) | control_step | `pulse = 1000u;` to `;` | `;` |
| control_170_1_sdl | control_step | `out->mode = s->mode;` to `;` | `;` |
| control_171_36_ror | control_step | `!=` to `==` | `out->mode_changed = (previous_mode == s->mode);` |
| control_171_1_sdl | control_step | `out->mode_changed = (previous_mode != s-` to `;` | `;` |
| control_172_1_sdl | control_step | `out->throttle = s->throttle;` to `;` | `;` |
| control_174_1_sdl | control_step | `out->vz_cmd = vz_cmd;` to `;` | `;` |
| health_14_1_sdl | health_init | `memset(s, 0, sizeof(*s));` to `;` | `;` |
| health_19_1_sdl | health_begin_flight | `s->have_baro = 1;` to `;` | `;` |
| health_20_1_sdl | health_begin_flight | `s->last_baro_seq = baro_seq;` to `;` | `;` |
| health_21_1_sdl | health_begin_flight | `s->last_baro_p = 0;` to `;` | `;` |
| health_22_1_sdl | health_begin_flight | `s->same_count = 0;` to `;` | `;` |
| health_23_1_sdl | health_begin_flight | `s->since_baro_s = 0.0f;` to `;` | `;` |
| health_24_1_sdl | health_begin_flight | `s->baro_fault = 0;` to `;` | `;` |
| health_25_1_sdl | health_begin_flight | `s->touchdown = 0;` to `;` | `;` |
| health_34_1_sdl | health_step | `out->touchdown = s->touchdown;` to `;` | `;` |
| health_44_3_sdl | health_step | `s->since_baro_s = 0.0f;` to `;` | `;` |
| health_48_4_sdl | health_step | `s->same_count = 0;` to `;` | `;` |
| health_50_21_ror | health_step | `>=` to `>` | `if (s->same_count > HEALTH_STUCK_SAMPLES) {` |
| health_54_3_sdl | health_step | `s->last_baro_seq = baro_seq;` to `;` | `;` |
| health_56_3_sdl | health_step | `s->have_baro = 1;` to `;` | `;` |
| health_59_23_ror | health_step | `>` to `>=` | `if (s->since_baro_s >= HEALTH_MISSING_TIMEOUT_S) {` |
| health_59_3_neg | health_step | `if (` to `if (!(` | `if (!(s->since_baro_s > HEALTH_MISSING_TIMEOUT_S)) {` |
| health_64_2_sdl | health_step | `out->baro_fault = s->baro_fault;` to `;` | `;` |
| health_67_17_lcr | health_step | `&&` to `\|\|` | `if (in_failsafe \|\| !s->touchdown) {` |
| health_71_12_ror | health_step | `<=` to `<` | `if (z_est < HEALTH_TOUCHDOWN_Z_M) {` |
| health_72_3_sdl | health_step | `s->touchdown = 1;` to `;` | `;` |
| fusion_12_22_crp | (file scope) | `0.18f` to `0.162f` | `#define ACC_SIGMA_MS2 0.162f /* accelerometer noise + discretisation margin */` |
| fusion_12_22_crpb | (file scope) | `0.18f` to `0.198f` | `#define ACC_SIGMA_MS2 0.198f /* accelerometer noise + discretisation margin */` |
| fusion_15_18_crp | (file scope) | `0.1156f` to `0.10404f` | `#define BARO_R_M2 0.10404f /* (4 Pa / 11.9 Pa/m)^2 ~= (0.336 m)^2 */` |
| fusion_15_18_crpb | (file scope) | `0.1156f` to `0.12716f` | `#define BARO_R_M2 0.12716f /* (4 Pa / 11.9 Pa/m)^2 ~= (0.336 m)^2 */` |
| fusion_18_19_crp | (file scope) | `0.000225f` to `0.0002025f` | `#define RANGE_R_M2 0.0002025f /* (15 mm)^2 */` |
| fusion_18_19_crpb | (file scope) | `0.000225f` to `0.0002475f` | `#define RANGE_R_M2 0.0002475f /* (15 mm)^2 */` |
| fusion_21_35_crp | (file scope) | `500u` to `501u` | `#define BARO_OFFSET_WINDOW_SAMPLES 501u /* 10 s at 50 Hz: frozen offset noise ~1 cm */` |
| fusion_21_35_crpb | (file scope) | `500u` to `499u` | `#define BARO_OFFSET_WINDOW_SAMPLES 499u /* 10 s at 50 Hz: frozen offset noise ~1 cm */` |
| fusion_23_20_crpb | (file scope) | `0.01f` to `0.011f` | `#define INIT_Z_VAR (0.011f * 0.01f)` |
| fusion_23_28_crp | (file scope) | `0.01f` to `0.009f` | `#define INIT_Z_VAR (0.01f * 0.009f)` |
| fusion_24_21_crp | (file scope) | `0.01f` to `0.009f` | `#define INIT_VZ_VAR (0.009f * 0.01f)` |
| fusion_24_21_crpb | (file scope) | `0.01f` to `0.011f` | `#define INIT_VZ_VAR (0.011f * 0.01f)` |
| fusion_25_30_crp | (file scope) | `0.06f` to `0.054f` | `#define RANGE_RECENT_WINDOW_S 0.054f /* one 40 ms range period plus margin */` |
| fusion_25_30_crpb | (file scope) | `0.06f` to `0.066f` | `#define RANGE_RECENT_WINDOW_S 0.066f /* one 40 ms range period plus margin */` |
| fusion_35_19_crp | fusion_init | `0.0` to `0.1` | `baro_offset_sum = 0.1;` |
| fusion_36_17_crp | fusion_init | `0u` to `1u` | `baro_offset_n = 1u;` |
| fusion_37_19_crp | fusion_init | `1` to `2` | `s->baro_enabled = 2;` |
| fusion_42_22_crpb | fusion_calibrate_acc | `100000u` to `99999u` | `if (s->acc_calib_n < 99999u) {` |
| fusion_51_17_crp | fusion_calibrate_baro | `0u` to `1u` | `if (baro_raw != 1u && s->baro_calib_n < 100000u) {` |
| fusion_51_41_crpb | fusion_calibrate_baro | `100000u` to `99999u` | `if (baro_raw != 0u && s->baro_calib_n < 99999u) {` |
| fusion_59_22_crp | fusion_finish_calibration | `0u` to `1u` | `if (s->acc_calib_n > 1u) {` |
| fusion_64_16_crp (never run) | fusion_finish_calibration | `0.0f` to `0.1f` | `s->bias_ms2 = 0.1f;` |
| fusion_66_23_crp | fusion_finish_calibration | `0u` to `1u` | `if (s->baro_calib_n > 1u) {` |
| fusion_69_13_crp (never run) | fusion_finish_calibration | `101325.0f` to `91192.5f` | `s->p0_pa = 91192.5f;` |
| fusion_69_13_crpb (never run) | fusion_finish_calibration | `101325.0f` to `111458.0f` | `s->p0_pa = 111458.0f;` |
| fusion_74_18_crp | fusion_finish_calibration | `0.0f` to `0.1f` | `s->baro_offset = 0.1f;` |
| fusion_78_14_crp | fusion_finish_calibration | `0` to `1` | `for (int i = 1; i < FUSION_HIST_LEN; i++) {` |
| fusion_79_17_crp | fusion_finish_calibration | `0.0f` to `0.1f` | `s->z_hist[i] = 0.1f;` |
| fusion_81_15_crp | fusion_finish_calibration | `0` to `1` | `s->hist_idx = 1;` |
| fusion_82_21_crp | fusion_finish_calibration | `1.0f` to `0.9f` | `s->range_recent_s = 0.9f;` |
| fusion_82_21_crpb | fusion_finish_calibration | `1.0f` to `1.1f` | `s->range_recent_s = 1.1f;` |
| fusion_84_20_crp | fusion_finish_calibration | `0u` to `1u` | `s->range_updates = 1u;` |
| fusion_85_19_crp | fusion_finish_calibration | `0.0` to `0.1` | `baro_offset_sum = 0.1;` |
| fusion_86_17_crp | fusion_finish_calibration | `0u` to `1u` | `baro_offset_n = 1u;` |
| fusion_87_17_crp | fusion_finish_calibration | `1` to `2` | `s->calibrated = 2;` |
| fusion_92_29_crp | fusion_set_baro_enabled | `1` to `2` | `s->baro_enabled = enabled ? 2 : 0;` |
| fusion_92_29_crpb | fusion_set_baro_enabled | `1` to `0` | `s->baro_enabled = enabled ? 0 : 0;` |
| fusion_92_33_crp | fusion_set_baro_enabled | `0` to `1` | `s->baro_enabled = enabled ? 1 : 1;` |
| fusion_110_9_crp | fusion_predict | `25.0f` to `22.5f` | `if (a > 22.5f \|\| a < -25.0f) {` |
| fusion_110_9_crpb | fusion_predict | `25.0f` to `27.5f` | `if (a > 27.5f \|\| a < -25.0f) {` |
| fusion_110_23_crp | fusion_predict | `25.0f` to `22.5f` | `if (a > 25.0f \|\| a < -22.5f) {` |
| fusion_110_23_crpb | fusion_predict | `25.0f` to `27.5f` | `if (a > 25.0f \|\| a < -27.5f) {` |
| fusion_111_6_crp (never run) | fusion_predict | `0.0f` to `0.1f` | `a = 0.1f;` |
| fusion_114_22_crp | fusion_predict | `0.5f` to `0.45f` | `s->z += s->vz * dt + 0.45f * a * dt2;` |
| fusion_114_22_crpb | fusion_predict | `0.5f` to `0.55f` | `s->z += s->vz * dt + 0.55f * a * dt2;` |
| fusion_118_23_crp | fusion_predict | `0.25f` to `0.225f` | `const float qzz = q * 0.225f * dt2 * dt2;` |
| fusion_118_23_crpb | fusion_predict | `0.25f` to `0.275f` | `const float qzz = q * 0.275f * dt2 * dt2;` |
| fusion_119_23_crp | fusion_predict | `0.5f` to `0.45f` | `const float qzv = q * 0.45f * dt * dt2;` |
| fusion_119_23_crpb | fusion_predict | `0.5f` to `0.55f` | `const float qzv = q * 0.55f * dt * dt2;` |
| fusion_121_28_crp | fusion_predict | `2.0f` to `1.8f` | `const float p00 = s->p00 + 1.8f * dt * s->p01 + dt2 * s->p11 + qzz;` |
| fusion_121_28_crpb | fusion_predict | `2.0f` to `2.2f` | `const float p00 = s->p00 + 2.2f * dt * s->p01 + dt2 * s->p11 + qzz;` |
| fusion_138_20_crp | fusion_update_position | `12f` to `13f` | `if (s_term <= 1.0e-13f) {` |
| fusion_138_20_crpb | fusion_update_position | `12f` to `11f` | `if (s_term <= 1.0e-11f) {` |
| fusion_150_19_crp | fusion_update_position | `9f` to `10f` | `if (s->p00 < 1.0e-10f) {` |
| fusion_150_19_crpb | fusion_update_position | `9f` to `8f` | `if (s->p00 < 1.0e-8f) {` |
| fusion_151_16_crp (never run) | fusion_update_position | `9f` to `10f` | `s->p00 = 1.0e-10f;` |
| fusion_151_16_crpb (never run) | fusion_update_position | `9f` to `8f` | `s->p00 = 1.0e-8f;` |
| fusion_153_19_crp | fusion_update_position | `9f` to `10f` | `if (s->p11 < 1.0e-10f) {` |
| fusion_153_19_crpb | fusion_update_position | `9f` to `8f` | `if (s->p11 < 1.0e-8f) {` |
| fusion_154_16_crp (never run) | fusion_update_position | `9f` to `10f` | `s->p11 = 1.0e-10f;` |
| fusion_154_16_crpb (never run) | fusion_update_position | `9f` to `8f` | `s->p11 = 1.0e-8f;` |
| fusion_166_17_crp | fusion_update_baro | `1` to `2` | `(s->hist_idx - 2 - FUSION_BARO_DELAY_STEPS + 2 * FUSION_HIST_LEN) % FUSION_HIST_LEN;` |
| fusion_166_17_crpb | fusion_update_baro | `1` to `0` | `(s->hist_idx - 0 - FUSION_BARO_DELAY_STEPS + 2 * FUSION_HIST_LEN) % FUSION_HIST_LEN;` |
| fusion_166_47_crp | fusion_update_baro | `2` to `3` | `(s->hist_idx - 1 - FUSION_BARO_DELAY_STEPS + 3 * FUSION_HIST_LEN) % FUSION_HIST_LEN;` |
| fusion_166_47_crpb | fusion_update_baro | `2` to `1` | `(s->hist_idx - 1 - FUSION_BARO_DELAY_STEPS + 1 * FUSION_HIST_LEN) % FUSION_HIST_LEN;` |
| fusion_176_46_crp | fusion_update_baro | `1.0` to `0.9` | `((double)BARO_OFFSET_WINDOW_SAMPLES + 0.9);` |
| fusion_176_46_crpb | fusion_update_baro | `1.0` to `1.1` | `((double)BARO_OFFSET_WINDOW_SAMPLES + 1.1);` |
| fusion_189_19_crp | fusion_update_baro | `12f` to `13f` | `if (s_term > 1.0e-13f) {` |
| fusion_189_19_crpb | fusion_update_baro | `12f` to `11f` | `if (s_term > 1.0e-11f) {` |
| fusion_198_20_crp | fusion_update_baro | `9f` to `10f` | `if (s->p00 < 1.0e-10f) {` |
| fusion_198_20_crpb | fusion_update_baro | `9f` to `8f` | `if (s->p00 < 1.0e-8f) {` |
| fusion_199_17_crp (never run) | fusion_update_baro | `9f` to `10f` | `s->p00 = 1.0e-10f;` |
| fusion_199_17_crpb (never run) | fusion_update_baro | `9f` to `8f` | `s->p00 = 1.0e-8f;` |
| fusion_201_20_crp | fusion_update_baro | `9f` to `10f` | `if (s->p11 < 1.0e-10f) {` |
| fusion_201_20_crpb | fusion_update_baro | `9f` to `8f` | `if (s->p11 < 1.0e-8f) {` |
| fusion_202_17_crp (never run) | fusion_update_baro | `9f` to `10f` | `s->p11 = 1.0e-10f;` |
| fusion_202_17_crpb (never run) | fusion_update_baro | `9f` to `8f` | `s->p11 = 1.0e-8f;` |
| fusion_213_43_crpb | fusion_update_range | `50u` to `49u` | `if (range_mm == 0xFFFFFFFFu \|\| range_mm < 49u \|\| range_mm > 4000u) {` |
| fusion_213_61_crp | fusion_update_range | `4000u` to `4001u` | `if (range_mm == 0xFFFFFFFFu \|\| range_mm < 50u \|\| range_mm > 4001u) {` |
| fusion_219_21_crp | fusion_update_range | `0.0f` to `0.1f` | `s->range_recent_s = 0.1f;` |
| control_9_22_crp | (file scope) | `1` to `2` | `#define MODE_TAKEOFF 2` |
| control_11_22_crp | (file scope) | `3` to `4` | `#define MODE_FAILSAFE 4` |
| control_12_22_crp | (file scope) | `4` to `5` | `#define MODE_LANDED 5` |
| control_12_22_crpb | (file scope) | `4` to `3` | `#define MODE_LANDED 3` |
| control_16_21_crp | (file scope) | `0.60f` to `0.54f` | `#define U_HOVER_FF 0.54f` |
| control_16_21_crpb | (file scope) | `0.60f` to `0.66f` | `#define U_HOVER_FF 0.66f` |
| control_19_21_crp | (file scope) | `2.00f` to `1.8f` | `#define KP_Z 1.8f /* (m/s) per m */` |
| control_19_21_crpb | (file scope) | `2.00f` to `2.2f` | `#define KP_Z 2.2f /* (m/s) per m */` |
| control_22_21_crp | (file scope) | `1.65f` to `1.485f` | `#define CLIMB_MAX_MS 1.485f /* below the 2.5 m/s limit */` |
| control_22_21_crpb | (file scope) | `1.65f` to `1.815f` | `#define CLIMB_MAX_MS 1.815f /* below the 2.5 m/s limit */` |
| control_25_21_crp | (file scope) | `0.80f` to `0.72f` | `#define SINK_MAX_MS 0.72f /* velocity loop overshoots ~0.10 m/s: measured sink ~0.90, limit 1.2 */` |
| control_25_21_crpb | (file scope) | `0.80f` to `0.88f` | `#define SINK_MAX_MS 0.88f /* velocity loop overshoots ~0.10 m/s: measured sink ~0.90, limit 1.2 */` |
| control_28_21_crp | (file scope) | `0.35f` to `0.315f` | `#define KP_V 0.315f /* throttle per m/s */` |
| control_28_21_crpb | (file scope) | `0.35f` to `0.385f` | `#define KP_V 0.385f /* throttle per m/s */` |
| control_31_21_crp | (file scope) | `0.25f` to `0.225f` | `#define KI_V 0.225f /* throttle per (m/s * s) */` |
| control_31_21_crpb | (file scope) | `0.25f` to `0.275f` | `#define KI_V 0.275f /* throttle per (m/s * s) */` |
| control_34_23_crp | (file scope) | `0.20f` to `0.18f` | `#define INT_MIN (-0.18f)` |
| control_34_23_crpb | (file scope) | `0.20f` to `0.22f` | `#define INT_MIN (-0.22f)` |
| control_37_22_crp | (file scope) | `0.20f` to `0.18f` | `#define INT_MAX (0.18f)` |
| control_37_22_crpb | (file scope) | `0.20f` to `0.22f` | `#define INT_MAX (0.22f)` |
| control_40_21_crp | (file scope) | `1.20f` to `1.08f` | `#define EV_INT_BAND 1.08f` |
| control_40_21_crpb | (file scope) | `1.20f` to `1.32f` | `#define EV_INT_BAND 1.32f` |
| control_42_21_crp | (file scope) | `0.0f` to `0.1f` | `#define U_MIN 0.1f` |
| control_43_21_crpb | (file scope) | `1.0f` to `1.1f` | `#define U_MAX 1.1f` |
| control_44_28_crp | (file scope) | `3000.0f` to `2700.0f` | `#define PULSE_SLEW_US_PER_S 2700.0f /* 30 us per 10 ms, limit 100 us per 10 ms */` |
| control_44_28_crpb | (file scope) | `3000.0f` to `3300.0f` | `#define PULSE_SLEW_US_PER_S 3300.0f /* 30 us per 10 ms, limit 100 us per 10 ms */` |
| control_59_11_crp | control_init | `0` to `1` | `memset(s, 1, sizeof(*s));` |
| control_61_15_crp | control_init | `1000u` to `1001u` | `s->pulse_us = 1001u;` |
| control_61_15_crpb | control_init | `1000u` to `999u` | `s->pulse_us = 999u;` |
| control_62_18_crp | control_init | `1` to `2` | `s->initialized = 2;` |
| control_62_18_crpb | control_init | `1` to `0` | `s->initialized = 0;` |
| control_68_13_crp (never run) | control_begin_flight | `0` to `1` | `s->landed = 1;` |
| control_69_15_crp (never run) | control_begin_flight | `0.0f` to `0.1f` | `s->integral = 0.1f;` |
| control_70_15_crp (never run) | control_begin_flight | `0.0f` to `0.1f` | `s->throttle = 0.1f;` |
| control_71_15_crp (never run) | control_begin_flight | `1000u` to `1001u` | `s->pulse_us = 1001u;` |
| control_71_15_crpb (never run) | control_begin_flight | `1000u` to `999u` | `s->pulse_us = 999u;` |
| control_80_13_crp | control_step | `0` to `1` | `memset(out, 1, sizeof(*out));` |
| control_85_16_crp | control_step | `0.0f` to `0.1f` | `s->integral = 0.1f;` |
| control_86_16_crp | control_step | `0.0f` to `0.1f` | `s->throttle = 0.1f;` |
| control_96_16_crp (never run) | control_step | `0.0f` to `0.1f` | `s->throttle = 0.1f;` |
| control_97_16_crp (never run) | control_step | `1000u` to `1001u` | `s->pulse_us = 1001u;` |
| control_97_16_crpb (never run) | control_step | `1000u` to `999u` | `s->pulse_us = 999u;` |
| control_105_14_crp (never run) | control_step | `1` to `2` | `s->landed = 2;` |
| control_105_14_crpb (never run) | control_step | `1` to `0` | `s->landed = 0;` |
| control_107_16_crp (never run) | control_step | `0.0f` to `0.1f` | `s->throttle = 0.1f;` |
| control_108_16_crp (never run) | control_step | `1000u` to `1001u` | `s->pulse_us = 1001u;` |
| control_108_16_crpb (never run) | control_step | `1000u` to `999u` | `s->pulse_us = 999u;` |
| control_117_16_crp | control_step | `0.0f` to `0.1f` | `s->integral = 0.1f;` |
| control_119_16_crp | control_step | `1000u` to `1001u` | `s->pulse_us = 1001u;` |
| control_119_16_crpb | control_step | `1000u` to `999u` | `s->pulse_us = 999u;` |
| control_126_57_crp | control_step | `0.05f` to `0.045f` | `} else if (s->mode == MODE_TAKEOFF && z >= setpoint_m - 0.045f) {` |
| control_126_57_crpb | control_step | `0.05f` to `0.055f` | `} else if (s->mode == MODE_TAKEOFF && z >= setpoint_m - 0.055f) {` |
| control_132_32_crp (never run) | control_step | `0.80f` to `0.72f` | `vz_cmd = clampf(failsafe_vz, -0.72f, -0.20f);` |
| control_132_32_crpb (never run) | control_step | `0.80f` to `0.88f` | `vz_cmd = clampf(failsafe_vz, -0.88f, -0.20f);` |
| control_132_40_crp (never run) | control_step | `0.20f` to `0.18f` | `vz_cmd = clampf(failsafe_vz, -0.80f, -0.18f);` |
| control_132_40_crpb (never run) | control_step | `0.20f` to `0.22f` | `vz_cmd = clampf(failsafe_vz, -0.80f, -0.22f);` |
| control_140_46_crp | control_step | `0.0f` to `0.1f` | `const int sat_high = (u_raw >= U_MAX && ev > 0.1f);` |
| control_141_45_crp | control_step | `0.0f` to `0.1f` | `const int sat_low = (u_raw <= U_MIN && ev < 0.1f);` |
| control_149_17_crpb | control_step | `1000.0f` to `1100.0f` | `float pulse_f = 1100.0f + 1000.0f * u_cmd;` |
| control_149_27_crpb | control_step | `1000.0f` to `1100.0f` | `float pulse_f = 1000.0f + 1100.0f * u_cmd;` |
| control_150_39_crp | control_step | `0.5f` to `0.45f` | `uint32_t pulse = (uint32_t)(pulse_f + 0.45f);` |
| control_150_39_crpb | control_step | `0.5f` to `0.55f` | `uint32_t pulse = (uint32_t)(pulse_f + 0.55f);` |
| control_151_13_crpb | control_step | `1000u` to `999u` | `if (pulse < 999u) {` |
| control_152_10_crp (never run) | control_step | `1000u` to `1001u` | `pulse = 1001u;` |
| control_152_10_crpb (never run) | control_step | `1000u` to `999u` | `pulse = 999u;` |
| control_154_13_crp | control_step | `2000u` to `2001u` | `if (pulse > 2001u) {` |
| control_155_10_crp (never run) | control_step | `2000u` to `2001u` | `pulse = 2001u;` |
| control_155_10_crpb (never run) | control_step | `2000u` to `1999u` | `pulse = 1999u;` |
| control_161_46_crp | control_step | `0.5f` to `0.45f` | `pulse = s->pulse_us + (uint32_t)(max_step + 0.45f);` |
| control_161_46_crpb | control_step | `0.5f` to `0.55f` | `pulse = s->pulse_us + (uint32_t)(max_step + 0.55f);` |
| control_162_14_crp | control_step | `2000u` to `2001u` | `if (pulse > 2001u) {` |
| control_163_11_crp (never run) | control_step | `2000u` to `2001u` | `pulse = 2001u;` |
| control_163_11_crpb (never run) | control_step | `2000u` to `1999u` | `pulse = 1999u;` |
| control_165_20_crp | control_step | `1000.0f` to `900.0f` | `} else if (step < -900.0f) {` |
| control_165_20_crpb | control_step | `1000.0f` to `1100.0f` | `} else if (step < -1100.0f) {` |
| control_166_10_crp (never run) | control_step | `1000u` to `1001u` | `pulse = 1001u;` |
| control_166_10_crpb (never run) | control_step | `1000u` to `999u` | `pulse = 999u;` |
| health_10_30_crp | (file scope) | `0.35f` to `0.315f` | `#define FAILSAFE_DESCENT_VZ (-0.315f)` |
| health_10_30_crpb | (file scope) | `0.35f` to `0.385f` | `#define FAILSAFE_DESCENT_VZ (-0.385f)` |
| health_14_11_crp | health_init | `0` to `1` | `memset(s, 1, sizeof(*s));` |
| health_19_16_crp | health_begin_flight | `1` to `2` | `s->have_baro = 2;` |
| health_19_16_crpb | health_begin_flight | `1` to `0` | `s->have_baro = 0;` |
| health_21_18_crp | health_begin_flight | `0` to `1` | `s->last_baro_p = 1;` |
| health_22_17_crp | health_begin_flight | `0` to `1` | `s->same_count = 1;` |
| health_23_19_crp | health_begin_flight | `0.0f` to `0.1f` | `s->since_baro_s = 0.1f;` |
| health_38_19_crp | health_step | `0` to `1` | `out->new_fault = 1;` |
| health_43_26_crp | health_step | `1` to `2` | `out->new_baro_sample = 2;` |
| health_43_26_crpb | health_step | `1` to `0` | `out->new_baro_sample = 0;` |
| health_44_21_crp | health_step | `0.0f` to `0.1f` | `s->since_baro_s = 0.1f;` |
| health_52_21_crp | health_step | `1` to `2` | `out->new_fault = 2;` |
| health_56_18_crp | health_step | `1` to `2` | `s->have_baro = 2;` |
| health_61_21_crp | health_step | `1` to `2` | `out->new_fault = 2;` |
| health_72_18_crp | health_step | `1` to `2` | `s->touchdown = 2;` |
| health_72_18_crpb | health_step | `1` to `0` | `s->touchdown = 0;` |
