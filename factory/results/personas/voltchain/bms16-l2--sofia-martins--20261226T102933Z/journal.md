# Journal of Sofia Martins

## Block 1, start (~min 0-15)
Reading `problem/problem.md`, `renode/README.md`, and the headers/source to see what is left.
The code already has TODOs 5-8 filled in `proto.c`; the actual empty stubs are TODO 1 and TODO 2 in `chain.c`, and TODO 3 (`bms_startup`, `bms_step`) in `bms.c`. The level table says this is level 2 ("the wire"): starter passes 3 checks, host tests 69 passed / 52 failed.

Abbreviations I looked up:
- BMU, CMU, PDU, SoC, OCV, p95 are defined in the problem.
- CRC-16/CCITT-FALSE is a checksum; the problem gives all parameters: polynomial 0x1021, initial value 0xFFFF, no reflection, no final xor, sent high byte first. I did not know CRC before; I will follow the worked example literally.
- Undefined / not explained in the statement: `USART` (I know UART, but not why USART), pin names `PB10/PB11`, "quantum" (just the Renode time step, 100 us = 0.1 ms), `F1..F10` are explained in the table, `IIR` does not appear, `Ah` = ampere-hour, `ST` in `STATUS` just a name. Also the problem says `run-twin` types only commands, while `problem.md` mentions `cd firmware/tests && make && ./test_bms`; the terminal here answered that this lab has no quick check, so I will use `run-twin`.

Equations written before coding (CRC):
- Start `crc = 0xFFFF` (16 bits).
- For each byte `b`: `crc = crc XOR (b << 8)`; then 8 times: if bit 15 is 1, `crc = ((crc << 1) XOR 0x1021) mod 2^16`, else `crc = (crc << 1) mod 2^16`.
- No reflection, no final xor.
- Worked example check: bytes `02 02 00` -> `0xC49E`; ASCII `"123456789"` -> `0x29B1`.

Frame layout: `A5 | len | cmd | addr | payload (len-2) | crc_hi | crc_lo`; `len = 2 + n_payload`; total bytes = `n+6`. CRC covers `len`, `cmd`, `addr`, payload = `n+3` bytes starting at byte 1. Error answer command is `0xC0 OR cmd` with 1-byte payload (the code).

Timing equation from `chain.c`: timeout for address `a` is `T(a) = 3 + 5*a` ms, and for address 0 it uses `a = CHAIN_MODULES = 4`, so `T(0)=23 ms`. With `retries` extra attempts, total wait is `(retries+1) * T(a)`. Host test expects `chain_auto_address` timeout at `3*(3+4*5)=69 ms`, i.e. 3 attempts.

Doing: implement `crc16_ccitt` and `frame_build` (and the tiny error-frame wrapper) first, one small step at a time.
Expect: I cannot run the host tests from this terminal, so I will test later through `run-twin`; I will check the worked CRC by hand if possible.
Feeling: careful, confidence 3/5. The CRC is new to me but the parameters are explicit.
Next: finish TODO 1 (`frame_parse`, `chain_rec_decode`) and then TODO 2.

## Block 1, end (~min 20)
Did: wrote `crc16_ccitt` (bit-by-bit from the polynomial and init 0xFFFF) and `frame_build` (sync, len = n+2, cmd, addr, payload, CRC high byte then low byte). 23 typed lines counted by `typing-left`, so this block stays at 20 minutes.
Result: not run yet; no way to call the host tests from the terminal, so I checked the layout against `frame_build_layout` in `test_bms.c` by hand (READ_ONE, addr 2, payload 11 22 33 -> len 5, 9 bytes total; CRC expected 0x3B98).
Feeling: confidence 3/5, a bit uneasy that I cannot compile/test before the long run.
Next block: `frame_parse` (sync, short, len, CRC order) and `chain_rec_decode`.

## Block 2 (~min 20-48)
Doing: filled `frame_parse`, `frame_build_error`, and `chain_rec_decode`. I checked the parse order carefully against the tests:
- `CHAIN_ERR_SYNC` if length 0 or first byte not 0xA5.
- `CHAIN_ERR_SHORT` if fewer than 6 bytes, or fewer bytes than `len+4` declared.
- `CHAIN_ERR_LEN` if the `len` field is below 2 or above 2+64.
- `CHAIN_ERR_CRC` otherwise; CRC is computed over the bytes from the `len` field to the last payload byte, then compared with the last two bytes high-first.
The trailing-byte test (`frame_error_trailing_byte`) expects `CHAIN_ERR_CRC` rather than `LEN`, so I compute the CRC using the actual received length `len-3` and compare with the last two bytes; that makes an extra trailing byte fail CRC, while a missing byte still fails SHORT because it is shorter than the declared frame.
`chain_rec_decode`: big-endian offsets: addr 0, seq 1, 4 x uint16 mV at 2..9, 2 x int16 ddegC at 10..13 (0.1 degC), status 14; only for 19-byte module 1 record, int16 pack_da at 15..16, uint16 pack_10mv at 17..18; zero those for 15-byte records. Checked both byte vectors in `test_bms.c` by hand (FFF1 = -15, 00FA = 250, FFF6 = -10, 1F40 = 8000).
Typing: 42 new lines this block, harness says this block costs 28 minutes (minute 48).
Feeling: confidence 3/5. The parse length/trailing-byte case was a subtlety; I think I matched the tests, but I still have not compiled anything.
Next: TODO 2 `chain_transact` and `chain_auto_address`, then a first `run-twin` to see if anything builds.

