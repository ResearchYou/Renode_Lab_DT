# Generated mutants: pressguard

Reference `bc80d7e`, trusted host suite. 1010 mutants: 0 do not compile, 49 have the object code of the reference or of another mutant, 961 judged: 676 killed, 285 survived (score 70 %). Of the survivors 263 change the logic and the rest a constant.

| Function | Judged | Survived | On lines the suite never runs | Hand-written mutants touch it |
|---|---|---|---|---|
| `stroke.c` pg_stroke_step | 144 | 85 | 34 | yes |
| `scan.c` pg_scan | 83 | 31 | 2 | yes |
| `crossmon.c` pg_crossmon_compare | 29 | 16 | 2 | yes |
| `crossmon.c` pg_crossmon_rx | 22 | 12 | 2 | no |
| `stroke.c` abort_stroke | 14 | 11 | 1 | no |
| `scan.c` pg_scan_init | 13 | 10 | 0 | yes |
| `stroke.c` fault_bits | 11 | 9 | 2 | no |
| `inputs.c` pg_inputs_update | 32 | 8 | 0 | yes |
| `twohand.c` pg_twohand_update | 35 | 8 | 0 | yes |
| `stroke.c` finish | 24 | 8 | 0 | no |
| `inputs.c` pg_inputs_waiting_reset | 7 | 7 | 7 | no |
| `twohand.c` pg_twohand_init | 9 | 7 | 0 | no |
| `crossmon.c` pg_crossmon_reset_edge | 7 | 7 | 4 | no |
| `inputs.c` pg_inputs_reset_edge | 16 | 6 | 0 | yes |
| `valvemon.c` pg_valvemon_reset_edge | 6 | 6 | 2 | no |
| `pg_codec.c` pdu_len_ok | 5 | 5 | 0 | no |
| `stroke.c` any_fault | 5 | 5 | 0 | no |
| `pg_codec.c` pg_frame_parse | 43 | 4 | 1 | yes |
| `twohand.c` pg_twohand_stop | 5 | 4 | 0 | no |
| `stroke.c` any_lat | 4 | 4 | 0 | no |
| `crossmon.c` pg_crossmon_init | 7 | 4 | 0 | no |
| `stroke.c` enter_fault | 7 | 3 | 0 | no |
| `pg_codec.c` pg_frame_build | 36 | 2 | 0 | yes |
| `pg_codec.c` pg_status_build | 17 | 2 | 0 | no |
| `supervision.c` pg_sup_feed | 38 | 2 | 0 | no |
| `supervision.c` pg_sup_feed_classified | 20 | 2 | 0 | yes |
| `supervision.c` pg_sup_reset_edge | 11 | 2 | 0 | yes |
| `twohand.c` pg_twohand_held | 4 | 2 | 0 | no |
| `valvemon.c` pg_valvemon_update | 13 | 2 | 0 | yes |
| `supervision.c` record_error | 11 | 1 | 0 | no |
| `supervision.c` pg_sup_init | 4 | 1 | 0 | no |
| `supervision.c` pg_sup_passivate | 1 | 1 | 1 | no |
| `inputs.c` pair_closed | 2 | 1 | 0 | no |
| `inputs.c` pg_inputs_clear | 6 | 1 | 0 | no |
| `twohand.c` pg_twohand_released | 1 | 1 | 0 | no |
| `stroke.c` estop_both_closed | 1 | 1 | 0 | no |
| `stroke.c` curtain_clear | 1 | 1 | 0 | no |
| `stroke.c` mute_zone_ok | 2 | 1 | 0 | yes |
| `stroke.c` pg_stroke_init | 2 | 1 | 0 | no |
| `crossmon.c` pg_crossmon_build | 7 | 1 | 0 | no |
| `pg_codec.c` (file scope) | 2 | 0 | 0 | no |
| `pg_codec.c` put16 | 8 | 0 | 0 | yes |
| `pg_codec.c` put32 | 18 | 0 | 0 | yes |
| `pg_codec.c` get16 | 5 | 0 | 0 | yes |
| `pg_codec.c` get32 | 13 | 0 | 0 | yes |
| `pg_codec.c` pg_crc16 | 16 | 0 | 0 | yes |
| `pg_codec.c` crc32_raw | 15 | 0 | 0 | no |
| `pg_codec.c` pg_crc32_conn | 3 | 0 | 0 | yes |
| `pg_codec.c` crc_of_pdu_ok | 8 | 0 | 0 | no |
| `pg_codec.c` pg_input_build | 14 | 0 | 0 | yes |
| `pg_codec.c` pg_output_build | 14 | 0 | 0 | no |
| `pg_codec.c` pg_xstate_build | 20 | 0 | 0 | no |
| `pg_codec.c` pg_input_check | 13 | 0 | 0 | no |
| `pg_codec.c` pg_output_check | 13 | 0 | 0 | no |
| `pg_codec.c` pg_xstate_check | 19 | 0 | 0 | no |
| `pg_codec.c` pg_status_check | 17 | 0 | 0 | no |
| `pg_codec.c` pg_classify | 13 | 0 | 0 | no |
| `supervision.c` pg_sup_poll_timeout | 9 | 0 | 0 | yes |
| `supervision.c` pg_sup_ok | 3 | 0 | 0 | yes |
| `inputs.c` bit | 2 | 0 | 0 | no |
| `inputs.c` is_equivalent | 3 | 0 | 0 | no |
| `inputs.c` disagrees | 2 | 0 | 0 | no |
| `inputs.c` pair_open | 1 | 0 | 0 | no |
| `inputs.c` pg_inputs_init | 3 | 0 | 0 | no |
| `inputs.c` pg_inputs_faulted | 5 | 0 | 0 | no |
| `stroke.c` bit | 2 | 0 | 0 | no |
| `valvemon.c` pg_valvemon_init | 2 | 0 | 0 | no |
| `crossmon.c` pg_crossmon_fault | 1 | 0 | 0 | no |
| `scan.c` due | 7 | 0 | 0 | yes |
| `scan.c` spool_bit | 2 | 0 | 0 | yes |
| `scan.c` pg_scan_input | 3 | 0 | 0 | yes |

