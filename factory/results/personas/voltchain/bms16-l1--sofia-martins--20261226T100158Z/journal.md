# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md, chain.h, pdu.h, proto.h and the source files. My work is only in
`firmware/src/proto.c`: TODO 5 (`soc_update`), TODO 6 (`limits_update`, using the
`charge_table` / `discharge_table` helpers that are already written) and TODO 7
(`protect_update`). Balancing (`balance_update`) and the rest of `bms.c` / `chain.c` are
given.

Abbreviations from problem.md: BMU = battery management unit (my firmware, machine n0);
CMU = cell monitoring unit (modules n1..n4); PDU = power distribution unit (n5); SoC =
state of charge; OCV = open-circuit voltage; p95 = 95th percentile. "Derating" and
"latch" are defined in the glossary. I still do not know what "RC pair" and "Coulomb
counting" mean in practice until the glossary (glossary does explain both: RC pair is a
polarisation voltage with 20 pack-second time constant; Coulomb counting is integrating
the shunt current). "p95", "F1..F10" labels are clear from tables. "permille" is per
thousand, used in the OCV table. The Romanian names/abbreviations: none in the statement
except "UPB" (my host university, not in the text). "ST" maybe STM32? Not relevant.

Maths written down before coding (units from the records: current in 0.1 A, time in ms):
- One virtual second = one pack minute = 60 pack seconds.
- Charge removed from a cell: dQ[Ah] = I[A] * (dt_ms/1000) * 60 / 3600 = I * dt_ms / 60000.
- SoC change: dSoC = -dQ / C. For 20 Ah cells: dSoC = -I * dt_ms / (60000 * 20).
  With I[A] = current_da/10: dSoC = -current_da * dt_ms / 12,000,000.
  For aged cell 6 (10 Ah): twice that: / 6,000,000.
  Check against the host test constant PER_AS:
  (15/20 + 1/10)/16 /3600 = (0.75+0.1)/16/3600 = 0.85/57600 = 1.47569e-5 per A*s.
  And 60 * PER_AS = 8.854e-4 per A per virtual second = 1/1129.4. For 100 A,
  100*60*PER_AS = 0.08854; my formula: 1000*1000/12e6 * 15/16 ... wait cell 6 differs,
  averaged: (15/12e6 + 1/6e6)/16 * 1000*1000 = (1.25e-6 + 0.1667e-6)/16*1e6 =
  0.08854. Matches.
- OCV correction: when |current_da| <= 5 (0.5 A), add dt_ms to rest_ms; above 0.5 A reset
  rest_ms = 0. Once rest_ms >= 2000, set every cell soc[i] = mean over 16 of
  soc_from_ocv_mv(mv[i]). Note: cell 6 has 10 Ah in reality but the correction sets every
  cell to the SAME mean (the statement says "set every cell SoC to the mean of
  soc_from_ocv_mv(mv[i]) over the 16 cells"). I will follow that literally.
- First call: initialise every cell to SOC_INIT_CELL = 0.72. The test calls soc_update
  with current 0 and dt 100 first and expects exactly 0.72.

Now I will run the untouched starter once as problem.md says, to see the report style.

## Block 1, run 1 (~min 4)
Did: ran untouched starter. 10/18 checks pass, score 17/34. Every remaining failure is a
consequence of the empty `soc_update`, `limits_update` and `protect_update` stubs (limits
0/0, SoC 0.0 %, flags 0, no OV flag, no thermal/taper derating). The report says the
derating tables give 60.0/12.0 A for the first records, so I know the direction of the
first target.
Feeling: confidence 2/5, frustration 1/5. I understand the equations, but there is a lot
of C glue to get right and I don't know if my units will match exactly.
Next: wrote `soc_update` from the equations in my notes (initialise 0.72 on first call,
coulomb count with 20 Ah for all cells and 10 Ah for cell 6, rest timer + OCV mean after
2 s). I did not run the twin yet; I will fill the other two functions first.

BLOCK DONE

## Block 2, start (~min 20)
Did: wrote `limits_update` (~36 typed lines). My reading of the tables and latch:
- `vmin = min(mv[0..15])`, `vmax = max(mv[0..15])`, `hottest = max(temp_dc[0..3])`.
- If any module is not valid or `age_ms > 500` (LIMITS_STALE_MS): `dis = 0`, `chg = 0`
  and the charge latch (`charging`, `chg_latched_da`) is left untouched. This matches the
  stale/invalid tests: after 4.16 V latched 6 A, invalid module gives 0/0 but latch stays
  60, and when valid again it gives 60 A without a new charge.
- `dis = discharge_table(vmin, hottest)`.
- `raw = charge_table(vmax)`. While `charging` is true, `chg_latched = min(chg_latched,
  raw)`; if it reaches 0, `charging = false` and out 0. While `charging` is false, out
  stays 0 until `raw` is back at 12 A (120), then `charging = true` and latch re-arms to
  120. This is my literal reading of "released when a limit of 0 A has ended the charge
  and the table is back at 12 A". I checked this against `charge_latch_ends_with_charge`
  and `charge_latch_zero_until_released` in `tests/test_proto.c`.
Expect: charge taper and discharge/thermal checks go green once `protect_update` is also
filled.
Feeling: confidence 3/5, frustration 1/5. The threshold tables are already provided so
this part is mostly bookkeeping of the latch; I am a bit unsure whether `charging` should
ever be cleared by a stale round (I keep it untouched because the statement says so).
Next: `protect_update` (TODO 7).

## Block 3, start (~min 40)
Did: wrote `protect_update` (~40 typed lines). I set each flag from the current sample
(OV if any cell >= 4200 mV, UV if any <= 2850 mV, OT if any module >= 600 = 60.0 degC,
COMMS if link_ok is false). State priority OV > UV > OT > COMMS > OK. The opening request
is only for a cell/thermal fault when the mains are closed, `|current_da| <= 500`
(50 A), and `p->opened` is false; then `opened` is set so it is one-shot. When no cell
fault remains and the link is ok, `opened` clears so a later fault can open again.
Comms loss never requests an opening even at 0 A (F4).
Expect: with all three functions filled, the host-test logic should pass; the twin
should show limits/taper/thermal/SoC/protection checks changing from fail to pass.
Feeling: confidence 3/5, frustration 2/5. The 120 ms safe-current wait is in `bms.c`
already, so I am relying on `bms_control` resetting `opened` while it waits; I want to
see the scenario report to be sure.

Running the twin now.

## Block 3, run 2 (~min 43)
Result: the twin passed all 18 checks, score 34/34, task 8/8. 8 checks fixed and none
broken. Host unit tests were not run separately because `check` is not available in this
lab ("This lab has no quick check; use run-twin"), so I relied on the twin report.
Highlights from the report: charge taper steps 6 A at 8.017 s, max cell 4.160 V; thermal
derates to 55 A at 34.813 s after module 3 crosses 50 degC at 34.75 s; F4 limits 0/0 at
+292 ms and recovers in +6 ms; F7 opens the mains at 35.214 s after 120 ms within 50 A;
SoC within ±5 % in 400/400 samples and ±2 % after the rest; balancing checks all pass.
Feeling: confidence 5/5, frustration 1/5. I was surprised it passed on the first full
run; I expected at least the protection timing to need another iteration. The provision
of pre-written tables and the given `bms.c` did most of the work.
Next: session passed, write feedback.

BLOCK DONE

