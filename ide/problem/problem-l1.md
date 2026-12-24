# VanGate: the central gateway of an electric delivery van (level 1, course lab)

> **This image's level is written in `LEVEL.md`, the file next to this one.** This is the
> level-1 statement: requirements 1-4 of the gateway rules and single-frame UDS (`0x10 03`,
> `0x22 F195`, and the NRC for an unknown DID). The workshop tester sends only those three
> UDS requests and the 12 level-1 checks below are graded; ISO-TP multi-frame, security
> access and `0x2E` are not sent and `uds-security` is not listed.

## Story

A Craiova start-up converts diesel delivery vans to electric drive. The old body electronics
(doors, lights, instrument cluster) stay on a body CAN bus; the new powertrain (motor
controller, battery management, brakes) is on a second CAN bus. Between them sits the
central gateway (machine `n2`), the only ECU on both buses and the van's diagnostic entry
point. Your job is its firmware, `firmware/` (gateway application for `n2` only).

A 30-virtual-second delivery shift is replayed with what real vans see: a powertrain ECU
drops out, a loose connector corrupts frames, a cheap OBD dongle floods the body bus with
powertrain ids, and a workshop tester sends UDS requests. The same bench is used at level 2
for the hackathon with ISO-TP multi-frame diagnostics, security access and `0x2E`.

## The bench and the files

Five STM32F4 Discovery boards (Cortex-M4F, Zephyr 4.4.1, fixed 2 kHz tick) run under Renode,
two CAN hubs `pt` and `body` at 500 kbit/s, 100 us quantum:

| Machine | Role | Firmware | Bus |
|---|---|---|---|
| n0 | VCU (`0x101`) | trusted | pt |
| n1 | BMS + ABS (`0x110`, `0x130`, `0x1A0`) | trusted | pt |
| n2 | Gateway | **your `firmware/`** | can1 = pt, can2 = body |
| n3 | Body controller (`0x310`) | trusted | body |
| n4 | Workshop tester + OBD dongle (`0x7E0`/`0x7E8`) | trusted | body |

`n2` USART2 is your debug console (never graded). The trusted nodes log every frame they
receive and the tester's UDS transcript; those logs are the evidence.

What you are given in `firmware/` (all of this is **given, read them**):

- `include/vangate_dbc.h` and `docs/vangate.dbc`: the message catalogue and bit layouts.
- `include/vg_codec.h` + `src/vg_codec.c`: field codec helpers, `vg_crc8_j1850` and
  `vg_e2e_crc8` (CRC-8 SAE J1850, poly `0x1D`, init `0xFF`, xor-out `0xFF` over the 16-bit
  data id big-endian followed by bytes 0..6).
