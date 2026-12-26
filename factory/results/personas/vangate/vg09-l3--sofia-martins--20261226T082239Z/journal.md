# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, the headers and all source files. Most of levels 1 and 2 is already written; only `gw_uds.c` has `TODO(level 3)` in three places: `gw_uds_tick`, the `27` SecurityAccess case and the `2E` WriteDataByIdentifier case.
Abbreviations I note: UDS, ISO 15765-2, DID, NRC, S3, xorshift32. S3 = 5 s session timeout (header says `GW_UDS_S3_TIMEOUT_US`), NRC values are defined in `gw_uds.h`.
Equations written down first:
- xorshift32: s = s ^ (s << 13); s = s ^ (s >> 17); s = s ^ (s << 5), all uint32_t. For 27 01: step once, store seed = s, send big-endian.
- Key: 4 bytes big-endian, compare with `gw_seedkey_compute(seed)`. One seed for one key. attempts: wrong => 35, third wrong => 36 and delay_end = now + 2 s. Delay ends when now >= delay_end (and attempts = 0). During delay (now < delay_end) answer 37.
- S3: extended session and now - last_request > 5 000 000 us => session = default. Strict "more than 5 s".
- 2E order: req_len < 3 => 13; session != extended => 7F; !unlocked => 33; DID != D010 => 31; req_len != 5 => 13; else 6E D0 10.
Feeling: fairly confident, the statement is quite dense but the header gives exact constants. Slightly unsure about checking order for combined errors (length vs lockout, and whether S3 also locks), will follow the literal text.
Next: run the untouched starter once to see the baseline `host_tests.log` and the checks.

## Block 1, run 1 (~min 10)
Did: ran `run-twin` on the untouched starter.
Result: build and trusted-inputs pass, but native-tests 232/253: failures uds-14,16-34,36 are all the level 3 `2E`/`27`/S3 cases. The log confirms the boundary tests: request at exactly 5 s vs 5.000001 s, key without seed expects 7F 27 22, third wrong key, and S3.
Feeling: confidence 3/5, the failure list matches my checklist, but I am nervous about the exact order of the NRC checks and about whether S3 should also lock the gateway (the text only says default session again).
Did: wrote `gw_uds_tick` (expire 2 s lockout when now >= delay_end, reset attempts; end extended session only if now - last > 5 000 000 us) and the full `2E D010` case with the stated check order, plus the `gw_seedkey.h` include. `typing-left` says 35 typed lines, block costs 23.3 min.
Next: in the next block write the `27` case, then run the twin.

BLOCK DONE

## Block 2, run 2 (~min 54)
Did: wrote the `27` SecurityAccess case: step xorshift32 once on `27 01`, save seed and answer `67 01` + big-endian seed; on `27 02` check 4-byte length, lockout (`37`), seed present (`22`), compare big-endian key with `gw_seedkey_compute(seed)`, clear seed after every key, count wrong keys (`35`, third `36` + 2 s lockout). Ran `run-twin`.
Result: all 253 host cases pass, and the shift passes all 15 checks, 26/26 points, 13/13 task checks. The boundary tests at exactly 5 s and 5.000001 s both passed with the strict `>` comparison.
Feeling: confidence 5/5, relief 5/5. The only thing that surprised me was that levels 1 and 2 were already complete in the starter, so the real work was only about 80 lines in `gw_uds.c`. Language-wise the statement was dense: UDS, ISO 15765-2, DID, NRC and S3 were never expanded, and the check order for combined errors (wrong length during lockout) is not explicitly stated, though the tests passed with my choice.
Next: session complete.

BLOCK DONE

