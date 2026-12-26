# Hint ladder: VoltChain battery management

Each hint names the check ids it targets. Start at the top and stop as soon as the symptom makes sense.

## Hint 1: read the starter run first
Run the untouched starter once and compare what passes with the table under *Levels*. At level 2 only `chain-crc` and `undervoltage` pass beside `run-completes`, because nothing is sent and no current flows: `auto-address` says n1 saw 0 AUTO_ADDRESS frames and most later checks say "not reached". There, start with `firmware/src/chain.c` TODOs 1-2 and read *The chain protocol* in the statement.
Checks: chain-crc, auto-address

## Hint 2: CRC and frame layout
CRC-16/CCITT-FALSE uses polynomial 0x1021 and initial value 0xFFFF over the bytes from `len` through the payload, with no reflection and no final xor; send the result high byte first. `frame_build` returns `n + CHAIN_OVERHEAD` (6). `frame_parse` checks sync, short, length and CRC in that order: `len` must be between `CHAIN_MIN_LEN` and `CHAIN_MIN_LEN + CHAIN_MAX_PAYLOAD`, and the total frame is `len + 4`. An error answer is `0xC0 | cmd` with the one error byte as payload.
Checks: chain-crc

## Hint 3: make the chain master talk
`chain_transact` should send one built frame with `chain_raw_send`, then wait for `0x80 | cmd` using `chain_wait_answer`; an error answer (`0xC0 | cmd`) is returned as a success with the error frame kept. A timeout grows with the address: `CHAIN_BASE_MS + CHAIN_HOP_MS * (addr ? addr : CHAIN_MODULES)`, and `retries` is the number of extra attempts after the first. `chain_auto_address` sends AUTO_ADDRESS with `addr 0` and next-address payload `1`, retries twice, and returns the module count from the `0x81` answer error byte if any.
Checks: auto-address, chain-crc

## Hint 4: startup and precharge
`bms_startup` should auto-address the chain expecting four modules, PING modules 1..4, and arm the precharge state machine. In `bms_step`, at 0.6 s send CONTACTORS 1 and poll `pdu_get_bus` until the bus is at least 90 % of the pack voltage. Until the first measurement slot at 1.0 s the pack voltage is not known yet (`precharge waiting for the first measurement`), so bus-ready is false; the 400 ms F6 timeout still runs from the 0.6 s request and must fire at 400 ms even while the pack voltage is 0 (do not defer it). On a 400 ms timeout (F6) send CONTACTORS 0, wait 200 ms, retry precharge once, and set `BMS_FLAG_PRECHARGE_F6`; on success close the mains and open the precharge relay (states 2 then 3). The PDU logs `INRUSH_BLOCKED` if a main closes too early.
Checks: precharge, auto-address

## Hint 5: measurement cadence and snapshot latching
The 100 ms slot starts at 1.0 s: send SNAPSHOT with `chain_send_raw`, wait the 2 ms latch gap (`BMS_SNAPSHOT_DELAY_MS`), then `chain_transact` READ_ALL. `bms_measure` should return true only when all four records are present, valid and fresh. READ_ALL must be within 20 ms of its SNAPSHOT, and the median slot period must stay within 100 +/- 10 ms, so do not add long retry loops inside the slot.
Checks: measure-rate, snapshot-sync

## Hint 6: stale, missing and corrupt records
Track each module's `age_ms`, `seq_age` and `valid` flags. A repeated `seq` means the CMU missed the SNAPSHOT and its record is old; a record with `status` bit 0 clear is invalid. For F5 the bad-CRC answer is dropped by `link.c`, so `decode_records` sees a missing or stale record: hold the limits for that round and let the next 100 ms slot be the re-read (within 100 ms), without raising a protection action. When a module stays missing, run `bms_ping_localize` (PING 1..4 with hop counter 1 for each) once per slot, record `unreachable`, and set `link_ok` false only after the fresh-round window expires.
Checks: bad-record, comms-loss

