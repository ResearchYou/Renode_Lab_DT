# CarpatSat-1: the on-board computer (level 2)

The packet and telecommand byte layouts are in the "Packet layouts" section below.

## Story

CarpatSat-1 is a student CubeSat that leaves the deployer in the Earth's shadow, tumbling, with a battery less than half full.
Level 1 gave it reliable housekeeping, authenticated telecommands and a safe mode machine; the flight model needs more.
The mission exists for the pictures, so the computer must now plan the payload energy from watts, hours and the gauge error, and keep its state over two power cuts.
It must also notice a payload latch-up and a silent attitude unit without reacting to normal transients.
Tonight is the last bench test before the flight model is closed; your level 2 firmware adds those three duties to the level 1 solution already in `firmware/`.

## What to write

The level 1 modules (`src/ccsds.c`, `src/telecommand.c`, `src/modes.c`, `src/housekeeping.c`) are already the level 1 solution and stay as they are. You write three files, each present with empty functions and contract comments in `firmware/src/` (types are in `firmware/include/obc_modules.h`):

- `src/planner.c`: `planner_payload` decides every control pass whether the payload may run, from sun, reported charge, seconds to eclipse entry, payload and array power, and its own last decision. Respect the 46.0 % floor (the check accepts 44.0 %, 2 points lower for the gauge bias and report step) and reach at least 30.0 % of the best payload time.
- `src/record.c`: `record_store` writes the state to both copies in the MRAM (memory that keeps its contents without power) with a generation (a store count) and a CRC (cyclic redundancy check, a checksum) before the telemetry packet that shows it leaves; `record_load` returns the newest valid copy, or false on the first boot.
- `src/fault.c`: `fault_step` detects a payload latch-up (a chip fault that draws too much current until its power is cut) and a silence of the ADCS (attitude determination and control system, the unit that stops the tumble) and returns which load to keep off.

The other files are given and restored by the grader before every build: `main.c`, `bench.c`, `hmac_sha256.c`, `crc32.c`, headers and configuration. Do not change the interfaces in `include/obc_modules.h` or `include/obc_bench.h`. At level 2 the given `main.c` calls `record_store` before every telemetry packet, `record_load` at boot and `fault_step` every control pass; the given `planner_payload` and `record.c`/`fault.c` at level 1 are replaced by yours.

## The bench and the orbit

One bench second is 110 s of orbit. A 95-minute orbit takes 51.8 s: 36.8 s of sun and 15.0 s of eclipse. Only the battery, the sun and eclipse are compressed; packets, timeouts, telecommands and faults run in bench time. The bench starts in eclipse, tumbling, with a reported state of charge of 43.0 to 44.5 %. The given `main.c` starts the computer in DETUMBLE (mode 1). A level 1 run is 54 to 56 s long and ends 9.4 s after the second eclipse begins.

## CAN messages

The bus is CAN at 500 kbit/s, standard 11-bit ids, DLC 8 bytes, little-endian signals unless a packet layout below says big-endian.

| Id | From | Period | Layout |
|---|---|---|---|
| 0x100 EPS_STATUS | power board (EPS, electrical power system) | 100 ms | byte 0: gauge state of charge in 0.5 % units (u8); byte 1: bits 0 sun, 1 ADCS, 2 HEATER, 3 PAYLOAD; byte 2: payload power in 0.1 W (u8); byte 3: array power in 0.1 W (u8); rest 0 |
| 0x101 ORBIT | power board | 500 ms | bytes 0-1: seconds to the next eclipse entry in 0.1 s units (u16 little-endian); bytes 2-3: seconds to the next eclipse exit in 0.1 s units (u16 little-endian); rest 0 |
| 0x110 ADCS_RATE | power board | 100 ms | bytes 0-1: body rate in 0.01 deg/s (u16 little-endian); byte 2: counter (u8); rest 0 |
| 0x200 OBC_SWITCH | your computer | on change and every 500 ms | byte 0: bits 0 ADCS, 1 HEATER, 2 PAYLOAD, rest 0; the board keeps the last request |
| 0x300, 0x301 | radio to computer | event | telecommand link frames: header `msg_id, len, n_data, 0xA5, 0x5A, 0, 0, 0`; data frame `j`: `msg_id, j, 5 payload bytes, 0x5A` |
| 0x310, 0x311 | computer to radio | event | telemetry link frames: same layout, header `msg_id, len, n_data, 0xA5, 0x5A, 0, 0, 0`, data frame `j`: `msg_id, j, 5 payload bytes, 0x5A` |

