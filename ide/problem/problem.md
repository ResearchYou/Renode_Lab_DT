# CarpatSat-1: the on-board computer (level 1)

The packet and telecommand byte layouts are in the "Packet layouts" section below.

## Story

CarpatSat-1 is a student CubeSat that leaves the deployer in the Earth's shadow, tumbling, with a battery less than half full.
Its on-board computer must keep the satellite alive and useful until the ground station at Magurele can help.
Tonight is the last bench test before the flight model is closed, and the computer's firmware is yours.
The satellite runs on a three-node CAN bench: the power board with the orbit and attitude models, the radio with the ground station, and your computer.
The bench plays one orbit 110 times faster than real time; your firmware decides how to survive it.

## What to write

You write four C files, each already present with empty functions in `firmware/src/` (the headers in `firmware/include/obc_modules.h` give the exact types):

- `src/ccsds.c`: `ccsds_build` packs one telemetry packet with the 6-byte CCSDS (Consultative Committee for Space Data Systems) primary header, service byte and data, advancing the 14-bit sequence count; `ccsds_parse` parses a header and checks that the length field agrees with the number of bytes.
- `src/telecommand.c`: `tc_check` judges one 20-byte telecommand, performs the checks in the required order, fills the answer fields, and returns the answer code.
- `src/modes.c`: `modes_step` runs the SAFE, DETUMBLE and NOMINAL mode machine with debounce and hysteresis; `modes_switches` returns the switch request for a mode, sun state and planner decision.
- `src/housekeeping.c`: `hk_fill` writes the 10 bytes of a housekeeping packet that follow the service byte (packet bytes 7 to 16) from the latest inputs, the current mode and the last accepted telecommand counter.

The other files in `firmware/` are given files. You may read them but the grader puts its own copies back before every build: `main.c` (the 50 ms loop), `bench.c` (CAN, radio link and MRAM drivers), `hmac_sha256.c`, `crc32.c`, and the given level 1 `planner.c`, `record.c` and `fault.c`. The given `planner.c`, `record.c` and `fault.c` are already wired into `main.c` and stay as they are until level 2. Do not change the interfaces in `include/obc_modules.h` or `include/obc_bench.h`.

## The bench and the orbit

One bench second is 110 s of orbit. A 95-minute orbit takes 51.8 s: 36.8 s of sun and 15.0 s of eclipse. Only the battery, the sun and eclipse are compressed; packets, timeouts, telecommands and faults run in bench time. The bench starts in eclipse, tumbling, with a reported state of charge of 43.0 to 44.5 %. The given `main.c` starts the computer in DETUMBLE (mode 1). A level 1 run is 54 to 56 s long and ends 9.4 s after the second eclipse begins.

## CAN messages

The bus is CAN at 500 kbit/s, standard 11-bit ids, DLC 8 bytes, little-endian signals unless a packet layout below says big-endian.

| Id | From | Period | Layout |
|---|---|---|---|
| 0x100 EPS_STATUS | power board (EPS, electrical power system) | 100 ms | byte 0: gauge state of charge in 0.5 % units (u8); byte 1: bits 0 sun, 1 ADCS, 2 HEATER, 3 PAYLOAD; byte 2: payload power in 0.1 W (u8); byte 3: array power in 0.1 W (u8); rest 0 |
| 0x101 ORBIT | power board | 500 ms | bytes 0-1: seconds to the next eclipse entry in 0.1 s units (u16 little-endian); bytes 2-3: seconds to the next eclipse exit in 0.1 s units (u16 little-endian); rest 0 |
| 0x110 ADCS_RATE | power board, for the ADCS (attitude determination and control system) | 100 ms | bytes 0-1: body rate in 0.01 deg/s (u16 little-endian); byte 2: counter (u8); rest 0 |
| 0x200 OBC_SWITCH | your computer | on change and every 500 ms | byte 0: bits 0 ADCS, 1 HEATER, 2 PAYLOAD, rest 0; the board keeps the last request |
| 0x300, 0x301 | radio to computer | event | telecommand link frames: header `msg_id, len, n_data, 0xA5, 0x5A, 0, 0, 0`; data frame `j`: `msg_id, j, 5 payload bytes, 0x5A` |
| 0x310, 0x311 | computer to radio | event | telemetry link frames: same layout, header `msg_id, len, n_data, 0xA5, 0x5A, 0, 0, 0`, data frame `j`: `msg_id, j, 5 payload bytes, 0x5A` |

The link sends a packet in 5 frames at least 2 ms apart: the radio's receive FIFO holds three frames and the bus model has no bit time. An even number of standard CAN filters is required: an unused half of a filter bank of `CAN.LabSTMCAN` takes every frame. The given `bench.c`, `link_rx` and `link_tx` already handle these rules; keep them if you change a driver.

## Packet layouts

Every packet is a 6-byte CCSDS primary header followed by a data field. Big-endian means the most significant byte first.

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

## Rules your computer must obey