## Hint 7: LIMITS cadence and the charge taper
Send LIMITS every 100 ms from the 10 ms tick and from the control step so the PDU watchdog (500 ms) never trips. The charge limit uses the maximum cell, not the average: 12 A below 4150 mV, 6 A at or above 4150 mV, 2 A at or above 4180 mV, 0 at or above 4200 mV. The charge latch only steps down during one charge and stays at the smallest value seen. Only a limit of 0 A ends the charge; the latch is released when the table is back at 12 A after that. A cell voltage that relaxes from 4.155 V to 4.10 V does not release it. `charge_table` is already in `firmware/src/proto.c`; `limits_update` must maintain the `chg_latched_da`/`charging` state.
Checks: limits-rate, charge-taper, limits-table

## Hint 8: discharge derating by minimum cell and temperature
The discharge limit uses the minimum cell and the hottest module temperature: 60 A at 3.10 V and above, linear 20 A to 60 A from 3.00 to 3.10 V, linear 0 to 20 A from 2.90 to 3.00 V, and 0 below 2.90 V. Multiply by `(60 - T) / 10` between 50 and 60 degC (0.1 degC units), and return 0 at or above 60 degC. If any module is invalid or older than 500 ms, the discharge limit is 0. `discharge_table` is already in `proto.c`; `limits_update` must pass the hottest valid temperature and apply the validity and age cutoffs.
Checks: undervoltage, thermal, limits-table

## Hint 9: protection and contactor opening
In `protect_update`, set OV at reported cell mV >= 4200, UV at <= 2850, OT at hottest module >= 600 (60.0 degC), and comms-loss when `link_ok` is false; report the matching `BMS_FLAG_*` bits. Only request a contactor open for a cell or thermal fault, only when the mains are closed and `|current_da| <= 500` (50 A), and only once per fault via `p->opened`. At 51 A the request must wait; `bms_control` then counts 120 ms within 50 A before it sends CONTACTORS 0. A comms-loss fault holds limits at 0 and must not open contactors under load. STATUS carries the flags together with the smallest and largest cell and the hottest module of the same round; the F6 flag stays set for the rest of the run.
Checks: contactor-under-load, comms-loss, status-report

## Hint 10: pack and per-cell SoC
`soc_init` starts you at zero; the first `soc_update` should set every cell to `SOC_INIT_CELL` (0.72, the nominal charge; the true one is a few points away and only the OCV correction finds it). Coulomb count with the shunt current in 0.1 A units: one virtual millisecond is 60/1000 pack seconds and a cell has 20 Ah, so `dSoC = -(current_da / 10) * dt_ms * 60 / (20 * 3600 * 1000)`; for the aged cell 6 it is twice that, because it has 10 Ah (F1). With 20 Ah for all 16 the pack SoC drifts 2 points in the drive, which is all that is allowed after the rest. When `|current_da| <= SOC_REST_CUR_DA` (5) add `dt_ms` to `rest_ms`; once `rest_ms >= SOC_REST_MS` (2000) set every cell to the mean of `soc_from_ocv_mv(mv[i])` so the pack SoC reflects the mean cell OCV. Above 0.5 A, reset the rest timer.
Checks: soc-accuracy

## Hint 11: balancing window and masks
`balance_allowed` is true at rest (`|current_da| <= 5`) or in charge taper (`l->charging && l->chg_latched_da < LIMITS_CHG_MAX_DA`); it is false in discharge. Re-evaluate `balance_update` at most every 1000 ms: in each module, bleed cells more than 15 mV above that module's minimum, at most two cells per module (pick the highest), and keep an already bleeding cell until it is within 5 mV of the minimum. Clear all masks when balancing is not allowed. `bms_send_balance` sends the masks after every re-evaluation, also those that did not change: the duration of `10` units is 1 s, so a mask that is not renewed ends by itself. Mask `0` cancels a bleed and may be sent at any time.
Checks: balancing