## Survivors

| Mutant | Function | Change | Line after the change |
|---|---|---|---|
| pg_codec_81_12_ror | pg_frame_build | `>` to `>=` | `if (len >= PG_MAX_PAYLOAD) {` |
| pg_codec_89_25_ror | pg_frame_build | `<` to `<=` | `for (size_t i = 0; i <= len; i++) {` |
| pg_codec_101_12_ror | pg_frame_parse | `<` to `<=` | `if (len <= PG_OVERHEAD \|\| buf[0] != PG_SYNC) {` |
| pg_codec_101_26_lcr | pg_frame_parse | `\|\|` to `&&` | `if (len < PG_OVERHEAD && buf[0] != PG_SYNC) {` |
| pg_codec_102_15_ret (never run) | pg_frame_parse | `false` to `true` | `return true;` |
| pg_codec_106_13_ror | pg_frame_parse | `>` to `>=` | `if (plen >= PG_MAX_PAYLOAD \|\| len != plen + PG_OVERHEAD) {` |
| pg_codec_165_4_sdl | pg_status_build | `out[7] = (uint8_t)0u;` to `;` | `;` |
| pg_codec_218_15_ror | pdu_len_ok | `==` to `!=` | `return len != PG_INPUT_LEN \|\| len == PG_OUTPUT_LEN \|\| len == PG_XSTATE_LEN \|\|` |
| pg_codec_218_38_ror | pdu_len_ok | `==` to `!=` | `return len == PG_INPUT_LEN \|\| len != PG_OUTPUT_LEN \|\| len == PG_XSTATE_LEN \|\|` |
| pg_codec_218_62_ror | pdu_len_ok | `==` to `!=` | `return len == PG_INPUT_LEN \|\| len == PG_OUTPUT_LEN \|\| len != PG_XSTATE_LEN \|\|` |
| pg_codec_218_31_lcr | pdu_len_ok | `\|\|` to `&&` | `return len == PG_INPUT_LEN && len == PG_OUTPUT_LEN \|\| len == PG_XSTATE_LEN \|\|` |
| pg_codec_218_79_lcr | pdu_len_ok | `\|\|` to `&&` | `return len == PG_INPUT_LEN \|\| len == PG_OUTPUT_LEN \|\| len == PG_XSTATE_LEN &&` |
| supervision_15_4_sdl | record_error | `s->seen_valid = false;` to `;` | `;` |
| supervision_24_4_sdl | pg_sup_init | `s->last_valid_ms = now_ms;` to `;` | `;` |
| supervision_33_35_ror | pg_sup_feed | `!=` to `==` | `if (len != PG_INPUT_LEN && len == PG_OUTPUT_LEN && len != PG_XSTATE_LEN &&` |
| supervision_33_59_ror | pg_sup_feed | `!=` to `==` | `if (len != PG_INPUT_LEN && len != PG_OUTPUT_LEN && len == PG_XSTATE_LEN &&` |
| supervision_66_8_sdl | pg_sup_feed_classified | `r.passivated = true;` to `;` | `;` |
| supervision_75_21_ror | pg_sup_feed_classified | `<` to `<=` | `if (s->valid_run <= PG_VALVE_RUN) {` |
| supervision_110_20_lcr | pg_sup_reset_edge | `\|\|` to `&&` | `if (!reset_prev && reset_now) {` |
| supervision_114_15_ret | pg_sup_reset_edge | `false` to `true` | `return true;` |
| supervision_125_4_sdl (never run) | pg_sup_passivate | `s->passivated = true;` to `;` | `;` |
| inputs_64_47_lcr | pair_closed | `&&` to `\|\|` | `return is_equivalent(pair) ? (a && b) : (a \|\| !b);` |
| inputs_84_4_sdl | pg_inputs_update | `in->raw = raw;` to `;` | `;` |
| inputs_88_12_sdl | pg_inputs_update | `in->discrep[pair] = false;` to `;` | `;` |
| inputs_99_49_ror | pg_inputs_update | `>` to `>=` | `if ((uint32_t)(now_ms - in->t0_ms[pair]) >= PG_DISCREPANCY_MS) {` |
| inputs_101_12_sdl | pg_inputs_update | `in->cleared_open[pair] = false;` to `;` | `;` |
| inputs_102_12_sdl | pg_inputs_update | `in->lamp_reset = true;` to `;` | `;` |
| inputs_107_33_ror | pg_inputs_update | `<` to `<=` | `for (unsigned pair = 0; pair <= PG_PAIR_COUNT; pair++) {` |
| inputs_113_42_lcr | pg_inputs_update | `&&` to `\|\|` | `} else if (in->cleared_open[pair] \|\| pair_closed(raw, pair)) {` |
| inputs_113_15_neg | pg_inputs_update | `if (` to `if (!(` | `} else if (!(in->cleared_open[pair] && pair_closed(raw, pair))) {` |
| inputs_125_20_lcr | pg_inputs_reset_edge | `\|\|` to `&&` | `if (!reset_prev && reset_now) {` |
| inputs_130_33_ror | pg_inputs_reset_edge | `<` to `<=` | `for (unsigned pair = 0; pair <= PG_PAIR_COUNT; pair++) {` |
| inputs_131_63_lcr | pg_inputs_reset_edge | `&&` to `\|\|` | `bool ready = in->fault[pair] && in->cleared_open[pair] \|\| in->cleared_closed[pair];` |
| inputs_137_8_sdl | pg_inputs_reset_edge | `in->discrep[pair] = false;` to `;` | `;` |
| inputs_138_8_sdl | pg_inputs_reset_edge | `in->cleared_open[pair] = false;` to `;` | `;` |
| inputs_139_8_sdl | pg_inputs_reset_edge | `in->cleared_closed[pair] = false;` to `;` | `;` |
| inputs_150_54_aor | pg_inputs_clear | `++` to `--` | `for (unsigned pair = 0; pair < PG_PAIR_COUNT; pair--) {` |
| inputs_175_33_ror (never run) | pg_inputs_waiting_reset | `<` to `<=` | `for (unsigned pair = 0; pair <= PG_PAIR_COUNT; pair++) {` |
| inputs_175_54_aor (never run) | pg_inputs_waiting_reset | `++` to `--` | `for (unsigned pair = 0; pair < PG_PAIR_COUNT; pair--) {` |
| inputs_176_28_lcr (never run) | pg_inputs_waiting_reset | `&&` to `\|\|` | `if (in->fault[pair] \|\| in->cleared_open[pair] && in->cleared_closed[pair]) {` |
| inputs_176_54_lcr (never run) | pg_inputs_waiting_reset | `&&` to `\|\|` | `if (in->fault[pair] && in->cleared_open[pair] \|\| in->cleared_closed[pair]) {` |
| inputs_176_8_neg (never run) | pg_inputs_waiting_reset | `if (` to `if (!(` | `if (!(in->fault[pair] && in->cleared_open[pair] && in->cleared_closed[pair])) {` |
| inputs_177_19_ret (never run) | pg_inputs_waiting_reset | `true` to `false` | `return false;` |
| twohand_8_4_sdl | pg_twohand_init | `th->left = false;` to `;` | `;` |
| twohand_9_4_sdl | pg_twohand_init | `th->right = false;` to `;` | `;` |
| twohand_10_4_sdl | pg_twohand_init | `th->left_latched = false;` to `;` | `;` |
| twohand_11_4_sdl | pg_twohand_init | `th->right_latched = false;` to `;` | `;` |
| twohand_14_4_sdl | pg_twohand_init | `th->first_ms = 0;` to `;` | `;` |
| twohand_15_4_sdl | pg_twohand_init | `th->need_release = false;` to `;` | `;` |
| twohand_20_53_lcr | pg_twohand_held | `&&` to `\|\|` | `return th->left && th->right && th->left_latched \|\| th->right_latched && th->started;` |
| twohand_20_74_lcr | pg_twohand_held | `&&` to `\|\|` | `return th->left && th->right && th->left_latched && th->right_latched \|\| th->started;` |
| twohand_25_21_lcr | pg_twohand_released | `&&` to `\|\|` | `return !th->left \|\| !th->right;` |
| twohand_30_4_sdl | pg_twohand_stop | `th->started = false;` to `;` | `;` |
| twohand_31_4_sdl | pg_twohand_stop | `th->left_latched = false;` to `;` | `;` |
| twohand_32_4_sdl | pg_twohand_stop | `th->right_latched = false;` to `;` | `;` |
| twohand_33_4_sdl | pg_twohand_stop | `th->activated = false;` to `;` | `;` |
| twohand_44_8_sdl | pg_twohand_update | `th->activated = false;` to `;` | `;` |
| twohand_45_8_sdl | pg_twohand_update | `th->left_latched = false;` to `;` | `;` |
| twohand_46_8_sdl | pg_twohand_update | `th->right_latched = false;` to `;` | `;` |
| twohand_53_26_lcr | pg_twohand_update | `\|\|` to `&&` | `if (!left_pressed && !right_pressed) {` |
| twohand_70_46_ror | pg_twohand_update | `<=` to `<` | `if ((uint32_t)(now_ms - th->first_ms) < PG_TWOHAND_MS) {` |
| twohand_70_30_aor | pg_twohand_update | `-` to `+` | `if ((uint32_t)(now_ms + th->first_ms) <= PG_TWOHAND_MS) {` |
| twohand_81_8_sdl | pg_twohand_update | `th->first_ms = now_ms;` to `;` | `;` |
| twohand_83_11_ret | pg_twohand_update | `false` to `true` | `return true;` |
| stroke_14_35_lcr | estop_both_closed | `&&` to `\|\|` | `return bit(raw, PG_IN_ESTOP_1) \|\| bit(raw, PG_IN_ESTOP_2);` |
| stroke_19_34_lcr | curtain_clear | `&&` to `\|\|` | `return bit(raw, PG_IN_OSSD_1) \|\| bit(raw, PG_IN_OSSD_2);` |
| stroke_27_62_lcr | mute_zone_ok | `&&` to `\|\|` | `return bit(raw, PG_IN_MUTE_ZONE) && !(bit(raw, PG_IN_TDC) \|\| bit(raw, PG_IN_BDC));` |
| stroke_32_4_sdl | pg_stroke_init | `memset(st, 0, sizeof(*st));` to `;` | `;` |
| stroke_40_4_neg | fault_bits | `if (` to `if (!(` | `if (!(st->estop_fault)) {` |
| stroke_41_8_sdl (never run) | fault_bits | `f \|= PG_FAULT_ESTOP;` to `;` | `;` |
| stroke_43_4_neg | fault_bits | `if (` to `if (!(` | `if (!(st->input_fault)) {` |
| stroke_44_8_sdl (never run) | fault_bits | `f \|= PG_FAULT_OSSD;` to `;` | `;` |
| stroke_46_4_neg | fault_bits | `if (` to `if (!(` | `if (!(st->comm_fault)) {` |
| stroke_47_8_sdl | fault_bits | `f \|= PG_FAULT_COMM;` to `;` | `;` |
| stroke_49_4_neg | fault_bits | `if (` to `if (!(` | `if (!(st->valve_fault)) {` |
| stroke_50_8_sdl | fault_bits | `f \|= PG_FAULT_VALVE;` to `;` | `;` |
| stroke_60_25_lcr | any_lat | `\|\|` to `&&` | `return st->input_lat && st->estop_lat \|\| st->comm_lat \|\| st->valve_lat \|\| st->partner_lat;` |
| stroke_60_42_lcr | any_lat | `\|\|` to `&&` | `return st->input_lat \|\| st->estop_lat && st->comm_lat \|\| st->valve_lat \|\| st->partner_lat;` |
| stroke_60_58_lcr | any_lat | `\|\|` to `&&` | `return st->input_lat \|\| st->estop_lat \|\| st->comm_lat && st->valve_lat \|\| st->partner_lat;` |
| stroke_60_75_lcr | any_lat | `\|\|` to `&&` | `return st->input_lat \|\| st->estop_lat \|\| st->comm_lat \|\| st->valve_lat && st->partner_lat;` |
| stroke_65_23_lcr | any_fault | `\|\|` to `&&` | `return any_lat(st) && st->input_fault \|\| st->estop_fault \|\| st->comm_fault \|\|` |
| stroke_65_42_lcr | any_fault | `\|\|` to `&&` | `return any_lat(st) \|\| st->input_fault && st->estop_fault \|\| st->comm_fault \|\|` |
| stroke_65_61_lcr | any_fault | `\|\|` to `&&` | `return any_lat(st) \|\| st->input_fault \|\| st->estop_fault && st->comm_fault \|\|` |
| stroke_65_79_lcr | any_fault | `\|\|` to `&&` | `return any_lat(st) \|\| st->input_fault \|\| st->estop_fault \|\| st->comm_fault &&` |
| stroke_66_27_lcr | any_fault | `\|\|` to `&&` | `st->valve_fault && st->partner_fault;` |
| stroke_71_4_sdl | enter_fault | `st->session = false;` to `;` | `;` |
| stroke_72_4_sdl | enter_fault | `st->want_down = false;` to `;` | `;` |
| stroke_73_14_ror | enter_fault | `==` to `!=` | `if (state != PG_ST_SAFE && st->state == PG_ST_LOCKOUT) {` |
| stroke_81_18_ror | abort_stroke | `==` to `!=` | `if (st->state != PG_ST_CLOSING \|\| st->state == PG_ST_MUTED \|\| st->state == PG_ST_DWELL \|\|` |
| stroke_81_48_ror | abort_stroke | `==` to `!=` | `if (st->state == PG_ST_CLOSING \|\| st->state != PG_ST_MUTED \|\| st->state == PG_ST_DWELL \|\|` |
| stroke_81_76_ror | abort_stroke | `==` to `!=` | `if (st->state == PG_ST_CLOSING \|\| st->state == PG_ST_MUTED \|\| st->state != PG_ST_DWELL \|\|` |
| stroke_81_35_lcr | abort_stroke | `\|\|` to `&&` | `if (st->state == PG_ST_CLOSING && st->state == PG_ST_MUTED \|\| st->state == PG_ST_DWELL \|\|` |
| stroke_81_63_lcr | abort_stroke | `\|\|` to `&&` | `if (st->state == PG_ST_CLOSING \|\| st->state == PG_ST_MUTED && st->state == PG_ST_DWELL \|\|` |
| stroke_81_91_lcr | abort_stroke | `\|\|` to `&&` | `if (st->state == PG_ST_CLOSING \|\| st->state == PG_ST_MUTED \|\| st->state == PG_ST_DWELL &&` |
| stroke_82_18_ror (never run) | abort_stroke | `==` to `!=` | `st->state != PG_ST_RETURN) {` |
| stroke_83_8_sdl | abort_stroke | `out->aborted = true;` to `;` | `;` |
| stroke_85_4_sdl | abort_stroke | `st->session = false;` to `;` | `;` |
| stroke_86_4_sdl | abort_stroke | `st->want_down = false;` to `;` | `;` |
| stroke_87_4_sdl | abort_stroke | `st->return_from_cycle = false;` to `;` | `;` |
| stroke_97_25_ror | finish | `==` to `!=` | `} else if (st->state != PG_ST_DWELL \|\| st->state == PG_ST_IDLE \|\|` |
| stroke_97_53_ror | finish | `==` to `!=` | `} else if (st->state == PG_ST_DWELL \|\| st->state != PG_ST_IDLE \|\|` |
| stroke_97_67_lcr | finish | `\|\|` to `&&` | `} else if (st->state == PG_ST_DWELL \|\| st->state == PG_ST_IDLE &&` |
| stroke_98_25_ror | finish | `==` to `!=` | `st->state != PG_ST_STOPPED \|\| st->state == PG_ST_BOOT) {` |
| stroke_98_55_ror | finish | `==` to `!=` | `st->state == PG_ST_STOPPED \|\| st->state != PG_ST_BOOT) {` |
| stroke_98_42_lcr | finish | `\|\|` to `&&` | `st->state == PG_ST_STOPPED && st->state == PG_ST_BOOT) {` |
| stroke_102_4_sdl | finish | `out->want_down = st->want_down;` to `;` | `;` |
| stroke_106_4_sdl | finish | `out->lamp_reset = st->estop_lat;` to `;` | `;` |
| stroke_119_4_sdl | pg_stroke_step | `memset(out, 0, sizeof(*out));` to `;` | `;` |
| stroke_121_4_sdl | pg_stroke_step | `st->input_fault = in->inputs_fault;` to `;` | `;` |
| stroke_122_4_sdl | pg_stroke_step | `st->estop_fault = in->estop_fault;` to `;` | `;` |
| stroke_123_4_sdl | pg_stroke_step | `st->comm_fault = in->comm_fault;` to `;` | `;` |
| stroke_124_4_sdl | pg_stroke_step | `st->valve_fault = in->valve_fault;` to `;` | `;` |
| stroke_128_8_sdl (never run) | pg_stroke_step | `st->input_lat = true;` to `;` | `;` |
| stroke_129_8_sdl (never run) | pg_stroke_step | `st->fault_latch_ms[0] = now_ms;` to `;` | `;` |
| stroke_130_8_sdl (never run) | pg_stroke_step | `out->faulted = true;` to `;` | `;` |
| stroke_131_8_sdl (never run) | pg_stroke_step | `enter_fault(st, PG_ST_LOCKOUT);` to `;` | `;` |
| stroke_133_4_sdl | pg_stroke_step | `st->input_lat_prev = in->inputs_fault;` to `;` | `;` |
| stroke_136_8_sdl (never run) | pg_stroke_step | `st->fault_latch_ms[1] = now_ms;` to `;` | `;` |
| stroke_137_8_sdl (never run) | pg_stroke_step | `out->faulted = true;` to `;` | `;` |
| stroke_138_8_sdl (never run) | pg_stroke_step | `st->estop_lat = true;` to `;` | `;` |
| stroke_139_8_sdl (never run) | pg_stroke_step | `enter_fault(st, PG_ST_LOCKOUT);` to `;` | `;` |
| stroke_141_8_sdl (never run) | pg_stroke_step | `st->estop_lat = true;` to `;` | `;` |
| stroke_142_8_sdl (never run) | pg_stroke_step | `enter_fault(st, PG_ST_LOCKOUT);` to `;` | `;` |
| stroke_144_4_sdl | pg_stroke_step | `st->estop_fault_prev = in->estop_fault;` to `;` | `;` |
| stroke_147_8_sdl | pg_stroke_step | `st->comm_lat = true;` to `;` | `;` |
| stroke_148_8_sdl | pg_stroke_step | `st->fault_latch_ms[2] = now_ms;` to `;` | `;` |
| stroke_149_8_sdl | pg_stroke_step | `out->faulted = true;` to `;` | `;` |
| stroke_150_8_sdl | pg_stroke_step | `enter_fault(st, PG_ST_SAFE);` to `;` | `;` |
| stroke_152_4_sdl | pg_stroke_step | `st->comm_lat_prev = in->comm_fault;` to `;` | `;` |
| stroke_155_8_sdl | pg_stroke_step | `st->valve_lat = true;` to `;` | `;` |
| stroke_156_8_sdl | pg_stroke_step | `st->fault_latch_ms[3] = now_ms;` to `;` | `;` |
| stroke_157_8_sdl | pg_stroke_step | `out->faulted = true;` to `;` | `;` |
| stroke_160_4_sdl | pg_stroke_step | `st->valve_lat_prev = in->valve_fault;` to `;` | `;` |
| stroke_163_8_sdl | pg_stroke_step | `st->partner_lat = true;` to `;` | `;` |
| stroke_164_8_sdl | pg_stroke_step | `st->fault_latch_ms[4] = now_ms;` to `;` | `;` |
| stroke_165_8_sdl | pg_stroke_step | `out->faulted = true;` to `;` | `;` |
| stroke_168_4_sdl | pg_stroke_step | `st->partner_lat_prev = in->partner_fault` to `;` | `;` |
| stroke_170_35_lcr | pg_stroke_step | `\|\|` to `&&` | `if (st->state == PG_ST_LOCKOUT && st->state == PG_ST_SAFE) {` |
| stroke_172_31_lcr (never run) | pg_stroke_step | `\|\|` to `&&` | `if (!st->estop_lat && !estop_open) {` |
| stroke_172_12_neg (never run) | pg_stroke_step | `if (` to `if (!(` | `if (!(!st->estop_lat \|\| !estop_open)) {` |
| stroke_173_16_sdl (never run) | pg_stroke_step | `st->input_lat = false;` to `;` | `;` |
| stroke_174_16_sdl (never run) | pg_stroke_step | `st->estop_lat = false;` to `;` | `;` |
| stroke_175_16_sdl (never run) | pg_stroke_step | `st->comm_lat = false;` to `;` | `;` |
| stroke_176_16_sdl (never run) | pg_stroke_step | `st->valve_lat = false;` to `;` | `;` |
| stroke_177_16_sdl (never run) | pg_stroke_step | `st->partner_lat = false;` to `;` | `;` |
| stroke_178_16_sdl (never run) | pg_stroke_step | `st->state = PG_ST_IDLE;` to `;` | `;` |
| stroke_185_22_lcr | pg_stroke_step | `&&` to `\|\|` | `if (st->estop_lat \|\| in->reset_edge && !any_fault(st)) {` |
| stroke_185_40_lcr | pg_stroke_step | `&&` to `\|\|` | `if (st->estop_lat && in->reset_edge \|\| !any_fault(st)) {` |
| stroke_185_4_neg | pg_stroke_step | `if (` to `if (!(` | `if (!(st->estop_lat && in->reset_edge && !any_fault(st))) {` |
| stroke_186_8_sdl (never run) | pg_stroke_step | `st->estop_lat = false;` to `;` | `;` |
| stroke_189_8_sdl | pg_stroke_step | `st->session = false;` to `;` | `;` |
| stroke_192_22_lcr | pg_stroke_step | `&&` to `\|\|` | `if (st->estop_lat \|\| !st->estop_fault && estop_both_closed(raw) && !any_lat(st)) {` |
| stroke_192_42_lcr | pg_stroke_step | `&&` to `\|\|` | `if (st->estop_lat && !st->estop_fault \|\| estop_both_closed(raw) && !any_lat(st)) {` |
| stroke_192_68_lcr | pg_stroke_step | `&&` to `\|\|` | `if (st->estop_lat && !st->estop_fault && estop_both_closed(raw) \|\| !any_lat(st)) {` |
| stroke_192_4_neg | pg_stroke_step | `if (` to `if (!(` | `if (!(st->estop_lat && !st->estop_fault && estop_both_closed(raw) && !any_lat(st))) {` |
| stroke_193_8_sdl (never run) | pg_stroke_step | `st->estop_lat = false;` to `;` | `;` |
| stroke_197_23_lcr | pg_stroke_step | `&&` to `\|\|` | `if (in->permit \|\| !estop_open) {` |
| stroke_197_8_neg | pg_stroke_step | `if (` to `if (!(` | `if (!(in->permit && !estop_open)) {` |
| stroke_199_12_sdl | pg_stroke_step | `st->session = true;` to `;` | `;` |
| stroke_201_8_sdl | pg_stroke_step | `finish(st, out, raw, in->ch_b);` to `;` | `;` |
| stroke_209_8_sdl | pg_stroke_step | `st->session = false;` to `;` | `;` |
| stroke_215_22_ror (never run) | pg_stroke_step | `!=` to `==` | `if (st->state == PG_ST_IDLE && st->state != PG_ST_STOPPED) {` |
| stroke_215_49_ror (never run) | pg_stroke_step | `!=` to `==` | `if (st->state != PG_ST_IDLE && st->state == PG_ST_STOPPED) {` |
| stroke_215_36_lcr (never run) | pg_stroke_step | `&&` to `\|\|` | `if (st->state != PG_ST_IDLE \|\| st->state != PG_ST_STOPPED) {` |
| stroke_215_8_neg (never run) | pg_stroke_step | `if (` to `if (!(` | `if (!(st->state != PG_ST_IDLE && st->state != PG_ST_STOPPED)) {` |
| stroke_216_12_sdl (never run) | pg_stroke_step | `abort_stroke(st, out, false);` to `;` | `;` |
| stroke_218_8_sdl (never run) | pg_stroke_step | `st->session = false;` to `;` | `;` |
| stroke_219_8_sdl (never run) | pg_stroke_step | `finish(st, out, raw, in->ch_b);` to `;` | `;` |
| stroke_226_8_sdl | pg_stroke_step | `st->session = true;` to `;` | `;` |
| stroke_227_8_sdl | pg_stroke_step | `st->want_down = false;` to `;` | `;` |
| stroke_228_8_sdl | pg_stroke_step | `st->return_from_cycle = false;` to `;` | `;` |
| stroke_229_39_lcr | pg_stroke_step | `\|\|` to `&&` | `if (st->state == PG_ST_STOPPED && !at_tdc) {` |
| stroke_245_16_sdl (never run) | pg_stroke_step | `abort_stroke(st, out, false);` to `;` | `;` |
| stroke_248_16_sdl | pg_stroke_step | `st->dwell_t0_ms = now_ms;` to `;` | `;` |
| stroke_260_16_sdl (never run) | pg_stroke_step | `st->state = PG_ST_CLOSING;` to `;` | `;` |
| stroke_261_43_lcr | pg_stroke_step | `&&` to `\|\|` | `} else if (bit(raw, PG_IN_BDC) \|\| !bit(raw, PG_IN_TDC)) {` |
| stroke_261_19_neg | pg_stroke_step | `if (` to `if (!(` | `} else if (!(bit(raw, PG_IN_BDC) && !bit(raw, PG_IN_TDC))) {` |
| stroke_268_53_ror | pg_stroke_step | `>=` to `>` | `if ((uint32_t)(now_ms - st->dwell_t0_ms) > PG_DWELL_MS) {` |
| stroke_278_16_sdl | pg_stroke_step | `st->return_from_cycle = false;` to `;` | `;` |
| stroke_280_16_sdl | pg_stroke_step | `st->session = false;` to `;` | `;` |
| stroke_284_12_neg (never run) | pg_stroke_step | `if (` to `if (!(` | `if (!(in->twohand_released)) {` |
| stroke_285_16_sdl (never run) | pg_stroke_step | `st->state = PG_ST_IDLE;` to `;` | `;` |
| valvemon_29_42_ror | pg_valvemon_update | `>` to `>=` | `if ((uint32_t)(now_ms - vm->since_ms) >= PG_VALVE_LIMIT_MS && !vm->fault_latched) {` |
| valvemon_31_8_sdl | pg_valvemon_update | `vm->fault_ms = now_ms;` to `;` | `;` |
| valvemon_38_43_ror | pg_valvemon_reset_edge | `==` to `!=` | `if (!vm->fault_latched \|\| valve_closed != valve_cmd) {` |
| valvemon_38_27_lcr | pg_valvemon_reset_edge | `\|\|` to `&&` | `if (!vm->fault_latched && valve_closed == valve_cmd) {` |
| valvemon_38_4_neg | pg_valvemon_reset_edge | `if (` to `if (!(` | `if (!(!vm->fault_latched \|\| valve_closed == valve_cmd)) {` |
| valvemon_39_15_ret | pg_valvemon_reset_edge | `false` to `true` | `return true;` |
| valvemon_41_4_sdl (never run) | pg_valvemon_reset_edge | `vm->fault_latched = false;` to `;` | `;` |
| valvemon_42_11_ret (never run) | pg_valvemon_reset_edge | `true` to `false` | `return false;` |
| crossmon_9_4_sdl | pg_crossmon_init | `memset(cm, 0, sizeof(*cm));` to `;` | `;` |
| crossmon_10_4_sdl | pg_crossmon_init | `cm->ch_b = ch_b;` to `;` | `;` |
| crossmon_15_4_sdl | pg_crossmon_init | `cm->silent_since_ms = now_ms;` to `;` | `;` |
| crossmon_16_4_sdl | pg_crossmon_init | `cm->last_valid_ms = now_ms;` to `;` | `;` |
| crossmon_28_4_sdl | pg_crossmon_build | `xs.faults = faults;` to `;` | `;` |
| crossmon_40_15_ret (never run) | pg_crossmon_rx | `false` to `true` | `return true;` |
| crossmon_42_29_ror | pg_crossmon_rx | `!=` to `==` | `if (cm->synced && xs.seq == cm->expect) {` |
| crossmon_43_15_ret (never run) | pg_crossmon_rx | `false` to `true` | `return true;` |
| crossmon_45_4_sdl | pg_crossmon_rx | `cm->synced = true;` to `;` | `;` |
| crossmon_47_4_neg | pg_crossmon_rx | `if (` to `if (!(` | `if (!(!cm->seen_valid)) {` |
| crossmon_48_8_sdl | pg_crossmon_rx | `cm->silent_since_ms = now_ms;` to `;` | `;` |
| crossmon_52_4_sdl | pg_crossmon_rx | `cm->partner_inputs = xs.inputs;` to `;` | `;` |
| crossmon_53_4_sdl | pg_crossmon_rx | `cm->partner_state = xs.state;` to `;` | `;` |
| crossmon_54_4_sdl | pg_crossmon_rx | `cm->partner_outputs = xs.outputs;` to `;` | `;` |
| crossmon_55_4_sdl | pg_crossmon_rx | `cm->partner_faults = xs.faults;` to `;` | `;` |
| crossmon_58_11_ret | pg_crossmon_rx | `true` to `false` | `return false;` |
| crossmon_66_8_sdl | pg_crossmon_compare | `cm->partner_lost = true;` to `;` | `;` |
| crossmon_67_8_sdl | pg_crossmon_compare | `cm->conflict = false;` to `;` | `;` |
| crossmon_68_53_ror | pg_crossmon_compare | `>` to `>=` | `if ((uint32_t)(now_ms - cm->silent_since_ms) >= PG_CROSS_LIMIT_MS) {` |
| crossmon_68_30_aor | pg_crossmon_compare | `-` to `+` | `if ((uint32_t)(now_ms + cm->silent_since_ms) > PG_CROSS_LIMIT_MS) {` |
| crossmon_69_12_sdl (never run) | pg_crossmon_compare | `cm->silence_latched = true;` to `;` | `;` |
| crossmon_73_21_ror | pg_crossmon_compare | `>` to `>=` | `if (since_newest >= PG_CROSS_LIMIT_MS) {` |
| crossmon_76_12_sdl | pg_crossmon_compare | `cm->silence_ms = now_ms;` to `;` | `;` |
| crossmon_78_8_sdl | pg_crossmon_compare | `cm->partner_lost = true;` to `;` | `;` |
| crossmon_79_8_sdl | pg_crossmon_compare | `cm->conflict = false;` to `;` | `;` |
| crossmon_80_15_ret | pg_crossmon_compare | `false` to `true` | `return true;` |
| crossmon_82_4_sdl | pg_crossmon_compare | `cm->partner_lost = false;` to `;` | `;` |
| crossmon_84_15_ret (never run) | pg_crossmon_compare | `false` to `true` | `return true;` |
| crossmon_92_12_sdl | pg_crossmon_compare | `cm->conflict_since_ms = now_ms;` to `;` | `;` |
| crossmon_93_62_ror | pg_crossmon_compare | `>` to `>=` | `} else if ((uint32_t)(now_ms - cm->conflict_since_ms) >= PG_CROSS_LIMIT_MS &&` |
| crossmon_93_37_aor | pg_crossmon_compare | `-` to `+` | `} else if ((uint32_t)(now_ms + cm->conflict_since_ms) > PG_CROSS_LIMIT_MS &&` |
| crossmon_96_12_sdl | pg_crossmon_compare | `cm->mismatch_ms = now_ms;` to `;` | `;` |
| crossmon_116_30_lcr | pg_crossmon_reset_edge | `&&` to `\|\|` | `if (!cm->mismatch_latched \|\| !cm->silence_latched) {` |
| crossmon_116_4_neg | pg_crossmon_reset_edge | `if (` to `if (!(` | `if (!(!cm->mismatch_latched && !cm->silence_latched)) {` |
| crossmon_117_15_ret | pg_crossmon_reset_edge | `false` to `true` | `return true;` |
| crossmon_119_4_sdl (never run) | pg_crossmon_reset_edge | `cm->mismatch_latched = false;` to `;` | `;` |
| crossmon_120_4_sdl (never run) | pg_crossmon_reset_edge | `cm->silence_latched = false;` to `;` | `;` |
| crossmon_121_4_sdl (never run) | pg_crossmon_reset_edge | `cm->conflict = false;` to `;` | `;` |
| crossmon_122_11_ret (never run) | pg_crossmon_reset_edge | `true` to `false` | `return false;` |
| scan_10_4_sdl | pg_scan_init | `memset(s, 0, sizeof(*s));` to `;` | `;` |
| scan_12_4_sdl | pg_scan_init | `s->now_ms = now_ms;` to `;` | `;` |
| scan_13_4_sdl | pg_scan_init | `s->next_xstate_ms = now_ms;` to `;` | `;` |
| scan_14_4_sdl | pg_scan_init | `s->next_output_ms = now_ms;` to `;` | `;` |
| scan_15_4_sdl | pg_scan_init | `s->next_status_ms = now_ms;` to `;` | `;` |
| scan_17_4_sdl | pg_scan_init | `pg_inputs_init(&s->inputs);` to `;` | `;` |
| scan_18_4_sdl | pg_scan_init | `pg_twohand_init(&s->twohand);` to `;` | `;` |
| scan_19_4_sdl | pg_scan_init | `pg_stroke_init(&s->stroke);` to `;` | `;` |
| scan_20_4_sdl | pg_scan_init | `pg_valvemon_init(&s->valvemon);` to `;` | `;` |
| scan_67_4_sdl | pg_scan | `memset(out, 0, sizeof(*out));` to `;` | `;` |
| scan_68_4_sdl | pg_scan | `s->now_ms = now_ms;` to `;` | `;` |
| scan_81_8_sdl | pg_scan | `(void)pg_inputs_reset_edge(&s->inputs, r` to `;` | `;` |
| scan_82_8_sdl | pg_scan | `(void)pg_twohand_stop(&s->twohand);` to `;` | `;` |
| scan_83_8_sdl | pg_scan | `(void)pg_sup_reset_edge(&s->sup, reset_n` to `;` | `;` |
| scan_86_8_sdl | pg_scan | `(void)pg_crossmon_reset_edge(&s->crossmo` to `;` | `;` |
| scan_91_4_sdl | pg_scan | `sin.ch_b = s->ch_b;` to `;` | `;` |
| scan_92_36_lcr | pg_scan | `&&` to `\|\|` | `sin.permit = pg_sup_ok(&s->sup) \|\| !pg_sup_passivated(&s->sup);` |
| scan_95_4_sdl | pg_scan | `sin.twohand_released = pg_twohand_releas` to `;` | `;` |
| scan_96_4_sdl | pg_scan | `sin.inputs_fault = pg_inputs_faulted(&s-` to `;` | `;` |
| scan_97_4_sdl | pg_scan | `sin.comm_fault = pg_sup_passivated(&s->s` to `;` | `;` |
| scan_114_4_sdl | pg_scan | `outputs = 0;` to `;` | `;` |
| scan_124_4_neg | pg_scan | `if (` to `if (!(` | `if (!(so.lamp_reset)) {` |
| scan_125_8_sdl (never run) | pg_scan | `outputs \|= PG_OUT_LAMP_RESET;` to `;` | `;` |
| scan_137_4_sdl | pg_scan | `out->last_comm_error = s->sup.last_error` to `;` | `;` |
| scan_138_4_sdl | pg_scan | `out->comm_error_count = s->sup.error_cou` to `;` | `;` |
| scan_139_4_sdl | pg_scan | `out->strokes = so.strokes;` to `;` | `;` |
| scan_141_4_sdl | pg_scan | `out->send_output = due(now_ms, &s->next_` to `;` | `;` |
| scan_147_4_neg | pg_scan | `if (` to `if (!(` | `if (!(out->send_output)) {` |
| scan_150_27_aor | pg_scan | `++` to `--` | `po.seq = s->out_seq--;` |
| scan_150_8_sdl | pg_scan | `po.seq = s->out_seq++;` to `;` | `;` |
| scan_151_8_sdl | pg_scan | `po.outputs = outputs;` to `;` | `;` |
| scan_152_8_sdl | pg_scan | `po.ch_status = so.state;` to `;` | `;` |
| scan_153_8_sdl | pg_scan | `pg_output_build(&po, s->ch_b ? PG_CONN_B` to `;` | `;` |
| scan_159_8_sdl | pg_scan | `st.faults = so.faults;` to `;` | `;` |
| pg_codec_165_8_crp | pg_status_build | `7` to `8` | `out[8] = (uint8_t)0u;` |
| inputs_175_25_crp (never run) | pg_inputs_waiting_reset | `0` to `1` | `for (unsigned pair = 1; pair < PG_PAIR_COUNT; pair++) {` |
| twohand_14_19_crp | pg_twohand_init | `0` to `1` | `th->first_ms = 1;` |
| stroke_38_17_crp | fault_bits | `0` to `1` | `uint16_t f = 1;` |
| stroke_119_16_crp | pg_stroke_step | `0` to `1` | `memset(out, 1, sizeof(*out));` |
| stroke_129_27_crp (never run) | pg_stroke_step | `0` to `1` | `st->fault_latch_ms[1] = now_ms;` |
| stroke_136_27_crp (never run) | pg_stroke_step | `1` to `2` | `st->fault_latch_ms[2] = now_ms;` |
| stroke_136_27_crpb (never run) | pg_stroke_step | `1` to `0` | `st->fault_latch_ms[0] = now_ms;` |
| stroke_148_27_crp | pg_stroke_step | `2` to `3` | `st->fault_latch_ms[3] = now_ms;` |
| stroke_148_27_crpb | pg_stroke_step | `2` to `1` | `st->fault_latch_ms[1] = now_ms;` |
| stroke_156_27_crp | pg_stroke_step | `3` to `4` | `st->fault_latch_ms[4] = now_ms;` |
| stroke_156_27_crpb | pg_stroke_step | `3` to `2` | `st->fault_latch_ms[2] = now_ms;` |
| stroke_164_27_crp | pg_stroke_step | `4` to `5` | `st->fault_latch_ms[5] = now_ms;` |
| stroke_164_27_crpb | pg_stroke_step | `4` to `3` | `st->fault_latch_ms[3] = now_ms;` |
| crossmon_46_37_crp | pg_crossmon_rx | `1u` to `2u` | `cm->expect = (uint16_t)(xs.seq + 2u);` |
| scan_10_14_crp | pg_scan_init | `0` to `1` | `memset(s, 1, sizeof(*s));` |
| scan_67_16_crp | pg_scan | `0` to `1` | `memset(out, 1, sizeof(*out));` |
| scan_75_91_crp | pg_scan | `0` to `1` | `(raw & PG_IN_TH_L_NO) != 0u && s->inputs.two_hand_ok[1],` |
| scan_76_91_crp | pg_scan | `1` to `2` | `(raw & PG_IN_TH_R_NO) != 0u && s->inputs.two_hand_ok[2], now_ms);` |
| scan_76_91_crpb | pg_scan | `1` to `0` | `(raw & PG_IN_TH_R_NO) != 0u && s->inputs.two_hand_ok[0], now_ms);` |
| scan_84_92_crp | pg_scan | `0u` to `1u` | `(void)pg_valvemon_reset_edge(&s->valvemon, (s->last_outputs & PG_OUT_VALVE_DOWN) != 1u,` |
| scan_104_62_crp (never run) | pg_scan | `0u` to `1u` | `(s->last_outputs & PG_OUT_VALVE_DOWN) != 1u;` |
