# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md completely once. Read obc_modules.h, main.c, the four empty modules and prj.conf.
Notes/realism:
- Starter is clean Zephyr-style; four pure modules called from a 50 ms loop. Modes machine is
  called both on each CAN report and every 50 ms, and eps_new/rate_new flags gate the reports.
- Order constraints: length -> APID -> MAC -> counter -> opcode -> state. Counter is spent on
  answers 0/5/6 (authentic+fresh), unchanged for 1-4.
- ccsds length field = data bytes - 1; with service byte + n data bytes that is n.
- HK must report the *true* switches from EPS (in->switches), not our request; that is the R3 trap.
- Noted for mentors: episode says "payload on makes array give less than loads" (level 2), and the
  given main.c already saves record on every packet (level 2 scaffolding present at level 1).
Wrote all four modules: ccsds.c, telecommand.c, modes.c, housekeeping.c. No hints yet.
Expect: host tests pass; bench checks likely green if my reading is right.
Next: run-twin.

## Block 1, run 1 (~min 35)
Doing: first run after writing the four modules (139 typed lines, 34.8 min this block).
Expect: host suite and bench all green.
Result: 24/24, 11/11 checks pass. Host 66/66. Worst HK jitter 19 ms, R3 43 ms, R4 ACK 44 ms,
R7 trip 23 ms, R8 leave 23 ms, R9/R10 clean, bus 15 frames/s max, longest 0x200 gap 500 ms.
Feeling: confidence 5/5, frustration 0/5. Everything matched the spec on the first pass.
Mentor notes for the debrief:
- Students will most likely get R3 wrong by filling HK switches from modes_switches() instead of
  in->switches (the true EPS report), and by forgetting the "spent on codes 0/5/6, not 1-4" rule.
- Sequence count start from mram_config()->last_seq + 1 is given in main.c, so not a trap here.
- Counter window wrapping arithmetic (last+1..last+64 mod 2^32) is a classic off-by-one/overflow.
- MAC before counter matters; host tests check all order codes.
- Realism: the twin's behavior is realistic; two caveats: (1) main.c calls modes_step() again every
  50 ms after report calls, which is fine only because rate counts are gated by rate_new; (2) the
  level-2 record/planner/fault scaffolding is already wired in main.c at level 1, and the story says
  "packets, timeouts ... run in bench time" while the loop is a fixed 50 ms tick with 2 kHz tick.
  No blocker; lab is adoptable. No hints needed.
BLOCK DONE

