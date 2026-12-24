# VanGate: the central gateway of an electric delivery van (level 2)

> **This image's level is written in `LEVEL.md`, the file next to this one.** This statement
> documents level 2 (the hackathon, all 13 checks). On a level-1 image only the 12 checks of
> `problem-l1.md` apply and the workshop tester sends only `0x10 03`, `0x22 F195` and an
> unknown-DID request.

## Story

A Craiova start-up converts diesel delivery vans to electric drive. The old body electronics
(doors, lights, instrument cluster) stay on a body CAN bus; the new powertrain (motor
controller, battery management, brakes) is on a second CAN bus. Between them sits the
central gateway (machine `n2`): the only ECU on both buses and the van's diagnostic entry
point. Your job is its firmware, `firmware/` (gateway application for `n2` only).

A 30-virtual-second delivery shift is replayed with what real vans see: a powertrain ECU
drops out for a moment, a loose connector corrupts frames, a cheap OBD dongle floods the
body bus with powertrain ids, and a workshop tester unlocks the gateway with seed and key.

## The bench and the files

Five STM32F4 Discovery boards (Cortex-M4F, Zephyr 4.4.1, fixed 2 kHz tick) run under Renode,
two CAN hubs `pt` and `body` at 500 kbit/s with a 100 us global quantum:

| Machine | Role | Firmware | Bus |
|---|---|---|---|
| n0 | VCU (motor controller, `0x101`) | trusted | pt |
| n1 | BMS + ABS (`0x110`, `0x130`, `0x1A0`) | trusted | pt |
| n2 | Gateway | **your `firmware/`** | can1 = pt, can2 = body |
| n3 | Body controller (`0x310`) | trusted | body |
| n4 | Workshop tester + OBD dongle (`0x7E0`/`0x7E8`) | trusted | body |

`n2` USART2 is your debug console (never graded). The trusted nodes log every frame they
receive on their bus and the tester's UDS transcript; those logs are the evidence.

What you are given in `firmware/`:

- `include/vangate_dbc.h` and `docs/vangate.dbc`: the message catalogue and bit layouts.
- `include/vg_codec.h` + `src/vg_codec.c`: field codec helpers, `vg_crc8_j1850` and
  `vg_e2e_crc8` (CRC-8 SAE J1850, poly `0x1D`, init `0xFF`, xor-out `0xFF` over the 16-bit
  data id big-endian followed by bytes 0..6).
- `include/gw_seedkey.h`: the key function `gw_seedkey_compute(seed)`. The constant
  `GW_KEY_CONST` is drawn at image build and lives in the generated header
  `/workspace/harness/include/gw_seedkey_const.h` (root-owned, mode 0644, readable by the
  participant process and by the trusted tester; it is copied into the build's `include/`
  before compiling). The algorithm is: `x = (seed * 0x6B43A9B5) ^ 0x9E3779B9; x ^= x >> 15;
  key = x + GW_KEY_CONST` (all 32-bit unsigned).
- `include/vg_can.h` + `src/vg_can.c`: CAN bring-up for both controllers with the two-FIFO
  filter arrangement (powertrain ids in raw filter banks 11/12 on RX FIFO 1 with its own
  RX1 interrupt; body bus all-mask filter on RX FIFO 0). Do not rediscover the bxCAN FIFO
  overflow; keep this setup.
- `include/vg_log.h` + `src/vg_log.c`: a UART debug log helper.
- `include/gw_e2e.h`, `gw_cluster.h`, `gw_doors.h`, `vg_isotp.h`, `gw_uds.h` and the
  corresponding `src/gw_e2e.c`, `gw_cluster.c`, `gw_doors.c`, `gw_isotp.c`, `gw_uds.c`,
  `main.c`: the interfaces and the TODO parts **you write**.