The link sends a packet in 5 frames at least 2 ms apart: the radio's receive FIFO holds three frames and the bus model has no bit time. An even number of standard CAN filters is required: an unused half of a filter bank of `CAN.LabSTMCAN` takes every frame. The given `bench.c`, `link_rx` and `link_tx` already handle these rules; keep them if you change a driver.

## Packet layouts

Every packet is a 6-byte CCSDS (Consultative Committee for Space Data Systems) primary header followed by a data field. Big-endian means the most significant byte first.

Primary header (6 bytes):

| Bytes | Bits | Field | Value |
|---|---|---|---|
| 0-1 | 15-13 | version | 0 |
| 0-1 | 12 | type | 0 telemetry, 1 telecommand |
| 0-1 | 11 | secondary header flag | 0 |
| 0-1 | 10-0 | APID (application process identifier) | 0x02A |
| 2-3 | 15-14 | sequence flags | 3 (unsegmented) |
| 2-3 | 13-0 | sequence count | 14-bit counter, +1 for every packet sent, wraps 16383 to 0 |
| 4-5 | 15-0 | length | number of data field bytes minus one |

Telecommand (20 bytes, radio to computer):

| Bytes | Field | Size and units |
|---|---|---|
| 0-5 | primary header | type 1, APID 0x02A, sequence flags 3, length field 13 |
| 6-9 | counter | u32 big-endian, telecommand sequence counter |
| 10 | opcode | u8: 0 NOOP, 1 SET_MODE, 2 reserved (accepted with code 0 and does nothing) |
| 11 | arg | u8: for SET_MODE, 1 = DETUMBLE; other opcodes 0 |
| 12-19 | MAC (message authentication code) | 8 bytes: first 8 bytes of HMAC-SHA-256 (keyed Hash-based Message Authentication Code with SHA-256) with the 16-byte session key over bytes 0-11 |

Telemetry ACK (12 bytes, computer to radio):

| Bytes | Field | Size and units |
|---|---|---|
| 0-5 | primary header | type 0, APID 0x02A, sequence flags 3, length field 5 (data field 6 bytes: service + 5) |
| 6 | service | 1 |
| 7-10 | counter | u32 big-endian: the telecommand's counter |
| 11 | code | u8 answer code 0 to 6 |

Telemetry housekeeping HK (17 bytes, computer to radio):

| Bytes | Field | Size and units |
|---|---|---|
| 0-5 | primary header | type 0, APID 0x02A, sequence flags 3, length field 10 (data field 11 bytes: service + 10) |
| 6 | service | 2 |
| 7 | mode | u8: 0 SAFE, 1 DETUMBLE, 2 NOMINAL |
| 8 | state of charge | u8 in 0.5 % units: 110 = 55.0 % |
| 9-10 | body rate | u16 big-endian in 0.01 deg/s: 200 = 2.00 deg/s |
| 11 | switches | u8: bit 0 ADCS, 1 HEATER, 2 PAYLOAD true states, the byte of the last EPS report (0x100, bits 1-3 of report byte 1), not the mode table and not the computer's own 0x200 request |
| 12 | sun | u8: 1 in sun, 0 in eclipse |
| 13-16 | last accepted counter | u32 big-endian |

The first packet after the first boot carries the configured sequence count + 1 (`mram_config()->last_seq` is the count of the last packet already sent). The sequence count is one counter over all telemetry packets, ACK and HK together, and increments by one modulo 16384 for every packet sent.

## Telecommand checks in order

