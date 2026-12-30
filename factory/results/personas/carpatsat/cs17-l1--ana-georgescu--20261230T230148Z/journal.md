# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md and renode/README.md once, then headers and all given sources.
Notes for mentors:
- The stated "Renode" layer is irrelevant to the firmware logic; the bench API is clean.
- Realism: the twin compresses an orbit 110x and sends TC frames with no bit time, a
  fine lab abstraction. The CAN FIFO-depth frame gap is documented in problem.md.
- API note: tc_check gets mode/soc copied by main.c, and `out` fields must be filled for
  any n >= 12 before returning, even on length/APID errors. Host tests will check this.
- Sequence count starts at config->last_seq + 1 (main.c obc_init handles it); ccsds_build
  just packs *seq and advances mod 16384.
Plan: implement all four modules in one pass: ccsds, telecommand (length, APID, MAC,
counter window, opcode, state), mode machine debounce/hysteresis with rate_new gating,
hk_fill. Then run-twin once.

Doing: writing ccsds.c, telecommand.c, modes.c, housekeeping.c.
Expect: build + native-tests green, bench checks green.

## Block 1, run 1 (~min 38)
Result: build PASS, trusted-inputs PASS, native-tests 64/66. The two failures:
tc-bad-opcode and tc-bad-opcode-255, expected last accepted counter updated to
90675, got 90674. My mistake: problem.md says codes 0, 5 and 6 all spend the
fresh counter, I only updated on 0 and 6. Fixed by updating last_counter before
returning TC_BAD_OPCODE (which is after the counter check).
Feeling: confidence 4/5, irritation 1/5 — my own miss, spec was explicit. 64/66
on a first pass is fine; host test caught it in one run.
Next: rerun twin to get the bench checks.

## Block 1, run 2 (~min 39)
Result: native-tests 66/66 PASS; bench 54.666 s run reached end; all 8 bench
checks PASS, 24/24, verdict pass. Seed 1208246152.
Mentor notes for the organisers:
- Realism: sound for a bench lab. The one behaviour I would flag: the CAN link
  has no bit time and the radio sends TC frames 2 ms apart, so a student cannot
  observe real bus timing or FIFO overrun; the problem says so explicitly.
- Students will struggle most with (a) filling out->counter/opcode/arg when the
  length/APID checks fail (only n >= 12), (b) remembering that code 5 also
  spends the counter, and (c) gating the calm/fast counters on rate_new so the
  50 ms control calls do not inflate the debounce. Problem.md is precise on
  all three; the host suite messages are clear.
- The starter comments in modes.c/housekeeping.c reproduce the spec almost
  verbatim, so the task is mostly careful reading plus the MAC/ordering detail.
- No hints used; twin behaved like the spec says.

BLOCK DONE