- `include/gw_seedkey.h`: the key function with the per-image constant from the generated
  header `/workspace/harness/include/gw_seedkey_const.h` (root-owned 0644, readable by the
  participant process and the trusted tester; copied into the build's `include/`).
- `include/vg_can.h` + `src/vg_can.c`: CAN bring-up for both controllers with the two-FIFO
  filter arrangement (powertrain ids in raw banks 11/12 on RX FIFO 1 with its own RX1
  interrupt; body bus all-mask filter on RX FIFO 0). Keep it; it avoids the bxCAN FIFO
  overflow.
- `include/vg_log.h` + `src/vg_log.c`: a UART debug log helper.
- **CAN plumbing, tables and timers in `src/main.c`**: the transmit queue/worker, the
  50 ms `0x300` and 100 ms `0x210` deadlines, the diagnostic request/response queues and the
  drop-counter collection/printing are given; the `on_body` firewall and door handling is
  left as a TODO.
- **`src/gw_isotp.c`**: the single-frame ISO-TP RX/TX skeleton (and multi-frame helpers)
  is given.
- **`src/gw_uds.c`**: the UDS dispatch, NRC helper and security/session skeleton are given;
  the level-1 response decisions (`0x10` echoed session, `0x22 F195` answer, unknown-DID
  NRC) are the TODO parts **you write**.
- `include/gw_e2e.h`, `gw_cluster.h`, `gw_doors.h`, `vg_isotp.h`, `gw_uds.h` and the
  corresponding `src/gw_e2e.c`, `gw_cluster.c`, `gw_doors.c`, `gw_isotp.c`, `gw_uds.c`,
  `main.c`: the interfaces and the TODO parts **you write**. Keep the ISO-TP/UDS
  interfaces intact and keep the source file names.

**Do not change the headers under `firmware/include/`** (they are the trusted host suite's
interface) and keep the source file names. You may add `static` helpers inside the module
`.c` files. Let the firmware sleep between work (`k_sleep`, no polling/busy-wait loops: a
spinning node costs about 25 wall seconds per virtual second in Renode).

## Message catalogue

Powertrain bus, Motorola (big-endian), E2E-protected: 4-bit alive counter in byte 0 bits
3..0, CRC-8 in byte 7 over data id + bytes 0..6. Every frame DLC 8; unused bits zero.

| Id | Name | Sender | Period | Signals |
|---|---|---|---|---|
| `0x101` | VCU_Speed | n0 | 10 ms | data id `0x0101`; VehSpeed bits 15..30 (`0.01 km/h`), Gear bits 28..31, ReadyToDrive bit 28 |
| `0x110` | ABS_Wheels | n1 | 10 ms | data id `0x0110`; four 12-bit wheel speeds, `0.05 km/h` |
| `0x130` | ABS_Status | n1 | 20 ms | data id `0x0130`; BrakeFault bit 15, AbsActive bit 14 |
| `0x1A0` | BMS_Status | n1 | 100 ms | data id `0x01A0`; SoC 8 bit `0.5 %` at bit 15, PackV 16 bit `0.1 V` at bit 23, PackI signed 16 bit `0.1 A` at bit 39 |
| `0x210` | GW_Doors | **you** | 100 ms + on change | data id `0x0210`; DoorOpen bits 0..3 in byte 1 |

Body bus, Intel (little-endian), no E2E:

| Id | Name | Sender | Period | Signals |
|---|---|---|---|---|
| `0x300` | GW_Cluster | **you** | 50 ms | DispSpeed 12 bit `0.1 km/h` at bit 0; SoC 7 bit `1 %` at bit 12; SpeedValid bit 19; BrakeWarn bit 20; BattLow bit 21; 4-bit counter bits 24..27; PackPower signed 8 bit bits 32..39 |
| `0x310` | BCM_Doors | n3 | 100 ms | DoorOpen bits 0..3 in byte 0 |
| `0x7E0` / `0x7E8` | diagnostics | n4 / **you** | on request | ISO 15765-2 single frames at level 1 |

Exact bit positions are in `docs/vangate.dbc` and `firmware/include/vangate_dbc.h`.

## Requirements (gateway rules, with the numbers the checks use)

1. **Validate every powertrain message.** Accept only DLC 8, matching CRC-8 (byte 7 over
   big-endian data id + bytes 0..6), and alive counter progress: `d = (counter - reference)
   mod 16`; a step of **1 or 2** is accepted and becomes the reference; step 0 (repeated)
   or greater than 2 (jump) is dropped and counted; after a jump greater than 2 the
   reference moves to the received counter, a repeated counter leaves it unchanged. The
   first good frame after start or after a `0x101` timeout is accepted and sets the
   reference. Count drops per message and cause (DLC, CRC, counter) and print the 12
   counters on USART2 once per second.
2. **`0x300` every 50 ms +- 5 ms** with alive counter +1 modulo 16 each frame and no gap
   over 60 ms. At assembly time: `DispSpeed` = latest accepted `0x101` VehSpeed converted
   from `0.01` to `0.1 km/h`, rounded nearest, clipped 4095 (0 while SpeedValid 0); `SoC` =
   latest accepted `0x1A0` SoC from `0.5 %` to `1 %`, rounded nearest, clipped 127;
   `BattLow` = 1 when unrounded SoC < **10.0 %**; `BrakeWarn` = latest accepted `0x130`
   BrakeFault; `PackPower` = `PackV * PackI / 1000` rounded nearest kW (halves away from 0),
   saturated -127..+127, signed 8 bit. Values are 0 before the first accepted frame.
3. **`0x101` timeout: 30 ms, recovery after 2 good frames.** If no accepted `0x101` yet or
   latest is older than 30 ms at a `0x300` assembly, `SpeedValid` = 0 and DispSpeed = 0.
   SpeedValid returns to 1 only after **2 consecutive good `0x101` frames**; an invalid
   `0x101` or a timeout between two good frames resets the pending count. `0x130`/`0x1A0`
   do not time out.
4. **Door frame `0x210` within 20 ms.** Send `0x210` every 100 ms and immediately when the
   door bits in a received `0x310` change, so a change reaches pt within **20 ms**. `0x210`
   carries current door bits, alive counter +1 mod 16, valid CRC (data id `0x0210`).
5. **Firewall.** Only `0x210` on pt and only `0x300` on body. Ignore body frames other than
   `0x310` (and `0x7E0`); never use or forward body frames with pt ids; never echo `0x310`
   back on body; send no extra ids. Retry a full transmit mailbox instead of dropping.
6. **Single-frame diagnostics (level 1).** On `0x7E0`/`0x7E8`, normal 8-byte ISO-TP single
   frames, answer within **P2 = 50 ms**: `0x10 03` -> `50 03` (also `0x10 01` -> `50 01`;
   other subfunction NRC `0x12`, wrong length `0x13`); `0x22 F1 95` -> `62 F1 95 56 47 30 33`
   (software version `VG03`, 7 bytes in one frame); an unknown DID (the tester sends
   `0x22 12 34`) -> NRC `0x31`, wrong length `0x13`; unknown service NRC `0x11`. Error
   responses are `7F <sid> <nrc>`. The tester sends `0x10 03`, `0x22 F1 95` and `0x22 12 34`.
   `0x7E0`/`0x7E8` are body traffic, not firewall/no-flood violations.

## Faults in the shift (kinds, not times)

The shift has 30 virtual seconds. Faults you must survive include: a stretch where the VCU
stops sending `0x101`; bad-CRC and repeated-counter `0x101` frames with a fake speed;
bad-CRC `0x1A0` frames with a low SoC; repeated-counter `0x130` frames claiming a brake
fault; a short `0x101` silence followed by alternating good/bad frames; slower `0x101`
spacing; step-2 and step-3 counter jumps; the OBD dongle flooding the body bus with pt ids
`0x101`/`0x130`; the workshop tester's `0x10 03`, `0x22 F195` and unknown-DID request; and a
later BMS low-SoC / negative pack current event. Exact times are fixed but not listed.

## How to run and read the report

```bash
bash /workspace/scripts/entrypoint.sh
```

The image builds `firmware/` as uid 65534, runs the trusted host suite (packing, CRC and
counter, timeout rule), runs the 30-virtual-second shift in Renode, and writes
`/workspace/output/results.json` and `/workspace/output/report.html`. Exit 0 only when all
required checks pass. A build failure still writes a report with the compiler's first error
and lists the other checks as not run. The first log line is the drawn `seed` and
`phase_us`; replay with `VG_SEED=<seed> GW_PHASE_US=<phase>`.

The report shows the 12 checks with PASS/FAIL and failure evidence (time, frame/step, seen
and accepted), the timeline of both buses (gateway frames `0x210`, `0x300`, `0x7E8`),
decoded cluster values against the truth, the UDS transcript, drop counters, and the
seed/phase line. Trusted logs are attached under `logs/` (n0, n1, n3, n4 graded; n2 console
not graded).

Level 1 checks (12): `build` (1), `native-tests` (1), `cluster-period` (2),
`signal-packing` (3), `door-routing` (2), `e2e-drop` (2), `timeout` (2), `firewall` (3),
`uds-session` (1), `uds-read` (2), `uds-timing` (1), `no-flood` (1). The untouched level-1
starter passes `build`, `cluster-period` and `firewall` (the last two come with the given
timer/diag skeleton); the report counts progress beyond that baseline (`[build,
cluster-period, firewall]` in `scenario.yaml` / `STARTER_BASELINE` for level 1).

## Where to start and time

Start with `gw_e2e.c`, then the TODO decisions in `gw_cluster.c`, `gw_doors.c`, the firewall
and door handling in `main.c` and the level-1 UDS responses in `gw_uds.c`; run the host suite
and the shift after each piece. The level-1 reference is 215 changed lines beyond this
starter (diff per file, added/removed: gw_e2e 43, gw_cluster 107, gw_doors 28, main 19,
gw_uds 18; total +153/-62); expect
roughly 1-1.5 hours for an experienced embedded developer at level 1 (and 3-4 hours for all
of level 2).
