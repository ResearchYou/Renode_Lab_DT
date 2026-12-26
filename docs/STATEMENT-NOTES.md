# Notes for the writer of the statement

What a correct computer does where `SPEC.md` is silent. The judge (`trusted/tools/check_run.py`)
depends on each of these, so the statement has to say it. This is a list, not the statement.

## Packets and commands

- The first packet after the first boot carries the configured sequence count + 1
  (`mram_config()->last_seq` is the count of the last packet already sent). R2 enforces it.
- SET_MODE is accepted only as DETUMBLE (`arg` = 1), in SAFE, at a reported charge of 55.0 % or
  more. Any other SET_MODE is answered 6 ("refused in this state").
- Opcode 2 is answered 0 and does nothing.
- Codes 5 and 6 both use the counter: an authentic command with a fresh counter is spent, whatever
  the answer. The last accepted counter in housekeeping shows it.

## Rules of the given files that a changed driver or main loop must keep

- An even number of standard CAN filters. An unused half of a filter bank of `CAN.LabSTMCAN` takes
  every frame.
- At least 2 ms between the frames of one packet: the receive FIFO of a node holds three frames and
  the bus model has no bit time.

## Level 2, what the judge depends on

- **Both record copies hold the state a packet shows, before that packet leaves.** At one cut the
  bit flips in the newer copy (higher `generation`; equal words: copy A), at the other in the older
  one. A design that writes the copies in turn falls back to the previous packet's state when the
  newer copy is hit and fails R13 (flown natively at seeds 1 to 4: the cut command is accepted a
  second time and a sequence count repeats). The statement has to ask for two copies of the same
  state, or R13 refuses a design it never forbade.
- `generation` counts up: the bench reads it to tell the newer copy.
- The sequence count may skip one packet at a cut and never repeats. So the record holds the next
  count before the packet is sent.
- R14: the latch-up is three consecutive reports above 4.0 W. A planner may switch the payload off
  for energy at any moment; a switch-off within 500 ms of an inrush (two reports of 4.5 W) or of the
  4.0 W second fails where the charge is plainly high enough for the payload.
- R14: after a latch-up the payload comes back when the planner allows it (the judge asks for it
  only when 84 % or more is reported in sun and NOMINAL for 5 s).

## Time

- One bench second is 110 s of orbit: a 95-minute orbit takes 51.8 s, 36.8 s in sun and 15.0 s in
  eclipse. Only the battery, the sun and the eclipse are compressed; packets, timeouts, commands and
  faults run in bench time.
- A level 1 run is 54 to 56 s long (it ends 9.4 s after the second eclipse begins), a level 2 run
  108.8 s.

## cs13 statement replacements (cs13 brief item 1)

- 1a level 1 only: `hk_fill` writes the 10 bytes after the service byte (packet bytes 7 to 16), not the "10-byte housekeeping data field" (the data field is 11 bytes: service + 10) — jury cs-03.
- 1b both levels (R7): ADCS and payload switch off after a SAFE trip while the heater follows the mode table (on in eclipse), as `modes_switches` and check_run's r10 (`bool(bits & 2) == (not sun)`) do — jury cs-01.
- 1c both levels: the given `main.c` starts in DETUMBLE (mode 1), as `obc_init` sets before `record_load` — jury cs-02.
- 1d level 1 only: the host suite has no command of its own; it runs first in every run and a red suite ends the run before the bench, and a level 1 bench run takes one to two minutes — jury cs-16. Level 2's paragraph holds only its own last sentence, so nothing changed there.


## cs15 statement replacements and host failure lines

- Item 1 (both levels, R3): worked example true for `check_run.r3_content` (new test
  `tests/native/test_r3.py::test_the_statement_example_ages_a_changed_value_from_the_first_differing_report`).
- Item 2 (level 1): the given level 2 files `planner.c`, `record.c`, `fault.c` are wired into
  `main.c` and stay as they are until level 2.
- Item 3 (both levels): CCSDS, APID, MAC and HMAC expanded at first use, tables included.
- Item 4 (both levels, HK table byte 11): switches byte is the last EPS report byte (0x100
  bits 1-3 of report byte 1), as `reference/firmware/src/housekeeping.c:10` (`out[4] =
  in->switches;`), `trusted/given/src/main.c:64` and `tests/native/test_modules.py::test_housekeeping_data`
  (switches=5 -> byte `05`) show; not the mode table or the own 0x200 request.
- Item 5 (both levels): ACK and HK length-field rows give the data field byte count beside
  the length-field value (6 bytes = service + 5; 11 bytes = service + 10).
- Item 6 (both levels, telecommand section): `out->counter/opcode/arg` are filled from the
  raw packet before any check returns when at least 12 bytes arrived; the cases named are
  `tc-bad-length-short/long/field`, `tc-bad-apid`, `tc-bad-apid-and-mac`, and
  `tc-bad-length-tiny` (10 bytes, fields untouched).
- Item 7 (both levels): a pointer line under the title says the packet byte layouts are in
  the "Packet layouts" section below; no table moved.  References: `docs/hints.md` hint 1
  ("Packet layouts" section, still the heading name); `ide/problem/problem.md` R5 ("the
  section above" = Telecommand checks in order, still above R5); `levels/2/problem/problem.md`
  R5 (same); `docs/hints-l2.md` hint 1 ("the level 2 sections of the statement").
- Item 9 (level 2): predictive reserve range 8 to 24 points (4 passes 200 draws by 0.2 points, too close to promise), from `docs/cs15-planner-range.md`.
- Item 8: `trusted/native/suite.py` shapes every failing case line as `expected <expected>,
  got <returned>` (GridSync gs06's form); `trusted/tools/grade.py` imports `judge` and
  `not_built` from `suite`; `tests/local_suite.py` uses `suite.judge`.  `host_tests.log` and
  the report's `native-tests` detail/evidence take the line from `Verdict.check`.