| Id | Rule | Limit or value |
|---|---|---|
| R1 | Housekeeping packet period | 1 s +- 0.1 s (100 ms jitter); at least 90 % of the expected packets must exist |
| R2 | Packet header and sequence count | exact: version 0, type 0, APID 0x02A, sequence flags 3, count +1 modulo 16384 over all packets and a wrap inside the run, length field = data bytes - 1 |
| R3 | Housekeeping values | every field equals a value a unit sent within the last 300 ms; a silent unit's repeated last value is not aged past its report chain; a value that differs from the newest report is aged from the first report that differs from it; a value never sent fails. The timeline just below the rule table works R3's own example. |
| R4 | ACK for every telecommand | within 250 ms of the command reaching the radio; a stray ACK with an unseen counter fails |
| R5 | Answer codes | exact, checked in the order of the section above; a bad MAC and a bad counter must give code 3; code 1 length, 2 APID, 3 MAC, 4 counter, 5 opcode, 6 refused, 0 accepted |
| R6 | Counter window | last accepted + 1 to last accepted + 64, both ends inclusive; replay of last, last + 65 and older are refused with code 4 |
| R7 | SAFE trip | any mode enters SAFE when reported state of charge is below 40.0 % (u8 < 80), within 400 ms; 40.0 % (u8 80) stays, 39.5 % (u8 79) trips; ADCS and payload switch off, the heater follows the mode table |
| R8 | Leave SAFE | only by an accepted SET_MODE DETUMBLE at reported state of charge 55.0 % or more (u8 >= 110); 54.5 % is refused with code 6; ADCS returns within 500 ms of the accepted command |
| R9 | Mode from body rate | DETUMBLE to NOMINAL after 10 consecutive reports below 2.00 deg/s (u16 < 200); NOMINAL to DETUMBLE after 3 consecutive reports above 5.00 deg/s (u16 > 500); exactly 2.00 is not below and exactly 5.00 is not above; act within 500 ms |
| R10 | Switches follow the mode table | within 500 ms of a mode or sun change; table below |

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

Energy numbers of the bench (used at level 2): battery 7.6 to 8.4 Wh; array 4.2 to 4.8 W in sun; base load 0.90 W, ADCS 0.70 W, heater 0.70 W, payload 4.00 W, each +-4 %; gauge error +-1 %. One eclipse in NOMINAL costs up to 14.4 % of the battery. With the payload on, the array gives less than the loads (4.2 to 4.8 W against 5.4 to 5.8 W).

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

A red build or red host suite ends the run before the bench starts; the other checks are written as not run. A run whose instrument failed is void (exit 3) and counts neither for nor against; repeat it. A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays far below that. A run may use 320 s of processor time of the emulator. A run stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address. A situation a check needed that never occurred fails that check with its reason; it is not skipped. What your computer prints on its debug UART is shown but never read by a check.

When your program resets the chip, it starts again from the beginning from flash. The two trusted nodes and the CAN bus go on meanwhile, as they do on the real node; the reset clears the chip's RAM (the 256 KiB SRAM and the 64 KiB CCM) and keeps the flash and the MRAM.

## How to run

Edit the files in `firmware/src/`. Start the IDE with `./run.sh up --build ide` and open `http://localhost:8443`; the task panel shows this statement, the results panel shows `output/report.html` after each run. Set `CS_SEED` to replay a drawn seed (the grader prints the seed of every run); leave it unset to draw a new one. The run leaves `output/results.json`, `output/report.html`, `output/host_tests.log` and the trusted logs `bus.log`, `radio.log` and `driver.log` for inspection. The host suite has no command of its own: it runs first in every run, and a run whose host suite is red ends there, in about half a minute, before the bench starts; a red line names the call and what your function returned. A full run with the bench takes one to two minutes at level 1.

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
- **Hysteresis**: different thresholds for leaving and returning to a state (40.0 % to enter SAFE, 55.0 % to leave; 2.00 and 5.00 deg/s for the rate counts).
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
- **Latch-up**: a payload fault at 6.4 W cleared by switching the payload off; used at level 2.
- **Planner**: the level 2 function that decides whether the payload may run in sun.
- **Record**: the two MRAM copies of the OBC state kept over a power cut, with generation and CRC at level 2.
- **Generation**: the record copy's version counter; the higher one is the newer copy at level 2.
- **Transient**: a short normal change of a value, at level 2 the inrush, that must not switch the payload off.
- **Inrush**: the two 4.5 W reports 0.2 s after every payload switch-on at level 2.
- **Power cut**: a reset of the OBC with its RAM lost, used at level 2.
- **Framework**: the bench runs your firmware on Renode with three STM32F4 machines; Renode is the emulator.
- **Bench time / virtual time**: the emulated clock; one bench second is 110 s of orbit. Packet periods, timeouts, telecommands and faults run in bench time.
- **Forge / forged command**: a telecommand with a wrong MAC or another authentication failure; it must not move the last accepted counter.
- **Frame**: one CAN message (11-bit id, DLC 8 data bytes); a malformed frame has a wrong length, extended id or remote bit.
- **Mode table**: the table of ADCS, heater and payload states for SAFE, DETUMBLE and NOMINAL.
- **Switch request**: the 0x200 frame your computer sends to ask the power board to set the ADCS, heater and payload switches.
- **UART**: the serial debug output of the OBC (`obc.log`); shown to you and never read by a check.
- **ADC**: analog-to-digital converter, unused by the checks; see ADCS for the attitude unit.

## Discussion questions

1. Why must the code be checked in the order length, APID, MAC, counter, opcode? What could an attacker do if the counter check came before the MAC check?
2. The counter window is 64 commands wide. Why a window and not just last + 1, and what goes wrong with a window of 1 or of 100000?
3. Why does the bench check the values the trusted power board sent instead of trusting the values your housekeeping packet reports about itself?