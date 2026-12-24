# Generated mutants: aqualine

Reference `e217f1d`, trusted host suite. 163 mutants: 1 do not compile, 20 have the object code of the reference or of another mutant, 142 judged: 120 killed, 22 survived (score 85 %). Of the survivors 14 change the logic and the rest a constant.

| Function | Judged | Survived | On lines the suite never runs | Hand-written mutants touch it |
|---|---|---|---|---|
| `modbus.c` expected_len | 12 | 8 | 8 | no |
| `modbus.c` mb_build_request | 51 | 5 | 1 | no |
| `modbus.c` mb_parse_response | 33 | 5 | 0 | no |
| `modbus.c` mb_read_word | 11 | 3 | 1 | no |
| `modbus.c` check_crc | 8 | 1 | 0 | no |
| `modbus.c` (file scope) | 10 | 0 | 0 | no |
| `modbus.c` low_byte | 1 | 0 | 0 | no |
| `modbus.c` high_byte | 2 | 0 | 0 | no |
| `modbus.c` mb_crc16 | 13 | 0 | 0 | no |
| `modbus.c` is_write_multi | 1 | 0 | 0 | no |

## Survivors

| Mutant | Function | Change | Line after the change |
|---|---|---|---|
| modbus_68_4_sdl | mb_build_request | `out[3] = low_byte(addr);` to `;` | `;` |
| modbus_73_29_ror | mb_build_request | `<` to `<=` | `for (size_t i = 0; i <= value; i++) {` |
| modbus_89_52_lcr | check_crc | `&&` to `\|\|` | `return frame[len - MB_CRC_LEN] == low_byte(crc) \|\| frame[len - 1u] == high_byte(crc) ? MB_PARSE_OK : MB_PARS` |
| modbus_97_31_aor (never run) | expected_len | `+` to `-` | `return READ_PREFIX_LEN - (size_t)(byte_count + 7u) / 8u + MB_CRC_LEN;` |
| modbus_97_53_aor (never run) | expected_len | `+` to `-` | `return READ_PREFIX_LEN + (size_t)(byte_count - 7u) / 8u + MB_CRC_LEN;` |
| modbus_97_64_aor (never run) | expected_len | `+` to `-` | `return READ_PREFIX_LEN + (size_t)(byte_count + 7u) / 8u - MB_CRC_LEN;` |
| modbus_97_59_aor (never run) | expected_len | `/` to `*` | `return READ_PREFIX_LEN + (size_t)(byte_count + 7u) * 8u + MB_CRC_LEN;` |
| modbus_120_33_ror | mb_parse_response | `>` to `>=` | `if (len < EXC_MIN_LEN \|\| len >= MB_RESP_MAX) {` |
| modbus_141_11_ror | mb_parse_response | `==` to `!=` | `if (fc != FC_READ_COILS \|\| fc == FC_READ_HOLDING \|\| fc == FC_READ_INPUT) {` |
| modbus_141_34_ror | mb_parse_response | `==` to `!=` | `if (fc == FC_READ_COILS \|\| fc != FC_READ_HOLDING \|\| fc == FC_READ_INPUT) {` |
| modbus_141_28_lcr | mb_parse_response | `\|\|` to `&&` | `if (fc == FC_READ_COILS && fc == FC_READ_HOLDING \|\| fc == FC_READ_INPUT) {` |
| modbus_143_24_ror | mb_parse_response | `>` to `>=` | `if (*byte_count >= MB_RESP_MAX) {` |
| modbus_157_32_ror | mb_read_word | `>` to `>=` | `if (at + READ_BYTES_PER_REG >= len) {` |
| modbus_157_11_aor | mb_read_word | `+` to `-` | `if (at - READ_BYTES_PER_REG > len) {` |
| modbus_55_19_crp (never run) | mb_build_request | `0u` to `1u` | `return 1u;` |
| modbus_67_8_crp | mb_build_request | `2` to `3` | `out[3] = high_byte(addr);` |
| modbus_68_8_crpb | mb_build_request | `3` to `2` | `out[2] = low_byte(addr);` |
| modbus_97_55_crp (never run) | expected_len | `7u` to `8u` | `return READ_PREFIX_LEN + (size_t)(byte_count + 8u) / 8u + MB_CRC_LEN;` |
| modbus_97_55_crpb (never run) | expected_len | `7u` to `6u` | `return READ_PREFIX_LEN + (size_t)(byte_count + 6u) / 8u + MB_CRC_LEN;` |
| modbus_97_61_crp (never run) | expected_len | `8u` to `9u` | `return READ_PREFIX_LEN + (size_t)(byte_count + 7u) / 9u + MB_CRC_LEN;` |
| modbus_97_61_crpb (never run) | expected_len | `8u` to `7u` | `return READ_PREFIX_LEN + (size_t)(byte_count + 7u) / 7u + MB_CRC_LEN;` |
| modbus_158_15_crp (never run) | mb_read_word | `0u` to `1u` | `return 1u;` |
