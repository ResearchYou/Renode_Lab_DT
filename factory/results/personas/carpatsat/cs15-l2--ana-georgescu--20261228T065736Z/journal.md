# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, headers, main.c, bench.c and the three stubs.
Notes:
- Planner: predictive reserve. My reading of the numbers: threshold at eclipse entry = 46 floor + 20 reserve + ~15 eclipse = 81 %. Using measured array and nominal payload (base+ADCS 1.6 W), net in sun with payload is about -1.1 W, capacity 8 Wh => 2.618 W*s per percent. Host high-charge-on with 26 points failing while 20 passes matches this threshold: 100 % - 15.5 % = 84.5 % >= 81 % (>= 87 % fails). Good sanity check.
- Record: static generation carried across boot via record_load; store both copies before returning; crc over first 12 bytes.
- Fault: 3 consecutive eps_new with payload_w10 > 40 -> off 2000 ms. ADCS: silence >= 500 ms while switch bit 0 on -> off 1000 ms, reset rate baseline on re-enable so the 450 ms wake report does not retrigger.
Will write the three modules now and run the twin to see the host suite cases.

## Block 1, run 1 (~min 12)
Doing: first implementation of planner (projected eclipse-entry charge), record, fault.
Result: build OK, 102/103 host cases; planner-on-at-140-with-20-s-to-eclipse expected 1 got 0. All record tests pass.
Analysis: my projection assumed payload on until eclipse; the right question is whether the charging surplus in the remaining sun exceeds the distance to the eclipse-entry reserve, so payload can run now and turn off later. Changed planner to surplus = soc - 81 % + off-charge over time to eclipse, with enter margin 2 u8, stay at 0. At 140/20s this gives +22 u8 (on); at 119/20s +1 u8 (off, margin).
Expect: host suite 103/103 and bench runs.
Feeling: confidence 4/5, annoyance 1/5 that one boundary caught my over-conservative projection.

## Block 1, run 2 (~min 23)
Result: 103/103 host cases, all 16 checks and 14 task checks pass (34/34) on seed 673134785. True charge worst 59.234 %, payload yield 51.6 % of best, latch-up clears in 5 ms (limit 500), ADCS recovery 539 ms (limit 800), power cuts 1020 ms (limit 2000). No hints used.
Timing: about 23 minutes including two twin runs; the second run was ~78 s wall.
Mentor notes for realism / what students will hit:
- The one host test that caught me (planner-on-at-140-with-20-s-to-eclipse) punishes the naive "payload stays on until eclipse" projection; the correct predictive question is surplus above the eclipse-entry reserve, which is a nice discriminator but not obvious from the prose. Most students will start with a fixed threshold; the fixed-threshold range (2..10 points) passes, so they may never discover why the reserve is 20 for predictive.
- The 46 % floor vs 44 % check and the "84 % for 5 s" latch-up probe are not signposted in the planner contract; students will tune blind unless they read the footnotes in the rules table.
- Record store before send is clean, but main.c gives record_store a const struct with generation zero, so generation has to live module-static and be recovered in record_load; a student who assumes r->generation is filled in will fail the cuts only on the bench, not on host tests.
- R15 ADCS re-enable: if you reset the 500 ms silence timer only on rate_new, the 0.45 s wake report races the 500 ms timer after a 1 s forced off period; resetting the baseline when the switch is requested back on is essential. The 100 ms control tick makes the margin 450 vs 500 ms, tight enough to be a classic timing bug.
- Simulated battery/array physics look plausible (eclipse cost ~14 %, array below load with payload), and the power board's EPS switch bits behaving as true states matches the spec.
Done: task passes; nothing else to change.
BLOCK DONE