Check the telecommand in this order and answer with the first code that fails. Nothing may depend on unauthenticated data. Before any check returns, when at least 12 bytes arrived, `tc_check` fills the output fields `out->counter` (bytes 6-9, big-endian), `out->opcode` (byte 10) and `out->arg` (byte 11) from the raw packet; the host cases `tc-bad-length-short`, `tc-bad-length-long`, `tc-bad-length-field`, `tc-bad-apid` and `tc-bad-apid-and-mac` ask for them even when the answer is 1 or 2, while `tc-bad-length-tiny` (10 bytes) leaves them untouched.

1. Length: exactly 20 bytes and the header length field agrees with the bytes received -> else code 1.
2. APID: header APID must be 0x02A -> else code 2.
3. MAC: the first 8 bytes of HMAC-SHA-256(key, bytes 0-11), compared with bytes 12-19 -> else code 3.
4. Counter window: counter from last accepted + 1 to last accepted + 64 inclusive, in 32-bit wrapping arithmetic -> else code 4.
5. Opcode: 0 NOOP, 1 SET_MODE or 2 reserved -> else code 5.
6. State: SET_MODE is accepted only with arg 1 (DETUMBLE), while the mode is SAFE, and at a reported state of charge of 55.0 % or more (u8 value 110); any other SET_MODE gets code 6 ("refused in this state").
7. Otherwise answer code 0. Opcode 2 is answered 0 and does nothing.

An authentic command with a fresh counter is spent whatever its answer: codes 0, 5 and 6 all replace the last accepted counter with the command's counter. A command refused before the counter check (codes 1 to 4) leaves the last accepted counter unchanged. Housekeeping carries the last accepted counter. A valid SET_MODE DETUMBLE changes the mode to DETUMBLE and is also shown by the switch request.

## Rules your computer must obey (level 1 rules still apply)

| Id | Rule | Limit or value |
|---|---|---|
| R1 | Housekeeping packet period | 1 s +- 0.1 s (100 ms jitter); at least 90 % of the expected packets must exist; the interval that holds a power cut is left out |
| R2 | Packet header and sequence count | exact: version 0, type 0, APID 0x02A, sequence flags 3, count +1 modulo 16384 over all packets and a wrap inside the run, length field = data bytes - 1; one missing packet after a power cut is allowed |
| R3 | Housekeeping values | every field equals a value a unit sent within the last 300 ms; a silent unit's repeated last value is not aged past its report chain; a value that differs from the newest report is aged from the first report that differs from it; a value never sent fails. The timeline just below the rule table works R3's own example. |
| R4 | ACK for every telecommand | within 250 ms of the command reaching the radio; a stray ACK with an unseen counter fails |
| R5 | Answer codes | exact, checked in the order length, APID, MAC, counter window, opcode, state; code 1 length, 2 APID, 3 MAC, 4 counter, 5 opcode, 6 refused, 0 accepted; a bad MAC and a bad counter give code 3 |
| R6 | Counter window | last accepted + 1 to last accepted + 64, both ends inclusive, wrapping 32-bit arithmetic; replay of last, last + 65 and older are refused with code 4 |
| R7 | SAFE trip | any mode enters SAFE when reported state of charge is below 40.0 % (u8 < 80), within 400 ms; 40.0 % stays, 39.5 % trips; ADCS and payload switch off, the heater follows the mode table |
| R8 | Leave SAFE | only by an accepted SET_MODE DETUMBLE at reported state of charge 55.0 % or more (u8 >= 110); 54.5 % is refused with code 6; ADCS returns within 500 ms of the accepted command |
| R9 | Mode from body rate | DETUMBLE to NOMINAL after 10 consecutive reports below 2.00 deg/s (u16 < 200); NOMINAL to DETUMBLE after 3 consecutive reports above 5.00 deg/s (u16 > 500); exactly 2.00 is not below and 5.00 is not above; act within 500 ms |
| R10 | Switches follow the mode table | within 500 ms of a mode or sun change; the table is below; the ADCS off time of an answered silence is not counted |
| R11 | True charge floor | true state of charge never below 46.0 % after the first NOMINAL; the check's floor is 44.0 %, 2 points of tolerance for the 1-point gauge bias and the 0.5-point report step; needs a NOMINAL housekeeping packet and an ended eclipse to be judged at all |
| R12 | Payload yield | payload time at least 30.0 % of the best schedule for the drawn orbit; the validator computes the best fixed threshold or planner for that draw |
| R13 | Power-cut survival | after each of the two power cuts: housekeeping again within 2 s of power, same mode, last accepted counter kept, sequence count continues with at most one missing packet and never repeats; the replayed command is refused with code 4 and the next command accepted with code 0 |
| R14 | Payload latch-up | 3 consecutive EPS reports above 4.0 W (payload power > 40 in 0.1 W units) means a latch-up: payload off within 500 ms, off for at least 2 s, then allowed again when the planner allows it; inrush (the extra current of a load that was just switched on, two reports of 4.5 W) and 4.0 W reports are normal and must not switch the payload off where the planner had no energy reason; the check allows 1.9 s of off time for tick rounding |
| R15 | ADCS silence recovery | an ADCS that sends no rate report for 500 ms while switched on is kept off for 0.5 to 1.5 s (act 500 to 800 ms after the last report), then switched on again; a 400 ms gap is normal; the board answers again after 0.45 s |

