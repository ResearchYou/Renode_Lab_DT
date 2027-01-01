# VoltChain mutants

Each patch applies with `git apply` to a fresh copy of `reference/firmware` (from the
worktree root of that copy) and changes one behaviour of the reference BMU. One line per
mutant, with the sentence of `ide/problem/problem.md` it violates:

- `crc_not_checked`: "A wrong-CRC frame is dropped by `frame_parse`/`link.c`: the retry gets a fresh answer, hold the limits until then, and do not raise a protection action from the corrupted value." (the BMU accepts a chain frame without verifying its CRC-16).
- `no_retry`: "Send one built frame, wait for `0x80 | cmd` with `chain_wait_answer` using a timeout that grows with the addressed module number and a bounded number of retries; keep an error answer (`0xC0 | cmd`) as a completed transaction." (a timed-out chain request is not retried).
- `address_fixed`: "Auto-address the chain and expect four modules (`CHAIN_MODULES`), `PING` modules 1..4, and arm the precharge state machine." (auto-addressing is skipped; addresses are assumed).
- `measure_slow`: "Start the 100 ms `SNAPSHOT`/`READ_ALL` measurement grid at 1.0 s: send `SNAPSHOT` with `chain_send_raw`, wait the snapshot latch gap (`BMS_SNAPSHOT_DELAY_MS`), then `chain_transact` `READ_ALL`." (the measurement round runs every 150 ms instead of 100 ms).
- `no_snapshot`: "Every `READ_ALL` reaches n1 within 20 ms after its `SNAPSHOT`." / "send `SNAPSHOT` with `chain_send_raw`, wait the snapshot latch gap (`BMS_SNAPSHOT_DELAY_MS`), then `chain_transact` `READ_ALL`." (`READ_ALL` is sent without a preceding `SNAPSHOT`).
- `limits_slow`: "Send `LIMITS` every 100 ms from the control step and from the 10 ms tick via `pdu_send_limits` so the PDU watchdog never trips." (`LIMITS` are sent to the PDU every 250 ms).
- `precharge_no_timeout`: "On the F6 timeout (400 ms) request state 0, wait 200 ms, retry precharge once, set `BMS_FLAG_PRECHARGE_F6` in the reported flags, and never cause `INRUSH_BLOCKED`." (precharge never times out or retries).
- `comms_loss_ignored`: "During and after F4: `LIMITS` 0/0 within 500 ms of the last good module-3 data, PING to module 3 or 4 seen by n1-n2, no contactor opening, module-3 measurements back within 300 ms after the link returns, and limits not still 0/0 1 s after measurements return." / "while data is missing or stale, limits must be zero, contactors stay closed, and measurements and limits recover after the link returns." (a silent module does not lower the limits or raise the fault).
- `stale_record_used`: "Validate every record (status bit `CHAIN_STATUS_VALID`, fresh `seq`, valid length), track each module's `age_ms`, `seq_age`, `valid` and `have` state, and return true only when all four modules answered with fresh valid data; a record whose `seq` repeats the module's previous value is stale (not fresh), so limits must be 0/0 for that round..." (a record with a repeated sequence number is treated as fresh).
- `open_under_load`: "never while the true current was above 50 A in the 120 ms before the opening" / "Set `open_request` only for a cell or thermal fault, only when the mains are closed and `current_da` is within `PROT_OPEN_MAX_DA` (50 A), once per fault via `opened`; at a higher current the opening waits until the current falls, and it may open only after the current has stayed within the 50 A band for 120 ms." (the contactor is opened immediately above 50 A).
- `no_taper`: "Use the maximum reported cell voltage with `charge_table`: 12 A below 4.15 V, 6 A at or above 4.15 V, 2 A at or above 4.18 V, 0 A at or above 4.20 V." (the charge limit is not reduced near the top cell voltage).
- `uv_ignored`: "Use the minimum reported cell voltage and the hottest valid module temperature with `discharge_table`; the table's voltage and temperature legs are implemented there." (neither the voltage nor the temperature leg cuts discharge).
- `ot_ignored`: "F3 | loose thermal pad on module 3 | 3x thermal resistance from the start | thermal derating from 50 degC; never let any module exceed 60 degC" / "Use the minimum reported cell voltage and the hottest valid module temperature with `discharge_table`; the table's voltage and temperature legs are implemented there." (over-temperature does not derate).
- `soc_no_ocv`: "Track rest time: when `current_da` is within `SOC_REST_CUR_DA` (0.5 A) add `dt_ms` to the rest timer, reset the timer above 0.5 A, and once the rest has lasted `SOC_REST_MS` (2000 ms) set every cell SoC to the mean of `soc_from_ocv_mv(mv[i])` over the 16 cells." (SoC drifts: no OCV correction after rest).
- `soc_sign`: "Coulomb-count from the module 1 shunt current (`current_da`, 0.1 A units, positive discharge), remembering that one virtual second is 60 pack seconds and cell capacity is `PROTO_CAP_A` (20 Ah)." (SoC drifts: the current sign is inverted).
- `balance_always`: "`balance_allowed` (already implemented) allows balancing at rest (current magnitude at most 0.5 A) or in charge taper (`charging` and `chg_latched_da` below 12 A), never during discharge." (balancing is not gated to rest or taper).

## The four rows that never sleep or loop late (bms18)

- `never_sleeps`: "Your firmware must never spin or poll the clock in a tight loop: sleep with `k_sleep` or timers so Renode can fast-forward idle time" / the bullet on the run's end in `ide/problem/problem.md` (the main loop polls the clock and never sleeps; the busy limit stops it at the first pace mark).
- `never_sleeps_yield`: the same polling loop around `k_yield()`; it never sleeps either and slows Renode far more (the busy limit stops it at the first mark, or the processor budget before a mark reaches the disk).
- `loop_late`: the reference runs normally until 21.333 s of the 41 s plan, inside a slice, then waits in a loop that calls `k_yield()` and never sleeps again; it uses up the processor budget at about 34 s (`fell_awake` of `labkit.completion`).
- `reset_loop_late`: at 27.333 s the reference sets a `__noinit` word and writes `SCB->AIRCR`; every boot that finds the word resets again at once. A boot of this image is 0.5 ms of virtual time, so 13.7 s of resets cost about 230 processor seconds and the run reaches its end: what fails are the checks that miss the BMU's frames.

The host twin has no processor time, no reset and no addresses, so these four rows and `jump_to_nowhere` are seen on Renode only.

## The three groups added on 25 Dec 2026

`EXPECTED` holds the predicted failed checks. `sh trusted/tools/run_mutations.sh twin 0 50000`
prints what the host twin says; only a run of the image counts. `run_mutations.sh prepare LEVEL OUT` writes
the pack for `lab batch` at seeds 7 and 8, red team included, and `compare LEVEL DIR` judges its results.

- `arm_*`: the host suite compiles the right branch and passes, the target gets the wrong one
  (`#if defined(__arm__)`). One per area of the suite: frames, records, SoC, charge latch, discharge
  table, protection, balancing, retries. They show that the run checks do not lean on the suite.
- `near_*`: the nearest value a rule must reject, e.g. a 2 A step at 4181 mV (F10 reports 4179 and
  then 4180 mV) or a 21 A knee (F10 reports 3050 and 2950 mV).
- `only_*`: fails one check that no other mutant fails alone.

Checks that fail alone only together with another one: `undervoltage` and `thermal` judge the outcome
(true cell, true module) of the same limits that `limits-table` judges as numbers, and
`charge-taper` does the same for the charge. They stay because they need no assumption about which
record a limit answers, and they carry the requirement the scenario is about.
