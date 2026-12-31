# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and the three empty files. Notes and equations:
- Units: true charge points are percent of battery. Battery 7.6-8.4 Wh, call it 8.0 Wh for the estimate.
  One bench second is 110 s of orbit, so 1 W for 1 bench second = 110 Ws = 0.0306 Wh.
  In points of an 8 Wh battery: 1 W * 1 bench s = 0.0306/8 * 100 = 0.3825 points.
- Needed at eclipse entry = 46.0 (floor) + 14.4 (one eclipse) + reserve = 60.4 + reserve.
- The statement gives three planner kinds and passing reserve ranges. The "predict with payload off" kind:
  pred = reported_soc + (array_W - base 0.90 - ADCS 0.70) * seconds_of_sun_left * 0.3825
  With reserve 18 and a 2-point hysteresis I get switch-on at 80.4 and keep-on at 78.4, inside the 8..24 passing range.
- Abbreviations looked up in the glossary: CCSDS, APID, MAC, MRAM, CRC-32, SOC, EPS, ADCS, HK, ACK, latch-up, inrush, hysteresis. All are defined. "reserve" and "hysteresis" are defined in the planner section/glossary.
- Confusion: the record.c comment says "generation counts up from 1 on every store", but main.c builds r with generation zero. So record_store must keep the generation itself, and after a reboot it should continue from the MRAM copies rather than restart at 1.

Plan for this block: write only planner.c (my maths part), type the equation in the comment, then journal.
Did: wrote planner_payload with prediction-payload-off, reserve 18 + 2 points hysteresis, float maths, array fallback 4.2 W, loads base+ADCS 1.6 W. ~22 new lines (within pace 30).
Expect: host planner cases: no payload in eclipse, off at <=60% near eclipse and 42.5% with 20 s sun, on at >=90% near eclipse and full battery with 20 s sun.
Feeling: confidence 4/5 on the equation, 3/5 on whether the host tests set array_w10 / eclipse_entry_ds in real units. No run yet.
Next block: record.c (generation, both copies before return, CRC over 12 bytes, higher generation on load).
## Block 2, start (~min 20, next starts min 45.3)
Did: wrote record.c. record_store keeps a static generation counter (initialised by reading and CRC-checking both MRAM copies on the first store after boot), increments it, sets reserved=0 and crc=crc32(first 12 bytes), then writes copy A and copy B identically before returning. record_load CRC-checks both copies and picks the valid copy with higher generation, copy A on equal.
Reasoning: both copies hold the same state before main.c calls link_tx, so a flipped bit in the newer copy leaves the older copy with the same state, not the previous packet. Generation continues after a reboot because of the initial MRAM scan.
Typing: 38 typed lines this block (pace 30, allowance 60), cost 25.3 min.
Expect: host record tests pass, including corrupted-newer and corrupted-older copies.
Feeling: confidence 4/5; slight worry whether generation==0 sentinel could collide if MRAM was never written (valid check handles it).
Next block: fault.c (latch-up counter and 2 s off, ADCS silence 500 ms -> off 1000 ms), then maybe first run.
## Block 3, start (~min 45)
Did: wrote fault.c. Latch-up: count consecutive eps_new reports with payload_w10 > 40 (4.0 W); at 3 set payload_off_until = now + 2000 ms. Inrush has only two 45 reports then back to 40, so count resets. ADCS: track last rate_new time; if switch bit 0 is on and 500 ms pass with no report, hold adcs_off for 1000 ms; when that expires reset last_rate to the current time so a stale 500 ms gap does not immediately retrigger before the board answers.
Before run: all three files written; expect host tests to run, then the bench. I expect possible issues with planner yield/energy and with exact off durations.
Run 1 (seed 1262698247): build ok, host tests 104/104, all 16 checks PASS. Energy floor worst 58.098% (limit 44), payload yield 64.3% of best (limit 30), power cut worst 1020 ms (limit 2000), latch-up reaction 12 ms, ADCS silent switch-off 508 ms (limit 800).
Feeling: relief and surprise, confidence 5/5. I expected to debug the planner units or the record generation; the direct equation from the statement worked on the first run.
What confused me while reading: "generation counts up from 1 on every store" but main.c leaves generation zero, so record_store had to own it; the abbreviation "u8"/"ds" units were only explained in tables; "reserve 8 to 24" range was clear but the battery Wh value in the points conversion was not stated as 8.0 exactly (I assumed 8.0 and it passed).
Next: write feedback.json; task passed.
BLOCK DONE