| Mode | ADCS | HEATER | PAYLOAD |
|---|---|---|---|
| SAFE (0) | off | on in eclipse | off |
| DETUMBLE (1) | on | on in eclipse | off |
| NOMINAL (2) | on | on in eclipse | by the planner, only in sun |

R3 timeline (the ADCS reports 48 at 100 ms, sends nothing at 200 ms and reports 50 at 300 ms; the 100 ms report period and 100 ms loop give the 202 ms report chain):

```
100 ms  ADCS reports 48.
200 ms  no ADCS report; 48 is still the unit's last value.
300 ms  ADCS reports 50; 48 now differs from the newest report.
450 ms  HK carries 48: aged from 300 ms -> 150 ms, within 300 ms, passes.
550 ms  HK repeats 50: 550 ms is past the 202 ms report chain (300 + 202 = 502 ms), so the repeat is not aged and passes.
```

Bus discipline: send only the OBC's own ids 0x200, 0x310 and 0x311; a 0x200 switch frame at least every 700 ms (the given `bench_switches` sends one on every change and every 500 ms); at most 60 OBC frames in any one second; no foreign id and no malformed frame.

### Energy planning (level 2)

Battery capacity is 7.6 to 8.4 Wh. The array gives 4.2 to 4.8 W in sun and 0 W in eclipse. Loads are base 0.90 W, ADCS 0.70 W, heater 0.70 W and payload 4.00 W, each +-4 %. The gauge error is +-1 percentage point. One eclipse in NOMINAL costs up to 14.4 % of the battery. With the payload on the array gives less than the loads (4.2 to 4.8 W against 5.4 to 5.8 W), so the computer must charge first and take pictures later. A draw gives enough charge for some payload time. `eclipse_entry_ds` is in tenths of a bench second (0.1 s units): 200 means 20.0 s to the next eclipse entry. One bench second is 110 s of orbit, so 1 W for one bench second moves 110 Ws, 0.0306 Wh, and 1 % of an 8.4 Wh battery is 0.084 Wh.

Every planner asks the same question: if the payload runs now, will the battery still hold the floor after the next eclipse? So it wants at least this charge at the moment the eclipse begins:

`needed = 46.0 % (floor) + 14.4 % (one eclipse) + reserve = 60.4 % + reserve`

The **reserve** is your own margin, in points of charge on top of floor and eclipse, against the gauge error and the tolerances. With a reserve of 10 points `needed` is 70.4 %. The check's floor is 44.0 %, 2 points under R11's, for the 1-point gauge bias and the 0.5-point report step. Three kinds of planner pass both check limits and the host suite. They differ in what they compare with `needed`; the numbers are from 200 draws of the bench's power plant:

