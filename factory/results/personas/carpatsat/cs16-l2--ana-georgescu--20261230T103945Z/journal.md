# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely once. Level 1 modules are solid; I only touch planner.c, record.c, fault.c.
Notes for mentors / realism:
- Planner has no battery capacity or load inputs, so predictive math must assume nominal 8.0 Wh and 1.6 W base+ADCS load; real flight code would take the EPS config/telemetry. Gauge is only +/-1 %, but tolerances are stated in points.
- The 110x time compression means "seconds to eclipse" from 0x101 must be bench seconds; otherwise the energy integration is off by 110x. Worth pointing out in the problem statement.
- Record: main.c places seq already incremented (next count) in the record, good. Both copies are written back-to-back from RAM; real MRAM would need ordering/ECC but the bench flips bits after both writes.
- Fault: three consecutive reports >4.0 W distinguishes 6.4 W latch from two 4.5 W inrush reports; 4.0 W resets the count. ADCS silence timer resets while off so re-enable gets 500 ms grace.
Plan: write all three modules before the first twin run.

## Block 1, run 1 (~min 24)
Doing: wrote planner.c (predict eclipse-entry charge with payload off, threshold 80 % incl. 20-pt reserve, 2-pt hysteresis), record.c (both copies written with gen++, CRC-32 over 12 bytes; load picks valid higher gen, A on tie, seeds generation), fault.c (3 EPS >4.0 W -> 2 s payload off; ADCS silence >=500 ms -> 1 s off, timer reset while off/off-switch).
Expect: host suite green; bench maybe some issue in planner yield/floor or fault timing.
Feeling: confidence 4/5; this is a clean spec, main risk is planner energy calibration and the host bounds.
Result: all 34/34 checks green, host suite 104/104, seed 956203522. Margins are large: floor worst 58.4 % vs 44 %, yield 69.7 % vs 30 %, latch-off latency 24 ms vs 500, ADCS off latency 517 ms vs 800, cut recovery 1020 ms vs 2000.
Feeling: confidence 5/5; the spec is unusually complete for the three modules.
Mentor notes / realism:
- Planner margin is huge because the 20-point reserve plus eclipse budget is conservative; a student who forgets the 110x time compression or uses Ah instead of Wh will still see *something* happen near high charge and may get yield ~0 but not understand why. The host suite only catches the obvious corners.
- The real nRF/Zephyr code would keep the planner/record/fault state in modules with Kconfig/devicetree or a persistent storage backend; here the static generation counter and bare MRAM pointers are bench conveniences. The two MRAM copies are written back-to-back with no readback/verify and no wear consideration; fine for the bench, not flight-like.
- record_store's generation is seeded from record_load; if a copy is corrupted on the first boot it still starts at 1. Good.
- Students will trip on: writing only the newer MRAM copy before the packet leaves (R13), treating 4.5 W inrush as latch-up (R14), resetting the ADCS silence timer while off or firing on the 400 ms gap (R15), and the planner's eclipse budget/hysteresis (R11/R12).
No hints used. Done in one run.
BLOCK DONE