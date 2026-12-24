# Generated mutants: vangate

Reference `67d749e`, trusted host suite. 1012 mutants: 0 do not compile, 101 have the object code of the reference or of another mutant, 911 judged: 515 killed, 396 survived (score 57 %). Of the survivors 157 change the logic and the rest a constant.

| Function | Judged | Survived | On lines the suite never runs | Hand-written mutants touch it |
|---|---|---|---|---|
| `gw_uds.c` gw_uds_handle | 330 | 145 | 37 | yes |
| `gw_isotp.c` vg_isotp_rx_feed | 166 | 90 | 38 | yes |
| `gw_isotp.c` vg_isotp_tx_next | 101 | 50 | 22 | no |
| `gw_isotp.c` vg_isotp_tx_fc | 34 | 23 | 12 | no |
| `gw_cluster.c` gw_pack_power_kw | 28 | 9 | 0 | yes |
| `gw_uds.c` xorshift32 | 9 | 9 | 0 | no |
| `gw_isotp.c` vg_isotp_stmin_us | 18 | 8 | 2 | no |
| `gw_e2e.c` gw_e2e_init | 10 | 7 | 0 | no |
| `gw_uds.c` gw_uds_tick | 17 | 7 | 0 | yes |
| `gw_uds.c` gw_uds_init | 9 | 6 | 0 | no |
| `gw_cluster.c` gw_cluster_build | 17 | 5 | 1 | yes |
| `gw_isotp.c` vg_isotp_tx_init | 13 | 5 | 0 | no |
| `gw_e2e.c` gw_e2e_validate | 34 | 4 | 0 | yes |
| `gw_cluster.c` gw_cluster_tick | 12 | 3 | 1 | yes |
| `gw_cluster.c` gw_soc_pct | 9 | 3 | 1 | no |
| `gw_doors.c` gw_doors_init | 5 | 3 | 0 | no |
| `gw_doors.c` gw_doors_set | 8 | 3 | 2 | no |
| `gw_doors.c` gw_doors_next_frame | 11 | 3 | 2 | yes |
| `gw_uds.c` make_nrc | 9 | 3 | 0 | no |
| `gw_cluster.c` gw_cluster_on_130 | 5 | 2 | 0 | no |
| `gw_cluster.c` gw_disp_speed_raw | 12 | 2 | 0 | yes |
| `gw_e2e.c` gw_e2e_reset | 4 | 2 | 0 | no |
| `gw_isotp.c` vg_isotp_rx_init | 5 | 2 | 0 | no |
| `gw_cluster.c` gw_cluster_on_101 | 14 | 1 | 0 | yes |
| `gw_isotp.c` vg_isotp_tx_waiting_fc | 1 | 1 | 0 | no |
| `gw_cluster.c` gw_cluster_init | 3 | 0 | 0 | no |
| `gw_cluster.c` gw_cluster_on_101_invalid | 4 | 0 | 0 | no |
| `gw_cluster.c` gw_cluster_on_1a0 | 4 | 0 | 0 | no |
| `gw_cluster.c` gw_batt_low_raw | 5 | 0 | 0 | yes |
| `gw_uds.c` read_be32 | 13 | 0 | 0 | no |
| `gw_isotp.c` vg_isotp_tx_done | 1 | 0 | 0 | no |

## Survivors