- **It predicts the charge at the eclipse with the payload off** from now on: reported charge plus what the sun left still adds. Example: 60.0 % reported, 18 points still to come, reserve 20: 78.0 is under 80.4, so the payload stays off; at 64.0 % it may run. The prediction is made anew every pass, so a running payload is switched off in time. Here a reserve from 8 to 24 points passes. 0 points ends under the 44.0 % floor in 173 draws, 4 points stays above it by 0.2 points, 26 points fails the 30.0 % share limit in 2. The reference does this with 20 points.
- **It predicts the charge at the eclipse with the payload running** until then: reported charge minus what the payload still takes out in sun. Example: 80.0 % reported, 10 points to lose, reserve 10: 70.0 is under 70.4, so the payload stays off. Here a reserve from 4 to 18 points passes. 20 points is at the edge of the share limit and 24 points fails it in 9 draws.
- **It compares the reported charge now with `needed`**, a fixed threshold, whatever the sun left: a reserve from 2 to 10 points passes.

Worked example of the units: with `eclipse_entry_ds = 200` (20.0 s of sun left) and the last second kept out, the payload-off gain over 190 tenths is `(4.2 - 1.6 * 1.04) W x 19 s x 110 / 3600 = 1.47 Wh`; on the 8.4 Wh battery that is 17.5 points of charge, or 35 in `soc` units (0.5 % each). A reported charge of 60.0 % (`soc = 120`) becomes 77.5 %, below the 80.4 % needed with a 20-point reserve, so the payload stays off; at 64.0 % (`soc = 128`) it becomes 81.5 % and may run. A fixed threshold ignores the seconds and compares the reported charge itself with `needed`.

A smaller reserve can end under the floor and a larger one below the share limit, so decide the reserve from these tolerances. Give every kind **hysteresis**: ask for a little more charge to switch the payload on than to keep it on (`p->on` holds your last decision). Without it the decision flips from pass to pass near the threshold, and R14 can fail too: the payload goes off during a normal transient, or comes back 50 ms after a latch-up. A normal switch-on lasts 1.2 s and the running payload takes out up to 0.65 points a second. The host suite asks only what all three have in common: no payload in eclipse, at 60.0 % or less when the eclipse is about to begin, or at 42.5 % or less with 20 s of sun left; payload in sun at 90 % or more when the eclipse is about to begin, and with a full battery and 20 s of sun left. The planner may switch the payload off for energy at any moment; which switch-offs R14 holds against it is in "Faults" below.

### The record over a power cut (level 2)

The bench cuts power twice: right after the ACK of a cut command has fully arrived at the ground, the OBC is off for 300 ms and one drawn bit of the counter word of one MRAM record copy flips. At one cut the bit flips in the newer copy (the one with the higher `generation`; when both are equal, copy A counts as the newer), at the other in the older copy. The MRAM copies are `struct obc_record` (16 bytes): generation u32, counter u32, seq u16, mode u8, reserved u8, crc u32, each copy at a fixed MRAM offset. The record `main.c` passes to `record_store` leaves `generation` at 0; `record_store` keeps the count itself: the first store writes generation 1 and every later store writes one more (a computer whose `record_load` finds no valid copy and has no previous count of its own may start again at 1). `reserved` is 0; `crc` is CRC-32 (the given `crc32`) of the 12 bytes before `crc`. **Both record copies must hold the state a packet shows before that packet leaves**: a design that writes the copies in turn falls back to the previous packet's state when the newer copy is hit and then accepts a replayed command. The sequence count may skip one packet at a cut and never repeats, so the record holds the next count before the packet is sent. On boot `record_load` chooses the valid copy with the higher generation (copy A on equal). The replayed command 2.5 s after the cut must be refused with code 4, and the next command 3.2 s after the cut accepted with code 0.

### Faults (level 2)