**Do not change the headers under `firmware/include/` (the function signatures and structs
are the trusted host suite's interface) and keep the source file names.** You may add
`static` helpers inside the module `.c` files. Keep the CAN setup and let the firmware
sleep between work (`k_sleep`, no busy-wait/polling loops: a spinning node costs about 25
wall seconds per virtual second in Renode).

## Message catalogue

Powertrain bus, Motorola (big-endian), E2E-protected: 4-bit alive counter in byte 0 bits
3..0, CRC-8 in byte 7 over data id + bytes 0..6. Every frame DLC 8; unused bits zero.

| Id | Name | Sender | Period | Signals |
|---|---|---|---|---|
| `0x101` | VCU_Speed | n0 | 10 ms | data id `0x0101`; VehSpeed bits 15..30 (`0.01 km/h`), Gear bits 28..31, ReadyToDrive bit 28 |
| `0x110` | ABS_Wheels | n1 | 10 ms | data id `0x0110`; four 12-bit wheel speeds, `0.05 km/h`, packed across byte boundaries |
| `0x130` | ABS_Status | n1 | 20 ms | data id `0x0130`; BrakeFault bit 15, AbsActive bit 14 |
| `0x1A0` | BMS_Status | n1 | 100 ms | data id `0x01A0`; SoC 8 bit `0.5 %` at bit 15, PackV 16 bit `0.1 V` at bit 23, PackI signed 16 bit `0.1 A` at bit 39 |
| `0x210` | GW_Doors | **you** | 100 ms + on change | data id `0x0210`; DoorOpen bits 0..3 in byte 1 (driver, passenger, sliding, rear) |

Body bus, Intel (little-endian), no E2E:

| Id | Name | Sender | Period | Signals |
|---|---|---|---|---|
| `0x300` | GW_Cluster | **you** | 50 ms | DispSpeed 12 bit `0.1 km/h` at bit 0; SoC 7 bit `1 %` at bit 12; SpeedValid bit 19; BrakeWarn bit 20; BattLow bit 21; 4-bit counter at bits 24..27; PackPower signed 8 bit at bits 32..39 |
| `0x310` | BCM_Doors | n3 | 100 ms | DoorOpen bits 0..3 in byte 0 |
| `0x7E0` / `0x7E8` | diagnostics | n4 / **you** | on request | ISO 15765-2 physical addressing |

The exact bit positions are in `docs/vangate.dbc` and `firmware/include/vangate_dbc.h`.

## Requirements (gateway rules, with the numbers the checks use)

1. **Validate every powertrain message.** Accept a frame only if DLC is 8, its CRC matches
   (byte 7 = CRC-8 over the big-endian data id and bytes 0..6), and its alive counter
   progresses. Let `d = (counter - reference) mod 16`; a step of **1 or 2** is accepted and
   becomes the reference. A step of 0 (repeated) or greater than 2 (jump) is dropped and
   counted; after a jump greater than 2 the reference moves to the received counter, a
   repeated counter leaves the reference unchanged. The first good frame after start or
   after a `0x101` timeout is accepted without comparing and sets the reference. Count
   discarded frames per message and cause (DLC, CRC, counter); print the 12 counters on
   USART2 once per second.
2. **Cluster frame `0x300` every 50 ms +- 5 ms.** Its alive counter increments by 1 modulo 16
   on every frame and no gap exceeds 60 ms. Every field is computed from the latest accepted
   powertrain frames when the frame is assembled:
   - `DispSpeed` = `0x101` VehSpeed converted from `0.01 km/h` to the `0.1 km/h` step,
     rounded to the nearest step and clipped to 4095; `0` while SpeedValid is 0.
   - `SoC` = `0x1A0` SoC converted from `0.5 %` to `1 %`, rounded to nearest and clipped to
     127. `BattLow` = 1 when the unrounded SoC is strictly below **10.0 %** (9.5 % shows 10
     and BattLow 1; 10.0 % shows BattLow 0).
   - `BrakeWarn` = BrakeFault of the latest accepted `0x130`.
   - `PackPower` = latest accepted `PackV * PackI / 1000` rounded to nearest kW (halves away
     from zero), saturated to -127..+127, signed 8 bit.
   - before any accepted `0x1A0`/`0x130`, those values are 0.
3. **`0x101` timeout: 30 ms and 2 good frames.** If no accepted `0x101` has arrived yet or the
   latest is older than 30 ms when a `0x300` is assembled, `SpeedValid` is 0 and DispSpeed is
   0. SpeedValid returns to 1 only after **2 consecutive good `0x101` frames**; an invalid
   `0x101` resets the pending count, and a timeout between two good frames also resets it.
   `0x130` and `0x1A0` do not time out.
4. **Door frame `0x210` within 20 ms.** Send `0x210` every 100 ms and immediately when the
   door bits in a received `0x310` change, so a change appears on the powertrain bus within
   **20 ms**. Each `0x210` carries the current door bits, its own alive counter +1 mod 16,
   and a valid CRC (data id `0x0210`).
5. **Firewall.** Transmit only `0x210` on pt and only `0x300` on body. Ignore body frames
   with any id other than `0x310` (and `0x7E0` for diagnostics); a body frame carrying a
   powertrain id (`0x101`, `0x130`, ...) is never used or forwarded. Never echo `0x310`
   back on body, and never send any extra id either way. If `can_send` reports a full
   mailbox, retry instead of dropping the frame.
6. **Diagnostics: UDS over ISO 15765-2, `0x7E0` -> `0x7E8`** (8-byte normal addressing,
   SF/FF/FC/CF, 12-bit length to 4095 bytes; response pending `0x78` if the first response
   needs more than **P2 = 50 ms**):
   - `0x10` SessionControl: `01` default, `03` extended; other subfunction NRC `0x12`, wrong
     length `0x13`; response `50 <sub>`. The extended session returns to default after
     **S3 = 5 s** without a diagnostic request.
   - `0x22` ReadDataByIdentifier: `F190` returns the 17-byte VIN `WGATEVAN000000001` as a
     multi-frame response; `F195` returns the 4-byte software version `VG03` (one single
     frame, 7 bytes); `D001` returns the 12 R1 drop counters (messages `0x101`, `0x110`,
     `0x130`, `0x1A0` in that order, each `dlc`, `crc`, `counter` as big-endian uint32, 48
     bytes, multi-frame); unknown DID NRC `0x31`, wrong length `0x13`.
   - `0x27` SecurityAccess: subfunction `01` returns a 32-bit seed drawn per request from the
     run seed written by the shift (xorshift32 stream: `state ^= state<<13; state ^= state>>17;
     state ^= state<<5`, seeded with the run seed or `0x9E3779B9` if zero); subfunction `02`
     sends the 32-bit key big-endian, `gw_seedkey_compute(seed)`. A wrong key gets NRC `0x35`,
     the **3rd wrong key** gets NRC `0x36` and starts a **2 s lockout**; a seed request during
     the lockout gets NRC `0x37`; the correct key answers `67 02` and unlocks.
   - `0x2E` WriteDataByIdentifier `D010` (2-byte speed offset, bytes big-endian): only in
     the extended session and unlocked. Default session -> NRC `0x7F`; localized/extended but
     locked -> NRC `0x33`; unknown DID -> `0x31`; wrong length -> `0x13`; success `6E D0 10`.
   - Unknown service -> NRC `0x11`. Multi-frame responses must wait for the tester's flow
     control (`30 BS STmin`; the tester sends BS = 0, STmin = 5 ms) and keep at least STmin
     between consecutive frames. `0x7E0`/`0x7E8` are body traffic, not firewall/no-flood
     violations.

## Faults in the shift (kinds, not times)

The shift has 30 virtual seconds. Faults you must survive include: a stretch where the VCU
stops sending `0x101`; bad-CRC and repeated-counter `0x101` frames carrying a fake speed;
bad-CRC `0x1A0` frames with a low SoC; repeated-counter `0x130` frames claiming a brake
fault; a short `0x101` silence followed by alternating good/bad frames; slower `0x101`
spacing; step-2 and step-3 counter jumps; the OBD dongle flooding the body bus with pt ids
`0x101`/`0x130`; a workshop session with wrong keys, lockout and a request after S3; and a
later BMS low-SoC / negative pack current event. The exact times are fixed but not listed
here.

## How to run and read the report

From a shell in the workspace:

```bash
bash /workspace/scripts/entrypoint.sh
```

The image builds your `firmware/` as uid 65534, runs the trusted host suite, runs the
30-virtual-second shift in Renode, and writes `/workspace/output/results.json` and
`/workspace/output/report.html`. The exit status is 0 only when every required check passes.
A build failure still produces a report with the compiler's first error and lists the other
checks as not run. The first log line is the drawn `seed` and `phase_us`; set
`VG_SEED=<seed> GW_PHASE_US=<phase>` to replay a run.

The report shows: the 13 checks with PASS/FAIL and the evidence for a failure (time, frame
id/data, what was seen, what was accepted); the timeline of both buses (gateway frames
`0x210`, `0x300`, `0x7E8`); decoded cluster values against the truth; the UDS transcript;
the gateway drop counters; and the seed/phase line. Trusted node logs are attached under
`logs/` (n0, n1, n3, n4 graded; n2 console not graded). `native-tests` compiles the trusted
host suite against your module sources; the same code runs in the image.

Level 2 checks (13, weights in parentheses): `build` (1), `native-tests` (1),
`cluster-period` (2), `signal-packing` (3), `door-routing` (2), `e2e-drop` (2), `timeout` (2),
`firewall` (3), `uds-session` (1), `uds-read` (2), `uds-security` (3), `uds-timing` (1),
`no-flood` (1). The untouched starter passes only `build`, so the report shows progress
beyond the starter next to the raw score.

## Where to start and time

Start with `gw_e2e.c` (CRC and counter), `gw_cluster.c` (rounding, `PackPower`, timeout and
recovery), `gw_doors.c` and the CAN callbacks/timers in `main.c`. Get `native-tests`,
`cluster-period`, `signal-packing`, `door-routing`, `e2e-drop`, `timeout`, `firewall` and
`no-flood` passing before writing `gw_isotp.c` and `gw_uds.c`; the host suite names the
first failing branch. Typical work is about 560 added lines for level 1 and about 960 lines
in total for level 2 (the reference adds them in six files plus `main.c`); at a steady
debugging pace expect roughly 3-4 hours for an experienced embedded developer at level 2
and 1.5-2 hours at level 1.