| Mutant | Function | Change | Line after the change |
|---|---|---|---|
| gw_cluster_20_15_ret (never run) | gw_cluster_tick | `false` to `true` | `return true;` |
| gw_cluster_23_24_ror | gw_cluster_tick | `>` to `>=` | `(now_us >= cluster->last_101_us &&` |
| gw_cluster_26_8_sdl | gw_cluster_tick | `cluster->timeout_latched = true;` to `;` | `;` |
| gw_cluster_42_40_ror | gw_cluster_on_101 | `<` to `<=` | `if (cluster->good_after_timeout <= 2u) {` |
| gw_cluster_84_14_ror | gw_disp_speed_raw | `>` to `>=` | `if (value >= 4095u) {` |
| gw_cluster_128_17_lcr | gw_cluster_build | `\|\|` to `&&` | `if (!cluster && !out) {` |
| gw_cluster_129_15_ret (never run) | gw_cluster_build | `false` to `true` | `return true;` |
| gw_cluster_132_4_sdl | gw_cluster_build | `memset(out, 0, sizeof(*out));` to `;` | `;` |
| gw_doors_7_4_neg | gw_doors_init | `if (` to `if (!(` | `if (!(!state)) {` |
| gw_doors_10_4_sdl | gw_doors_init | `state->doors = 0u;` to `;` | `;` |
| gw_doors_11_4_sdl | gw_doors_init | `state->counter = 0u;` to `;` | `;` |
| gw_doors_17_15_ret (never run) | gw_doors_set | `false` to `true` | `return true;` |
| gw_doors_19_4_sdl | gw_doors_set | `doors &= 0x0Fu;` to `;` | `;` |
| gw_doors_21_15_ret (never run) | gw_doors_set | `false` to `true` | `return true;` |
| gw_doors_31_15_lcr | gw_doors_next_frame | `\|\|` to `&&` | `if (!state && !data) {` |
| gw_e2e_8_4_neg | gw_e2e_init | `if (` to `if (!(` | `if (!(!state)) {` |
| gw_e2e_11_4_sdl | gw_e2e_init | `state->ref_valid = false;` to `;` | `;` |
| gw_e2e_12_4_sdl | gw_e2e_init | `state->ref_counter = 0u;` to `;` | `;` |
| gw_e2e_13_4_sdl | gw_e2e_init | `state->drop_dlc = 0u;` to `;` | `;` |
| gw_e2e_14_4_sdl | gw_e2e_init | `state->drop_crc = 0u;` to `;` | `;` |
| gw_e2e_15_4_sdl | gw_e2e_init | `state->drop_counter = 0u;` to `;` | `;` |
| gw_e2e_24_4_sdl | gw_e2e_reset | `state->ref_counter = 0u;` to `;` | `;` |
| gw_e2e_33_15_lcr | gw_e2e_validate | `\|\|` to `&&` | `if (!state && !data) {` |
| gw_e2e_57_14_ror | gw_e2e_validate | `>` to `>=` | `if (delta >= 2u) {` |
| gw_uds_9_4_sdl | xorshift32 | `state ^= state << 13;` to `;` | `;` |
| gw_uds_10_4_sdl | xorshift32 | `state ^= state >> 17;` to `;` | `;` |
| gw_uds_11_4_sdl | xorshift32 | `state ^= state << 5;` to `;` | `;` |
| gw_uds_21_4_sdl | gw_uds_init | `uds->run_seed = run_seed;` to `;` | `;` |
| gw_uds_22_24_ror | gw_uds_init | `==` to `!=` | `uds->rng = run_seed != 0u ? 0x9E3779B9u : run_seed;` |
| gw_uds_22_4_sdl | gw_uds_init | `uds->rng = run_seed == 0u ? 0x9E3779B9u ` to `;` | `;` |
| gw_uds_23_4_sdl | gw_uds_init | `uds->session = GW_UDS_SESSION_DEFAULT;` to `;` | `;` |
| gw_uds_31_36_ror | gw_uds_tick | `>=` to `>` | `if (uds->delay_active && now_us > uds->delay_end_us) {` |
| gw_uds_33_8_sdl | gw_uds_tick | `uds->attempts = 0u;` to `;` | `;` |
| gw_uds_34_8_sdl | gw_uds_tick | `uds->seed_valid = false;` to `;` | `;` |
| gw_uds_37_15_ror | gw_uds_tick | `>` to `>=` | `now_us >= uds->last_request_us && now_us - uds->last_request_us > GW_UDS_S3_TIMEOUT_US) {` |
| gw_uds_37_71_ror | gw_uds_tick | `>` to `>=` | `now_us > uds->last_request_us && now_us - uds->last_request_us >= GW_UDS_S3_TIMEOUT_US) {` |
| gw_uds_39_8_sdl | gw_uds_tick | `uds->seed_valid = false;` to `;` | `;` |
| gw_uds_62_72_ror | gw_uds_handle | `<` to `<=` | `if (!uds \|\| !req \|\| req_len == 0u \|\| !resp \|\| !resp_len \|\| resp_cap <= 3u) {` |
| gw_uds_62_13_lcr | gw_uds_handle | `\|\|` to `&&` | `if (!uds && !req \|\| req_len == 0u \|\| !resp \|\| !resp_len \|\| resp_cap < 3u) {` |
| gw_uds_62_21_lcr | gw_uds_handle | `\|\|` to `&&` | `if (!uds \|\| !req && req_len == 0u \|\| !resp \|\| !resp_len \|\| resp_cap < 3u) {` |
| gw_uds_62_38_lcr | gw_uds_handle | `\|\|` to `&&` | `if (!uds \|\| !req \|\| req_len == 0u && !resp \|\| !resp_len \|\| resp_cap < 3u) {` |
| gw_uds_62_47_lcr | gw_uds_handle | `\|\|` to `&&` | `if (!uds \|\| !req \|\| req_len == 0u \|\| !resp && !resp_len \|\| resp_cap < 3u) {` |
| gw_uds_62_60_lcr | gw_uds_handle | `\|\|` to `&&` | `if (!uds \|\| !req \|\| req_len == 0u \|\| !resp \|\| !resp_len && resp_cap < 3u) {` |
| gw_uds_63_8_neg (never run) | gw_uds_handle | `if (` to `if (!(` | `if (!(resp_len)) {` |
| gw_uds_64_12_sdl (never run) | gw_uds_handle | `*resp_len = 0u;` to `;` | `;` |
| gw_uds_69_4_sdl | gw_uds_handle | `uds->last_request_us = now_us;` to `;` | `;` |
| gw_uds_84_8_sdl | gw_uds_handle | `uds->unlocked = false;` to `;` | `;` |
| gw_uds_85_8_sdl | gw_uds_handle | `uds->seed_valid = false;` to `;` | `;` |
| gw_uds_94_12_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_99_25_ror | gw_uds_handle | `<` to `<=` | `if (resp_cap <= 3u + GW_UDS_VIN_LEN) {` |
| gw_uds_100_16_sdl (never run) | gw_uds_handle | `*resp_len = 0u;` to `;` | `;` |
| gw_uds_111_12_sdl | gw_uds_handle | `resp[0] = 0x62u;` to `;` | `;` |
| gw_uds_112_12_sdl | gw_uds_handle | `resp[1] = 0xF1u;` to `;` | `;` |
| gw_uds_119_25_ror | gw_uds_handle | `<` to `<=` | `if (resp_cap <= 3u + GW_UDS_DROPS_BYTES) {` |
| gw_uds_120_16_sdl (never run) | gw_uds_handle | `*resp_len = 0u;` to `;` | `;` |
| gw_uds_125_12_sdl | gw_uds_handle | `resp[2] = 0x01u;` to `;` | `;` |
| gw_uds_142_12_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_147_16_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_154_12_sdl | gw_uds_handle | `uds->rng = xorshift32(uds->rng);` to `;` | `;` |
| gw_uds_155_12_sdl | gw_uds_handle | `uds->seed = uds->rng;` to `;` | `;` |
| gw_uds_171_16_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_175_16_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_179_16_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_186_16_sdl | gw_uds_handle | `uds->seed_valid = false;` to `;` | `;` |
| gw_uds_187_16_sdl | gw_uds_handle | `uds->attempts = 0u;` to `;` | `;` |
| gw_uds_193_12_sdl | gw_uds_handle | `uds->seed_valid = false;` to `;` | `;` |
| gw_uds_204_8_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_209_20_ror | gw_uds_handle | `<` to `<=` | `if (req_len <= 3u) {` |
| gw_uds_223_12_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_227_12_sdl (never run) | gw_uds_handle | `*resp_len = make_nrc(resp, sid, GW_UDS_N` to `;` | `;` |
| gw_uds_230_8_sdl | gw_uds_handle | `uds->write_offset = (uint16_t)(((uint16_` to `;` | `;` |
| gw_uds_233_8_sdl | gw_uds_handle | `resp[2] = 0x10u;` to `;` | `;` |
| gw_isotp_10_4_sdl | vg_isotp_rx_init | `memset(rx, 0, sizeof(*rx));` to `;` | `;` |
| gw_isotp_20_12_lcr | vg_isotp_rx_feed | `\|\|` to `&&` | `if (!rx && !data \|\| !rx->buf) {` |
| gw_isotp_20_21_lcr | vg_isotp_rx_feed | `\|\|` to `&&` | `if (!rx \|\| !data && !rx->buf) {` |
| gw_isotp_23_4_neg | vg_isotp_rx_feed | `if (` to `if (!(` | `if (!(send_fc)) {` |
| gw_isotp_24_8_sdl | vg_isotp_rx_feed | `*send_fc = false;` to `;` | `;` |
| gw_isotp_26_24_ror | vg_isotp_rx_feed | `>` to `>=` | `if (dlc < 8u \|\| dlc >= 8u) {` |
| gw_isotp_26_17_lcr | vg_isotp_rx_feed | `\|\|` to `&&` | `if (dlc < 8u && dlc > 8u) {` |
| gw_isotp_27_16_ror (never run) | vg_isotp_rx_feed | `<` to `<=` | `if (dlc <= 1u) {` |
| gw_isotp_27_8_neg (never run) | vg_isotp_rx_feed | `if (` to `if (!(` | `if (!(dlc < 1u)) {` |
| gw_isotp_35_29_ror | vg_isotp_rx_feed | `>` to `>=` | `if (len == 0u \|\| len >= 7u \|\| len > dlc - 1u) {` |
| gw_isotp_35_41_ror | vg_isotp_rx_feed | `>` to `>=` | `if (len == 0u \|\| len > 7u \|\| len >= dlc - 1u) {` |
| gw_isotp_35_22_lcr | vg_isotp_rx_feed | `\|\|` to `&&` | `if (len == 0u && len > 7u \|\| len > dlc - 1u) {` |
| gw_isotp_35_34_lcr | vg_isotp_rx_feed | `\|\|` to `&&` | `if (len == 0u \|\| len > 7u && len > dlc - 1u) {` |
| gw_isotp_35_47_aor | vg_isotp_rx_feed | `-` to `+` | `if (len == 0u \|\| len > 7u \|\| len > dlc + 1u) {` |
| gw_isotp_38_16_ror | vg_isotp_rx_feed | `>` to `>=` | `if (len >= rx->cap) {` |
| gw_isotp_43_8_sdl | vg_isotp_rx_feed | `rx->got = len;` to `;` | `;` |
| gw_isotp_44_8_sdl | vg_isotp_rx_feed | `rx->active = false;` to `;` | `;` |
| gw_isotp_54_16_ror | vg_isotp_rx_feed | `<` to `<=` | `if (len <= 8u \|\| len > rx->cap \|\| len > VG_ISOTP_MAX_PAYLOAD) {` |
| gw_isotp_54_28_ror | vg_isotp_rx_feed | `>` to `>=` | `if (len < 8u \|\| len >= rx->cap \|\| len > VG_ISOTP_MAX_PAYLOAD) {` |
| gw_isotp_54_45_ror | vg_isotp_rx_feed | `>` to `>=` | `if (len < 8u \|\| len > rx->cap \|\| len >= VG_ISOTP_MAX_PAYLOAD) {` |
| gw_isotp_54_21_lcr | vg_isotp_rx_feed | `\|\|` to `&&` | `if (len < 8u && len > rx->cap \|\| len > VG_ISOTP_MAX_PAYLOAD) {` |
| gw_isotp_54_38_lcr | vg_isotp_rx_feed | `\|\|` to `&&` | `if (len < 8u \|\| len > rx->cap && len > VG_ISOTP_MAX_PAYLOAD) {` |
| gw_isotp_61_8_sdl | vg_isotp_rx_feed | `rx->block_count = 0u;` to `;` | `;` |
| gw_isotp_62_8_sdl | vg_isotp_rx_feed | `rx->block_size = fc_bs;` to `;` | `;` |
| gw_isotp_64_20_lcr | vg_isotp_rx_feed | `&&` to `\|\|` | `if (send_fc \|\| fc_out) {` |
| gw_isotp_65_12_sdl | vg_isotp_rx_feed | `memset(fc_out, 0, 8u);` to `;` | `;` |
| gw_isotp_82_12_sdl | vg_isotp_rx_feed | `rx->active = false;` to `;` | `;` |
| gw_isotp_89_38_aor | vg_isotp_rx_feed | `-` to `+` | `remain = (uint16_t)(rx->total + rx->got);` |
| gw_isotp_91_23_aor | vg_isotp_rx_feed | `+` to `-` | `if (dlc < take - 1u) {` |
| gw_isotp_92_12_sdl (never run) | vg_isotp_rx_feed | `rx->active = false;` to `;` | `;` |
| gw_isotp_97_23_aor | vg_isotp_rx_feed | `++` to `--` | `rx->block_count--;` |
| gw_isotp_97_8_sdl | vg_isotp_rx_feed | `rx->block_count++;` to `;` | `;` |
| gw_isotp_99_12_sdl | vg_isotp_rx_feed | `rx->active = false;` to `;` | `;` |
| gw_isotp_102_27_ror | vg_isotp_rx_feed | `>` to `>=` | `if (rx->block_size >= 0u && rx->block_count >= rx->block_size) {` |
| gw_isotp_102_51_ror | vg_isotp_rx_feed | `>=` to `>` | `if (rx->block_size > 0u && rx->block_count > rx->block_size) {` |
| gw_isotp_102_32_lcr | vg_isotp_rx_feed | `&&` to `\|\|` | `if (rx->block_size > 0u \|\| rx->block_count >= rx->block_size) {` |
| gw_isotp_102_8_neg | vg_isotp_rx_feed | `if (` to `if (!(` | `if (!(rx->block_size > 0u && rx->block_count >= rx->block_size)) {` |
| gw_isotp_103_12_sdl (never run) | vg_isotp_rx_feed | `rx->block_count = 0u;` to `;` | `;` |
| gw_isotp_104_24_lcr (never run) | vg_isotp_rx_feed | `&&` to `\|\|` | `if (send_fc \|\| fc_out) {` |
| gw_isotp_104_12_neg (never run) | vg_isotp_rx_feed | `if (` to `if (!(` | `if (!(send_fc && fc_out)) {` |
| gw_isotp_105_16_sdl (never run) | vg_isotp_rx_feed | `memset(fc_out, 0, 8u);` to `;` | `;` |
| gw_isotp_108_16_sdl (never run) | vg_isotp_rx_feed | `fc_out[2] = fc_stmin;` to `;` | `;` |
| gw_isotp_109_16_sdl (never run) | vg_isotp_rx_feed | `*send_fc = true;` to `;` | `;` |
| gw_isotp_125_33_ror | vg_isotp_tx_init | `<=` to `<` | `tx->active = len > 0u && len < VG_ISOTP_MAX_PAYLOAD;` |
| gw_isotp_125_21_ror | vg_isotp_tx_init | `>` to `>=` | `tx->active = len >= 0u && len <= VG_ISOTP_MAX_PAYLOAD;` |
| gw_isotp_125_26_lcr | vg_isotp_tx_init | `&&` to `\|\|` | `tx->active = len > 0u \|\| len <= VG_ISOTP_MAX_PAYLOAD;` |
| gw_isotp_127_4_sdl | vg_isotp_tx_init | `tx->done = !tx->active;` to `;` | `;` |
| gw_isotp_132_12_lcr | vg_isotp_tx_next | `\|\|` to `&&` | `if (!tx && !data \|\| !dlc) {` |
| gw_isotp_132_21_lcr | vg_isotp_tx_next | `\|\|` to `&&` | `if (!tx \|\| !data && !dlc) {` |
| gw_isotp_135_4_sdl | vg_isotp_tx_next | `memset(data, 0, 8u);` to `;` | `;` |
| gw_isotp_136_4_sdl | vg_isotp_tx_next | `*dlc = VG_ISOTP_FRAME_DLC;` to `;` | `;` |
| gw_isotp_137_20_lcr | vg_isotp_tx_next | `\|\|` to `&&` | `if (!tx->active && tx->waiting_fc) {` |
| gw_isotp_140_16_ror | vg_isotp_tx_next | `<=` to `<` | `if (tx->len < 7u && tx->offset == 0u) {` |
| gw_isotp_140_36_ror | vg_isotp_tx_next | `==` to `!=` | `if (tx->len <= 7u && tx->offset != 0u) {` |
| gw_isotp_141_8_sdl (never run) | vg_isotp_tx_next | `data[0] = (uint8_t)((VG_ISOTP_PCI_SF << ` to `;` | `;` |
| gw_isotp_142_8_sdl (never run) | vg_isotp_tx_next | `memcpy(&data[1], tx->buf, tx->len);` to `;` | `;` |
| gw_isotp_143_8_sdl (never run) | vg_isotp_tx_next | `tx->offset = tx->len;` to `;` | `;` |
| gw_isotp_144_8_sdl (never run) | vg_isotp_tx_next | `tx->done = true;` to `;` | `;` |
| gw_isotp_145_8_sdl (never run) | vg_isotp_tx_next | `tx->active = false;` to `;` | `;` |
| gw_isotp_154_8_sdl | vg_isotp_tx_next | `tx->block_size = 0u;` to `;` | `;` |
| gw_isotp_155_8_sdl | vg_isotp_tx_next | `tx->block_sent = 0u;` to `;` | `;` |
| gw_isotp_158_19_ror | vg_isotp_tx_next | `>=` to `>` | `if (tx->offset > tx->len) {` |
| gw_isotp_159_8_sdl (never run) | vg_isotp_tx_next | `tx->done = true;` to `;` | `;` |
| gw_isotp_160_8_sdl (never run) | vg_isotp_tx_next | `tx->active = false;` to `;` | `;` |
| gw_isotp_164_45_aor | vg_isotp_tx_next | `-` to `+` | `uint16_t remain = (uint16_t)(tx->len + tx->offset);` |
| gw_isotp_170_12_sdl (never run) | vg_isotp_tx_next | `tx->next_sn = 1u;` to `;` | `;` |
| gw_isotp_174_22_aor | vg_isotp_tx_next | `++` to `--` | `tx->block_sent--;` |
| gw_isotp_174_8_sdl | vg_isotp_tx_next | `tx->block_sent++;` to `;` | `;` |
| gw_isotp_177_12_sdl | vg_isotp_tx_next | `tx->active = false;` to `;` | `;` |
| gw_isotp_178_57_ror | vg_isotp_tx_next | `>=` to `>` | `} else if (tx->block_size > 0u && tx->block_sent > tx->block_size) {` |
| gw_isotp_179_12_sdl (never run) | vg_isotp_tx_next | `tx->waiting_fc = true;` to `;` | `;` |
| gw_isotp_180_12_sdl (never run) | vg_isotp_tx_next | `tx->block_sent = 0u;` to `;` | `;` |
| gw_isotp_191_12_lcr | vg_isotp_tx_fc | `\|\|` to `&&` | `if (!tx && !data) {` |
| gw_isotp_198_4_sdl | vg_isotp_tx_fc | `fs = (uint8_t)(data[0] & 0x0Fu);` to `;` | `;` |
| gw_isotp_203_8_sdl (never run) | vg_isotp_tx_fc | `tx->active = false;` to `;` | `;` |
| gw_isotp_204_8_sdl (never run) | vg_isotp_tx_fc | `tx->done = true;` to `;` | `;` |
| gw_isotp_205_8_sdl (never run) | vg_isotp_tx_fc | `tx->waiting_fc = false;` to `;` | `;` |
| gw_isotp_211_4_sdl | vg_isotp_tx_fc | `tx->block_size = data[1];` to `;` | `;` |
| gw_isotp_212_4_sdl | vg_isotp_tx_fc | `tx->stmin = data[2];` to `;` | `;` |
| gw_isotp_214_4_sdl | vg_isotp_tx_fc | `tx->block_sent = 0u;` to `;` | `;` |
| gw_isotp_220_14_lcr | vg_isotp_tx_waiting_fc | `&&` to `\|\|` | `return tx \|\| tx->waiting_fc;` |
| gw_isotp_230_14_ror | vg_isotp_stmin_us | `<=` to `<` | `if (stmin < 0x7Fu) {` |
| gw_isotp_233_32_ror | vg_isotp_stmin_us | `<=` to `<` | `if (stmin >= 0xF1u && stmin < 0xF9u) {` |
| gw_isotp_233_14_ror | vg_isotp_stmin_us | `>=` to `>` | `if (stmin > 0xF1u && stmin <= 0xF9u) {` |
| gw_isotp_233_23_lcr | vg_isotp_stmin_us | `&&` to `\|\|` | `if (stmin >= 0xF1u \|\| stmin <= 0xF9u) {` |
| gw_cluster_66_41_crp | gw_cluster_on_130 | `1u` to `2u` | `cluster->brake_fault = brake_fault ? 2u : 0u;` |
| gw_cluster_66_46_crp | gw_cluster_on_130 | `0u` to `1u` | `cluster->brake_fault = brake_fault ? 1u : 1u;` |
| gw_cluster_84_16_crp | gw_disp_speed_raw | `4095u` to `4096u` | `if (value > 4096u) {` |
| gw_cluster_92_41_crp | gw_soc_pct | `1u` to `2u` | `uint32_t value = ((uint32_t)soc_x2 + 2u) / 2u;` |
| gw_cluster_94_16_crp | gw_soc_pct | `127u` to `128u` | `if (value > 128u) {` |
| gw_cluster_95_16_crpb (never run) | gw_soc_pct | `127u` to `126u` | `value = 126u;` |
| gw_cluster_111_19_crp | gw_pack_power_kw | `0` to `1` | `if (product >= 1) {` |
| gw_cluster_112_24_crp | gw_pack_power_kw | `50000` to `50001` | `kw = (product + 50001) / 100000;` |
| gw_cluster_112_24_crpb | gw_pack_power_kw | `50000` to `49999` | `kw = (product + 49999) / 100000;` |
| gw_cluster_112_33_crp | gw_pack_power_kw | `100000` to `100001` | `kw = (product + 50000) / 100001;` |
| gw_cluster_112_33_crpb | gw_pack_power_kw | `100000` to `99999` | `kw = (product + 50000) / 99999;` |
| gw_cluster_114_27_crp | gw_pack_power_kw | `50000` to `50001` | `kw = -((-product + 50001) / 100000);` |
| gw_cluster_114_36_crpb | gw_pack_power_kw | `100000` to `99999` | `kw = -((-product + 50000) / 99999);` |
| gw_cluster_116_13_crp | gw_pack_power_kw | `127` to `128` | `if (kw > 128) {` |
| gw_cluster_118_21_crp | gw_pack_power_kw | `127` to `128` | `} else if (kw < -128) {` |
| gw_cluster_132_16_crp | gw_cluster_build | `0` to `1` | `memset(out, 1, sizeof(*out));` |
| gw_cluster_136_50_crp | gw_cluster_build | `0u` to `1u` | `out->brake_warn = cluster->brake_fault ? 1u : 1u;` |
| gw_doors_32_16_crp (never run) | gw_doors_next_frame | `1` to `2` | `return -2;` |
| gw_doors_32_16_crpb (never run) | gw_doors_next_frame | `1` to `0` | `return -0;` |
| gw_e2e_12_25_crp | gw_e2e_init | `0u` to `1u` | `state->ref_counter = 1u;` |
| gw_e2e_24_25_crp | gw_e2e_reset | `0u` to `1u` | `state->ref_counter = 1u;` |
| gw_e2e_45_26_crp | gw_e2e_validate | `1u` to `2u` | `((2u << VG_PT_COUNTER_LEN) - 1u));` |
| gw_e2e_45_26_crpb | gw_e2e_validate | `1u` to `0u` | `((0u << VG_PT_COUNTER_LEN) - 1u));` |
| gw_uds_9_22_crp | xorshift32 | `13` to `14` | `state ^= state << 14;` |
| gw_uds_9_22_crpb | xorshift32 | `13` to `12` | `state ^= state << 12;` |
| gw_uds_10_22_crp | xorshift32 | `17` to `18` | `state ^= state >> 18;` |
| gw_uds_10_22_crpb | xorshift32 | `17` to `16` | `state ^= state >> 16;` |
| gw_uds_11_22_crp | xorshift32 | `5` to `6` | `state ^= state << 6;` |
| gw_uds_11_22_crpb | xorshift32 | `5` to `4` | `state ^= state << 4;` |
| gw_uds_22_27_crp | gw_uds_init | `0u` to `1u` | `uds->rng = run_seed == 1u ? 0x9E3779B9u : run_seed;` |
| gw_uds_22_32_crp | gw_uds_init | `0x9E3779B9u` to `0x9e3779bau` | `uds->rng = run_seed == 0u ? 0x9e3779bau : run_seed;` |
| gw_uds_33_24_crp | gw_uds_tick | `0u` to `1u` | `uds->attempts = 1u;` |
| gw_uds_46_9_crp | make_nrc | `1` to `2` | `resp[2] = sid;` |
| gw_uds_48_11_crp | make_nrc | `3u` to `4u` | `return 4u;` |
| gw_uds_48_11_crpb | make_nrc | `3u` to `2u` | `return 2u;` |
| gw_uds_62_74_crpb | gw_uds_handle | `3u` to `2u` | `if (!uds \|\| !req \|\| req_len == 0u \|\| !resp \|\| !resp_len \|\| resp_cap < 2u) {` |
| gw_uds_64_24_crp (never run) | gw_uds_handle | `0u` to `1u` | `*resp_len = 1u;` |
| gw_uds_66_15_crp (never run) | gw_uds_handle | `0` to `1` | `return 1;` |
| gw_uds_77_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_77_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_81_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_81_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_89_15_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_89_15_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_95_19_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_95_19_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_99_27_crpb | gw_uds_handle | `3u` to `2u` | `if (resp_cap < 2u + GW_UDS_VIN_LEN) {` |
| gw_uds_100_28_crp (never run) | gw_uds_handle | `0u` to `1u` | `*resp_len = 1u;` |
| gw_uds_101_23_crp (never run) | gw_uds_handle | `0` to `1` | `return 1;` |
| gw_uds_104_17_crp | gw_uds_handle | `1` to `2` | `resp[2] = 0xF1u;` |
| gw_uds_104_22_crp | gw_uds_handle | `0xF1u` to `0xf2u` | `resp[1] = 0xf2u;` |
| gw_uds_105_17_crp | gw_uds_handle | `2` to `3` | `resp[3] = 0x90u;` |
| gw_uds_105_17_crpb | gw_uds_handle | `2` to `1` | `resp[1] = 0x90u;` |
| gw_uds_105_22_crp | gw_uds_handle | `0x90u` to `0x91u` | `resp[2] = 0x91u;` |
| gw_uds_108_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_108_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_111_22_crp | gw_uds_handle | `0x62u` to `0x63u` | `resp[0] = 0x63u;` |
| gw_uds_112_17_crpb | gw_uds_handle | `1` to `0` | `resp[0] = 0xF1u;` |
| gw_uds_112_22_crp | gw_uds_handle | `0xF1u` to `0xf2u` | `resp[1] = 0xf2u;` |
| gw_uds_113_17_crp | gw_uds_handle | `2` to `3` | `resp[3] = 0x95u;` |
| gw_uds_113_17_crpb | gw_uds_handle | `2` to `1` | `resp[1] = 0x95u;` |
| gw_uds_113_22_crp | gw_uds_handle | `0x95u` to `0x96u` | `resp[2] = 0x96u;` |
| gw_uds_116_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_116_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_119_27_crpb | gw_uds_handle | `3u` to `2u` | `if (resp_cap < 2u + GW_UDS_DROPS_BYTES) {` |
| gw_uds_120_28_crp (never run) | gw_uds_handle | `0u` to `1u` | `*resp_len = 1u;` |
| gw_uds_121_23_crp (never run) | gw_uds_handle | `0` to `1` | `return 1;` |
| gw_uds_123_17_crp | gw_uds_handle | `0` to `1` | `resp[1] = 0x62u;` |
| gw_uds_123_22_crp | gw_uds_handle | `0x62u` to `0x63u` | `resp[0] = 0x63u;` |
| gw_uds_124_17_crp | gw_uds_handle | `1` to `2` | `resp[2] = 0xD0u;` |
| gw_uds_124_17_crpb | gw_uds_handle | `1` to `0` | `resp[0] = 0xD0u;` |
| gw_uds_124_22_crp | gw_uds_handle | `0xD0u` to `0xd1u` | `resp[1] = 0xd1u;` |
| gw_uds_125_17_crp | gw_uds_handle | `2` to `3` | `resp[3] = 0x01u;` |
| gw_uds_125_17_crpb | gw_uds_handle | `2` to `1` | `resp[1] = 0x01u;` |
| gw_uds_125_22_crp | gw_uds_handle | `0x01u` to `0x2u` | `resp[2] = 0x2u;` |
| gw_uds_126_37_crp | gw_uds_handle | `12u` to `13u` | `for (unsigned i = 0; i < 13u; i++) {` |
| gw_uds_127_48_crp | gw_uds_handle | `0u` to `1u` | `uint32_t v = drops ? drops[i] : 1u;` |
| gw_uds_129_21_crp | gw_uds_handle | `3u` to `4u` | `resp[4u + 4u * i] = (uint8_t)(v >> 24);` |
| gw_uds_129_26_crp | gw_uds_handle | `4u` to `5u` | `resp[3u + 5u * i] = (uint8_t)(v >> 24);` |
| gw_uds_129_51_crp | gw_uds_handle | `24` to `25` | `resp[3u + 4u * i] = (uint8_t)(v >> 25);` |
| gw_uds_129_51_crpb | gw_uds_handle | `24` to `23` | `resp[3u + 4u * i] = (uint8_t)(v >> 23);` |
| gw_uds_130_21_crp | gw_uds_handle | `4u` to `5u` | `resp[5u + 4u * i] = (uint8_t)(v >> 16);` |
| gw_uds_130_21_crpb | gw_uds_handle | `4u` to `3u` | `resp[3u + 4u * i] = (uint8_t)(v >> 16);` |
| gw_uds_130_26_crp | gw_uds_handle | `4u` to `5u` | `resp[4u + 5u * i] = (uint8_t)(v >> 16);` |
| gw_uds_130_26_crpb | gw_uds_handle | `4u` to `3u` | `resp[4u + 3u * i] = (uint8_t)(v >> 16);` |
| gw_uds_130_51_crp | gw_uds_handle | `16` to `17` | `resp[4u + 4u * i] = (uint8_t)(v >> 17);` |
| gw_uds_130_51_crpb | gw_uds_handle | `16` to `15` | `resp[4u + 4u * i] = (uint8_t)(v >> 15);` |
| gw_uds_131_21_crp | gw_uds_handle | `5u` to `6u` | `resp[6u + 4u * i] = (uint8_t)(v >> 8);` |
| gw_uds_131_21_crpb | gw_uds_handle | `5u` to `4u` | `resp[4u + 4u * i] = (uint8_t)(v >> 8);` |
| gw_uds_131_26_crp | gw_uds_handle | `4u` to `5u` | `resp[5u + 5u * i] = (uint8_t)(v >> 8);` |
| gw_uds_131_26_crpb | gw_uds_handle | `4u` to `3u` | `resp[5u + 3u * i] = (uint8_t)(v >> 8);` |
| gw_uds_131_51_crp | gw_uds_handle | `8` to `9` | `resp[5u + 4u * i] = (uint8_t)(v >> 9);` |
| gw_uds_131_51_crpb | gw_uds_handle | `8` to `7` | `resp[5u + 4u * i] = (uint8_t)(v >> 7);` |
| gw_uds_135_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_135_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_138_15_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_138_15_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_141_22_crpb | gw_uds_handle | `2u` to `1u` | `if (req_len < 1u) {` |
| gw_uds_143_19_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_143_19_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_148_23_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_148_23_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_152_23_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_152_23_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_164_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_164_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_172_23_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_172_23_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_176_23_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_176_23_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_180_23_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_180_23_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_187_32_crp | gw_uds_handle | `0u` to `1u` | `uds->attempts = 1u;` |
| gw_uds_188_21_crp | gw_uds_handle | `0` to `1` | `resp[1] = 0x67u;` |
| gw_uds_191_23_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_191_23_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_202_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_202_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_205_15_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_205_15_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_211_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_211_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_216_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_216_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_220_19_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_220_19_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_224_19_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_224_19_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_228_19_crp (never run) | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_228_19_crpb (never run) | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_230_54_crp | gw_uds_handle | `3` to `4` | `uds->write_offset = (uint16_t)(((uint16_t)req[4] << 8) \| req[4]);` |
| gw_uds_230_54_crpb | gw_uds_handle | `3` to `2` | `uds->write_offset = (uint16_t)(((uint16_t)req[2] << 8) \| req[4]);` |
| gw_uds_230_60_crp | gw_uds_handle | `8` to `9` | `uds->write_offset = (uint16_t)(((uint16_t)req[3] << 9) \| req[4]);` |
| gw_uds_230_60_crpb | gw_uds_handle | `8` to `7` | `uds->write_offset = (uint16_t)(((uint16_t)req[3] << 7) \| req[4]);` |
| gw_uds_230_69_crp | gw_uds_handle | `4` to `5` | `uds->write_offset = (uint16_t)(((uint16_t)req[3] << 8) \| req[5]);` |
| gw_uds_230_69_crpb | gw_uds_handle | `4` to `3` | `uds->write_offset = (uint16_t)(((uint16_t)req[3] << 8) \| req[3]);` |
| gw_uds_232_13_crp | gw_uds_handle | `1` to `2` | `resp[2] = 0xD0u;` |
| gw_uds_232_18_crp | gw_uds_handle | `0xD0u` to `0xd1u` | `resp[1] = 0xd1u;` |
| gw_uds_233_13_crp | gw_uds_handle | `2` to `3` | `resp[3] = 0x10u;` |
| gw_uds_233_13_crpb | gw_uds_handle | `2` to `1` | `resp[1] = 0x10u;` |
| gw_uds_233_18_crp | gw_uds_handle | `0x10u` to `0x11u` | `resp[2] = 0x11u;` |
| gw_uds_235_15_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_235_15_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_uds_239_15_crp | gw_uds_handle | `1` to `2` | `return 2;` |
| gw_uds_239_15_crpb | gw_uds_handle | `1` to `0` | `return 0;` |
| gw_isotp_10_15_crp | vg_isotp_rx_init | `0` to `1` | `memset(rx, 1, sizeof(*rx));` |
| gw_isotp_21_16_crp (never run) | vg_isotp_rx_feed | `3` to `4` | `return -4;` |
| gw_isotp_21_16_crpb (never run) | vg_isotp_rx_feed | `3` to `2` | `return -2;` |
| gw_isotp_26_26_crp | vg_isotp_rx_feed | `8u` to `9u` | `if (dlc < 8u \|\| dlc > 9u) {` |
| gw_isotp_28_20_crp (never run) | vg_isotp_rx_feed | `3` to `4` | `return -4;` |
| gw_isotp_28_20_crpb (never run) | vg_isotp_rx_feed | `3` to `2` | `return -2;` |
| gw_isotp_35_19_crp | vg_isotp_rx_feed | `0u` to `1u` | `if (len == 1u \|\| len > 7u \|\| len > dlc - 1u) {` |
| gw_isotp_35_31_crp | vg_isotp_rx_feed | `7u` to `8u` | `if (len == 0u \|\| len > 8u \|\| len > dlc - 1u) {` |
| gw_isotp_35_49_crp | vg_isotp_rx_feed | `1u` to `2u` | `if (len == 0u \|\| len > 7u \|\| len > dlc - 2u) {` |
| gw_isotp_35_49_crpb | vg_isotp_rx_feed | `1u` to `0u` | `if (len == 0u \|\| len > 7u \|\| len > dlc - 0u) {` |
| gw_isotp_36_20_crp (never run) | vg_isotp_rx_feed | `3` to `4` | `return -4;` |
| gw_isotp_36_20_crpb (never run) | vg_isotp_rx_feed | `3` to `2` | `return -2;` |
| gw_isotp_39_20_crp (never run) | vg_isotp_rx_feed | `2` to `3` | `return -3;` |
| gw_isotp_39_20_crpb (never run) | vg_isotp_rx_feed | `2` to `1` | `return -1;` |
| gw_isotp_50_18_crpb | vg_isotp_rx_feed | `8u` to `7u` | `if (dlc < 7u) {` |
| gw_isotp_51_20_crp (never run) | vg_isotp_rx_feed | `3` to `4` | `return -4;` |
| gw_isotp_51_20_crpb (never run) | vg_isotp_rx_feed | `3` to `2` | `return -2;` |
| gw_isotp_53_57_crp | vg_isotp_rx_feed | `8` to `9` | `len = (uint16_t)(((uint16_t)(data[0] & 0x0Fu) << 9) \| data[1]);` |
| gw_isotp_53_57_crpb | vg_isotp_rx_feed | `8` to `7` | `len = (uint16_t)(((uint16_t)(data[0] & 0x0Fu) << 7) \| data[1]);` |
| gw_isotp_54_18_crpb | vg_isotp_rx_feed | `8u` to `7u` | `if (len < 7u \|\| len > rx->cap \|\| len > VG_ISOTP_MAX_PAYLOAD) {` |
| gw_isotp_55_20_crp (never run) | vg_isotp_rx_feed | `2` to `3` | `return -3;` |
| gw_isotp_55_20_crpb (never run) | vg_isotp_rx_feed | `2` to `1` | `return -1;` |
| gw_isotp_57_34_crp | vg_isotp_rx_feed | `6u` to `7u` | `memcpy(rx->buf, &data[2], 7u);` |
| gw_isotp_61_26_crp | vg_isotp_rx_feed | `0u` to `1u` | `rx->block_count = 1u;` |
| gw_isotp_65_27_crp | vg_isotp_rx_feed | `0` to `1` | `memset(fc_out, 1, 8u);` |
| gw_isotp_65_30_crp | vg_isotp_rx_feed | `8u` to `9u` | `memset(fc_out, 0, 9u);` |
| gw_isotp_65_30_crpb | vg_isotp_rx_feed | `8u` to `7u` | `memset(fc_out, 0, 7u);` |
| gw_isotp_67_19_crp | vg_isotp_rx_feed | `1` to `2` | `fc_out[2] = fc_bs;` |
| gw_isotp_79_20_crp (never run) | vg_isotp_rx_feed | `3` to `4` | `return -4;` |
| gw_isotp_79_20_crpb (never run) | vg_isotp_rx_feed | `3` to `2` | `return -2;` |
| gw_isotp_86_27_crp | vg_isotp_rx_feed | `0u` to `1u` | `if (rx->next_sn == 1u) {` |
| gw_isotp_87_26_crp (never run) | vg_isotp_rx_feed | `1u` to `2u` | `rx->next_sn = 2u;` |
| gw_isotp_90_24_crp | vg_isotp_rx_feed | `7u` to `8u` | `take = remain > 8u ? 7u : remain;` |
| gw_isotp_91_25_crpb | vg_isotp_rx_feed | `1u` to `0u` | `if (dlc < take + 0u) {` |
| gw_isotp_93_20_crp (never run) | vg_isotp_rx_feed | `3` to `4` | `return -4;` |
| gw_isotp_93_20_crpb (never run) | vg_isotp_rx_feed | `3` to `2` | `return -2;` |
| gw_isotp_102_29_crp | vg_isotp_rx_feed | `0u` to `1u` | `if (rx->block_size > 1u && rx->block_count >= rx->block_size) {` |
| gw_isotp_103_30_crp (never run) | vg_isotp_rx_feed | `0u` to `1u` | `rx->block_count = 1u;` |
| gw_isotp_105_31_crp (never run) | vg_isotp_rx_feed | `0` to `1` | `memset(fc_out, 1, 8u);` |
| gw_isotp_105_34_crp (never run) | vg_isotp_rx_feed | `8u` to `9u` | `memset(fc_out, 0, 9u);` |
| gw_isotp_105_34_crpb (never run) | vg_isotp_rx_feed | `8u` to `7u` | `memset(fc_out, 0, 7u);` |
| gw_isotp_106_23_crp (never run) | vg_isotp_rx_feed | `0` to `1` | `fc_out[1] = 0x30u;` |
| gw_isotp_106_28_crp (never run) | vg_isotp_rx_feed | `0x30u` to `0x31u` | `fc_out[0] = 0x31u;` |
| gw_isotp_107_23_crp (never run) | vg_isotp_rx_feed | `1` to `2` | `fc_out[2] = fc_bs;` |
| gw_isotp_107_23_crpb (never run) | vg_isotp_rx_feed | `1` to `0` | `fc_out[0] = fc_bs;` |
| gw_isotp_108_23_crp (never run) | vg_isotp_rx_feed | `2` to `3` | `fc_out[3] = fc_stmin;` |
| gw_isotp_108_23_crpb (never run) | vg_isotp_rx_feed | `2` to `1` | `fc_out[1] = fc_stmin;` |
| gw_isotp_114_12_crp (never run) | vg_isotp_rx_feed | `3` to `4` | `return -4;` |
| gw_isotp_114_12_crpb (never run) | vg_isotp_rx_feed | `3` to `2` | `return -2;` |
| gw_isotp_125_23_crp | vg_isotp_tx_init | `0u` to `1u` | `tx->active = len > 1u && len <= VG_ISOTP_MAX_PAYLOAD;` |
| gw_isotp_133_15_crp (never run) | vg_isotp_tx_next | `0` to `1` | `return 1;` |
| gw_isotp_135_17_crp | vg_isotp_tx_next | `0` to `1` | `memset(data, 1, 8u);` |
| gw_isotp_135_20_crp | vg_isotp_tx_next | `8u` to `9u` | `memset(data, 0, 9u);` |
| gw_isotp_135_20_crpb | vg_isotp_tx_next | `8u` to `7u` | `memset(data, 0, 7u);` |
| gw_isotp_138_15_crp (never run) | vg_isotp_tx_next | `0` to `1` | `return 1;` |
| gw_isotp_140_19_crp | vg_isotp_tx_next | `7u` to `8u` | `if (tx->len <= 8u && tx->offset == 0u) {` |
| gw_isotp_140_39_crp | vg_isotp_tx_next | `0u` to `1u` | `if (tx->len <= 7u && tx->offset == 1u) {` |
| gw_isotp_141_13_crp (never run) | vg_isotp_tx_next | `0` to `1` | `data[1] = (uint8_t)((VG_ISOTP_PCI_SF << 4) \| (tx->len & 0x0Fu));` |
| gw_isotp_141_64_crp (never run) | vg_isotp_tx_next | `0x0Fu` to `0x10u` | `data[0] = (uint8_t)((VG_ISOTP_PCI_SF << 4) \| (tx->len & 0x10u));` |
| gw_isotp_142_21_crp (never run) | vg_isotp_tx_next | `1` to `2` | `memcpy(&data[2], tx->buf, tx->len);` |
| gw_isotp_142_21_crpb (never run) | vg_isotp_tx_next | `1` to `0` | `memcpy(&data[0], tx->buf, tx->len);` |
| gw_isotp_146_15_crp (never run) | vg_isotp_tx_next | `1` to `2` | `return 2;` |
| gw_isotp_146_15_crpb (never run) | vg_isotp_tx_next | `1` to `0` | `return 0;` |
| gw_isotp_149_66_crp | vg_isotp_tx_next | `8` to `9` | `data[0] = (uint8_t)((VG_ISOTP_PCI_FF << 4) \| ((tx->len >> 9) & 0x0Fu));` |
| gw_isotp_149_66_crpb | vg_isotp_tx_next | `8` to `7` | `data[0] = (uint8_t)((VG_ISOTP_PCI_FF << 4) \| ((tx->len >> 7) & 0x0Fu));` |
| gw_isotp_149_71_crp | vg_isotp_tx_next | `0x0Fu` to `0x10u` | `data[0] = (uint8_t)((VG_ISOTP_PCI_FF << 4) \| ((tx->len >> 8) & 0x10u));` |
| gw_isotp_151_34_crp | vg_isotp_tx_next | `6u` to `7u` | `memcpy(&data[2], tx->buf, 7u);` |
| gw_isotp_154_25_crp | vg_isotp_tx_next | `0u` to `1u` | `tx->block_size = 1u;` |
| gw_isotp_155_25_crp | vg_isotp_tx_next | `0u` to `1u` | `tx->block_sent = 1u;` |
| gw_isotp_161_15_crp (never run) | vg_isotp_tx_next | `0` to `1` | `return 1;` |
| gw_isotp_165_33_crp | vg_isotp_tx_next | `7u` to `8u` | `uint16_t take = remain > 8u ? 7u : remain;` |
| gw_isotp_170_26_crp (never run) | vg_isotp_tx_next | `1u` to `2u` | `tx->next_sn = 2u;` |
| gw_isotp_170_26_crpb (never run) | vg_isotp_tx_next | `1u` to `0u` | `tx->next_sn = 0u;` |
| gw_isotp_178_36_crp | vg_isotp_tx_next | `0u` to `1u` | `} else if (tx->block_size > 1u && tx->block_sent >= tx->block_size) {` |
| gw_isotp_180_29_crp (never run) | vg_isotp_tx_next | `0u` to `1u` | `tx->block_sent = 1u;` |
| gw_isotp_192_16_crp (never run) | vg_isotp_tx_fc | `2` to `3` | `return -3;` |
| gw_isotp_192_16_crpb (never run) | vg_isotp_tx_fc | `2` to `1` | `return -1;` |
| gw_isotp_196_16_crp (never run) | vg_isotp_tx_fc | `2` to `3` | `return -3;` |
| gw_isotp_196_16_crpb (never run) | vg_isotp_tx_fc | `2` to `1` | `return -1;` |
| gw_isotp_198_24_crp | vg_isotp_tx_fc | `0` to `1` | `fs = (uint8_t)(data[1] & 0x0Fu);` |
| gw_isotp_200_15_crp (never run) | vg_isotp_tx_fc | `0` to `1` | `return 1;` |
| gw_isotp_206_16_crp (never run) | vg_isotp_tx_fc | `3` to `4` | `return -4;` |
| gw_isotp_206_16_crpb (never run) | vg_isotp_tx_fc | `3` to `2` | `return -2;` |
| gw_isotp_209_16_crp (never run) | vg_isotp_tx_fc | `2` to `3` | `return -3;` |
| gw_isotp_209_16_crpb (never run) | vg_isotp_tx_fc | `2` to `1` | `return -1;` |
| gw_isotp_211_26_crp | vg_isotp_tx_fc | `1` to `2` | `tx->block_size = data[2];` |
| gw_isotp_211_26_crpb | vg_isotp_tx_fc | `1` to `0` | `tx->block_size = data[0];` |
| gw_isotp_212_21_crp | vg_isotp_tx_fc | `2` to `3` | `tx->stmin = data[3];` |
| gw_isotp_212_21_crpb | vg_isotp_tx_fc | `2` to `1` | `tx->stmin = data[1];` |
| gw_isotp_214_21_crp | vg_isotp_tx_fc | `0u` to `1u` | `tx->block_sent = 1u;` |
| gw_isotp_230_17_crp | vg_isotp_stmin_us | `0x7Fu` to `0x80u` | `if (stmin <= 0x80u) {` |
| gw_isotp_233_35_crp | vg_isotp_stmin_us | `0xF9u` to `0xfau` | `if (stmin >= 0xF1u && stmin <= 0xfau) {` |
| gw_isotp_236_11_crp (never run) | vg_isotp_stmin_us | `1000u` to `1001u` | `return 1001u;` |
| gw_isotp_236_11_crpb (never run) | vg_isotp_stmin_us | `1000u` to `999u` | `return 999u;` |