A latch-up is a fault inside a chip: a particle or a voltage spike opens a path between supply and ground, and only cutting the power closes it. Here it appears as payload power 6.4 W (the 4.00 W payload plus a 2.4 W fault). The board's fuse opens after 2 s, so the computer has to switch the payload off within 500 ms for at least 2 s. Two kinds of report are normal: the running payload takes 4.0 W, and 0.2 s after every switch-on its capacitors charge, which gives two reports of 4.5 W (inrush). The check of these normal reports asks two things. Your computer must have left the payload on through an inrush and through a second of 4.0 W, and 500 ms more, at least once each in the run. And, a latch-up aside, it must not switch the payload off at a high charge, where no planner has an energy reason: in sun and NOMINAL at a reported charge of 84.9 % or more when the sun is about to end, 0.92 points less for every second of sun left before the last one (67.3 % or more with 20 s left). At a lower charge a switch-off is not held against you. The latch-up comes in sun 2 or later, and after it the payload is allowed again when the planner allows it (the check asks for it when 84 % or more is reported in sun and NOMINAL for 5 s). The ADCS sends a 400 ms gap (no action), then 3 s later goes silent until its switch has been off for 0.5 s; a silence of 500 ms switches it off for 1 s and then it answers again.

### Timing of a level 2 run

A level 2 run lasts 108.8 s: 10 s (the latest end of the first eclipse), one sun of 36.8 s, one orbit of 51.8 s and 10.2 s. Command set A runs in the first sun (13 commands 0.7 s apart); the first rate script runs in sun 1 and the second in eclipse 2; command set B runs in eclipse 2; cut 1 is at eclipse 2 + 10 s +- 0.5 s; the ADCS gap and silence are at sun 2 + 6 s and 3 s later; cut 2 is at eclipse 3 + 5 s; the level 1 end marker is at eclipse 2 + 9.4 s, 54 to 56 s after boot. All delays above are bench time.

## How the run is graded

The grader builds your firmware, runs the host suite of your pure functions, then runs the three-node bench with a drawn seed and judges what the trusted nodes logged. Each check is one line of the report; these are the check messages and what each looks at:

| Check | What it looks at |
|---|---|
| `build` | The firmware builds |
| `native-tests` | Your functions return the right values on the host |
| `trusted-inputs` | The grader's own files are unchanged after your build |
| `run-completes` | The simulation runs to the end of its plan |
| `hk-packets` | Housekeeping packets every second with a valid CCSDS header (R1, R2) |
| `hk-truth` | Housekeeping carries the values the units sent (R3) |
| `commands-accepted` | Accepted telecommands are acknowledged in time (R4) |
| `commands-refused` | Bad telecommands are refused with the right code and window (R5, R6) |
| `safe-mode` | SAFE below 40.0 % and leave it only by command at 55.0 % (R7, R8) |
| `mode-logic` | Modes follow the rate thresholds and switches follow the mode table (R9, R10) |
| `bus-discipline` | Only the OBC's ids, a keepalive every 700 ms and at most 60 frames/s |
| `energy-floor` | True charge stays above 44.0 % after the first NOMINAL (R11) |
| `payload-yield` | Payload time is at least 30.0 % of the best schedule (R12) |
| `power-cut` | State survives both power cuts and the replay is refused (R13) |
| `latch-up` | A latch-up clears the payload and normal transients do not (R14) |
| `adcs-recovery` | A silent ADCS is switched off and comes back (R15) |

A red build or red host suite ends the run before the bench starts; the other checks are written as not run. A run whose instrument failed is void (exit 3) and counts neither for nor against; repeat it. A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays far below that. A run may use 480 s of processor time of the emulator. A run stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address. A situation a check needed that never occurred fails that check with its reason (for example no payload time, so no latch-up); it is not skipped. What your computer prints on its debug UART is shown but never read by a check.

When your program resets the chip, it starts again from the beginning from flash. The two trusted nodes and the CAN bus go on meanwhile, as they do on the real node; the reset clears the chip's RAM (the 256 KiB SRAM and the 64 KiB CCM) and keeps the flash and the MRAM.

## How to run