## Block 3, before run 1 (~min 68)
Doing: implemented `chain_transact`: builds one frame, loops `attempt=0..retries` (so `retries+1` sends), each time calls `chain_wait_answer(cmd, addr, 0, ...)` for one timeout `T(addr)`; a valid or error answer (`0x80|cmd` / `0xC0|cmd`) returns 0, timeout after all attempts returns `CHAIN_ERR_SHORT`. Implemented `chain_auto_address`: sends AUTO_ADDRESS addr 0 with payload `{1}` and 2 retries (3 attempts), expects `0x81` with one payload byte (module count), else 0.
Also implemented `bms_startup`: waits until 300 ms (`BMS_STARTUP_DELAY_MS`), calls `chain_auto_address()`, logs the count, PINGs modules 1..4 through `bms_ping_localize`, arms the precharge state machine in `BMS_PC_IDLE`.
Expect: firmware builds; `auto-address` and `chain-crc` should now pass; precharge/measurement checks will still fail because `bms_step` is still the starter stub and measurement needs `pack_10mv`? Actually `bms_slot` is given, so measurements may run from 1.0 s, but no precharge request yet. Let's see the report and compiler log.
Feeling: uneasy about compiling for the first time without the host tests; confidence 3/5.
Next: read run-01 log/report, fix any compile/CRC issue, then implement `bms_step`.

## Block 3, after run 1
Result: build succeeded! `chain-crc`, `auto-address`, `measure-rate`, `snapshot-sync`, `limits-rate`, `comms-loss`, `bad-record`, `limits-table`, `status-report`, `chain-utilization`, `undervoltage`, `balancing` all PASS (13/18 checks, score 21/34). The five failures all trace to the still-stubbed precharge (`not reached: n5 no CONTACTORS answer that changed the state`, so no mains closed -> no charge/drive, F7/taper/thermal not reached); `soc-accuracy` failed one frame at 28.654s (66.2 % reported vs 69.0 % true) — I will recheck after precharge/drive runs, since with mains open there is no real current and the shunt offset matters.
Feeling: relieved that the CRC/frame code works on the first try; confidence 4/5 for precharge, but the SoC failure is a worry.
Next: implement `bms_step` state machine (it is ~45 lines, so it will not fit in what is left of this block's typing allowance).

## Block 4, before run 2
Doing: implemented the precharge state machine `bms_step` (states IDLE -> PRECHARGE -> RUN -> DONE, with F6 path PRECHARGE timeout -> GAP -> RETRY -> RUN/DONE).
- IDLE: at 0.6 s send CONTACTORS 1 (PRECHARGE), start timer `pc_since_ms=now`.
- PRECHARGE: if `bms_bus_ready(pack_10mv)` (bus >= 90% of pack voltage, polled via `pdu_get_bus`) send CONTACTORS 2 (RUN), set `mains_closed=true`, go RUN; else if elapsed > 400 ms send CONTACTORS 0, set `BMS_FLAG_PRECHARGE_F6`, go GAP for 200 ms.
- GAP: after 200 ms send CONTACTORS 1, go RETRY. RETRY: same bus-ready check, else after >400 ms open all and DONE.
- RUN: after 200 ms send CONTACTORS 3 (RUN_PRECHARGE_OPEN), go DONE.
I used `> 400 ms` rather than `>= 400` on the timeout so that when the 10 ms tick lands exactly at 1.000 s (before the first measurement slot completes) on a good relay, the BMU does not mis-diagnose F6; the timeout then fires at 401-420 ms, still inside the check's 380-470 ms window, and it still runs from the 0.6 s request even if `pack_10mv` is still 0.
Typing: 52 lines, block costs 34.7 minutes (minute 102.7).
Expect: precharge pass; mains close around 1.0-1.02 s (or after F6 retry ~1.4 s), then charge/drive run, fixing taper/thermal/F7/SoC.
Feeling: nervous about the exact precharge timing; confidence 3/5 that all five remaining checks pass on this run.
Next: run-twin and read run-02 report.

## Block 4, after run 2
Result: all 18 checks PASS, score 34/34, passed=true. Precharge: F6 detected at 1.075 s (409 ms after request), retry at 1.278 s (+203 ms), mains at 1.411 s. After that F7, charge-taper, thermal and soc-accuracy all passed too: SoC within ±5 % in 400/400 samples and ±2 % after rest, max cell 4.158 V, max module 3 51.88 degC, cell 13 bled 3.00 s in the rest window.
Feeling: very relieved and happy. Confidence 5/5. The careful timing choice on the 400 ms timeout worked, and the run was clean (patch did not change any other file; I only edited `chain.c` TODO 1/2 and `bms.c` TODO 3).
Observation for the lab designers: the statement mentions the host tests (`cd firmware/tests && make && ./test_bms`), but in the session terminal `check` says this lab has no quick check, so I could not run them; only the full twin run. The abbreviation "USART" and pin names PB10/PB11 were not explained, and "one UART quantum is 100 us" needed the renode README/glossary.
Next: session passed; ready for `feedback.json` when the harness gives the schema.

BLOCK DONE