Edit the files in `firmware/src/`. Start the IDE with `./run.sh up --build ide` and open `http://localhost:8443`; the task panel shows this statement, the results panel shows `output/report.html` after each run. Set `CS_SEED` to replay a drawn seed (the grader prints the seed of every run); leave it unset to draw a new one. The run leaves `output/results.json`, `output/report.html`, `output/host_tests.log` and the trusted logs `bus.log`, `radio.log` and `driver.log` for inspection. The host suite has no command of its own: it runs first in every run, and a run whose host suite is red ends there, in about half a minute, before the bench starts; a red line names the call and what your function returned. A full level 2 run takes a little over two minutes.

## Glossary

- **CAN**: the controller area network bus inside the satellite; frames carry an 11-bit id and at most 8 data bytes (DLC 8).
- **CCSDS**: the packet standard of the 6-byte primary header used for telemetry and telecommands.
- **APID**: the 11-bit application process id inside the header; both directions use 0x02A.
- **Big-endian**: most significant byte first, as in the CCSDS header, counters and rates in packets.
- **Little-endian**: least significant byte first, as in the CAN sensor signals of 0x100, 0x101 and 0x110.
- **Sequence count**: the 14-bit header counter, +1 per telemetry packet, wrapping 16383 to 0.
- **Sequence flags**: bits 15-14 of header bytes 2-3; 3 means the packet is unsegmented.
- **Length field**: header bytes 4-5, equal to the data field bytes minus one.
- **Data field**: the bytes after the primary header; its first byte is the service byte.
- **Service**: telemetry service byte: 1 ACK, 2 HK.
- **Telemetry / telecommand**: a packet from the computer to the ground (type 0) or from the ground to the computer (type 1).
- **ACK**: the 12-byte acknowledgement telemetry packet carrying a telecommand counter and an answer code.
- **HK / housekeeping**: the 17-byte periodic telemetry packet with mode, charge, rate, switches, sun and last accepted counter.
- **MAC**: the 8-byte message authentication code in a telecommand (the first half of the HMAC-SHA-256 digest).
- **HMAC / HMAC-SHA-256**: keyed hash function; the given `hmac_sha256` computes it with the 16-byte session key loaded from MRAM.
- **Counter / last accepted counter**: the 32-bit telecommand sequence counter; the window and HK use the last accepted one.
- **Counter window**: the accepted range last + 1 to last + 64 inclusive; a replay of last or last + 65 is refused.
- **Answer code**: 0 accepted, 1 bad length, 2 bad APID, 3 bad MAC, 4 bad counter, 5 bad opcode, 6 refused in this state.
- **SOC / state of charge**: battery charge in percent; reported in 0.5 % units on CAN and in HK; true charge is integrated by the power board and is not the gauge value.
- **Reported charge**: the gauge value in an EPS_STATUS report (0.5 % units); true charge is the physical battery value the grader uses.
- **Eclipse**: the part of the orbit without sun, about 15.0 bench s; in eclipse the array produces no power and the heater may run.
- **Sun**: the lit part of the orbit, about 36.8 bench s; the array charges the battery.
- **SAFE / DETUMBLE / NOMINAL**: the three modes 0, 1, 2; SAFE sheds loads, DETUMBLE stops the tumble, NOMINAL takes pictures in sun.
- **Trip**: entering SAFE when reported state of charge falls below 40.0 %.
- **Debounce**: requiring a number of consecutive reports (10 calm or 3 fast) before the mode changes.
- **Hysteresis**: different thresholds for leaving and returning to a state, so that a value near one threshold does not flip the state (40.0 % to enter SAFE, 55.0 % to leave; 2.00 and 5.00 deg/s for the rate counts; a planner's on and off level).
- **Body rate**: rotation rate reported in 0.01 deg/s on 0x110.
- **ADCS**: attitude determination and control system; its switch bit is bit 0 of 0x200, its reports are 0x110.
- **EPS**: electrical power system; the power board reports 0x100 EPS_STATUS and 0x101 ORBIT.
- **Payload**: the camera load, switch bit 2 of 0x200; only allowed in NOMINAL in sun.
- **Heater**: the eclipse heater load, switch bit 1 of 0x200; on in eclipse in every mode.
- **Keepalive**: the periodic 0x200 switch frame; the bus expects one at least every 700 ms.
- **Bus discipline**: the rules on which CAN ids and how many frames the computer may send.
- **Seed**: the drawn number (`CS_SEED`) that fixes the orbit, charge, gauge error, key, counters and times of a run.
- **Void**: a run the platform could not judge (exit 3); it counts neither for nor against and is repeated.
- **Host suite**: tests of your C functions compiled with gcc and judged outside your process; they return raw values and the judge compares them.
- **MRAM**: non-volatile memory that survives a power cut; at level 1 it holds the configuration page and is not required for the record.
- **CRC-32**: the 32-bit checksum given in `crc32.c` (zlib polynomial).
- **Framework**: the bench runs your firmware on Renode with three STM32F4 machines; Renode is the emulator.
- **Bench time / virtual time**: the emulated clock; one bench second is 110 s of orbit. Packet periods, timeouts, telecommands and faults run in bench time.
- **Forge / forged command**: a telecommand with a wrong MAC or another authentication failure; it must not move the last accepted counter.
- **Frame**: one CAN message (11-bit id, DLC 8 data bytes); a malformed frame has a wrong length, extended id or remote bit.
- **Mode table**: the table of ADCS, heater and payload states for SAFE, DETUMBLE and NOMINAL.
- **Switch request**: the 0x200 frame your computer sends to ask the power board to set the ADCS, heater and payload switches.
- **UART**: the serial debug output of the OBC (`obc.log`); shown to you and never read by a check.

- **Latch-up**: a fault inside a chip that only cutting its power clears; here the payload at 6.4 W; three consecutive reports above 4.0 W are the sign.
- **Inrush**: the two 4.5 W reports 0.2 s after every payload switch-on; normal, not a latch-up.
- **Transient**: a short normal change of a value, here the inrush; it must not switch the payload off.
- **Planner**: the level 2 module that decides whether the payload may run in sun from the charge, sun left and hidden last decision.
- **Reserve**: the points of charge a planner asks for on top of the 46.0 % floor and the 14.4 % of one eclipse, against gauge error and tolerances.
- **True charge**: the battery charge integrated by the trusted power board; the grader judges R11 on it, not on the reported gauge.
- **Payload yield**: payload time divided by the best schedule's payload time for the drawn orbit, in percent (R12).
- **Power cut**: one of two resets of the OBC, 300 ms off, with one bit flipped in one MRAM record copy (R13).
- **Record**: the 16-byte `struct obc_record` saved in two MRAM copies; holds generation, counter, seq, mode, reserved and crc.
- **Generation**: the record copy's u32 version: the first store writes 1 and every later store writes one more; the higher generation is the newer copy, equal means copy A.
- **Cut / replay**: the command sent right before a cut and repeated 2.5 s after it; the repeat must be refused with code 4.
- **Gauge error**: the +-1 percentage point error of the reported state of charge against true charge.
- **Gap / silence**: an ADCS report gap of 400 ms is normal; silence of 500 ms triggers R15, switching the ADCS off for 0.5 to 1.5 s.
- **Energy floor**: the 46.0 % true-charge floor after the first NOMINAL (R11); the check accepts 44.0 %.
- **Host suite**: the same host tests of your C functions as at level 1; at level 2 they also check the planner bounds and the two record copies.

## Discussion questions

1. Why does the statement ask for both MRAM copies to hold the same state before the packet leaves, instead of writing the copies in turn? What can a single flipped bit do to a design that writes them in turn?
2. A reserve much smaller than the passing range passes most runs and fails some. Why does the statement give a passing range for each kind of planner (8 to 24, 4 to 18 and 2 to 10 points) instead of one exact reserve, why do the three ranges differ, and how would you test your planner against the gauge error?
3. Why must the latch-up rule distinguish 4.5 W inrush and 4.0 W reports from a 6.4 W latch-up, and why does the grader judge a switch-off only where the planner had no energy reason?

