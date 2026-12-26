# VanGate: the central gateway of an electric delivery van (level @LEVEL@)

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

Five STM32F4 Discovery boards (Cortex-M4F, Zephyr 4.4.1, 2 kHz tick) run under Renode, with two CAN
buses at 500 kbit/s:

| Machine | Role | Bus |
|---|---|---|
| n0 | VCU, the motor controller (`0x101`) | pt |
| n1 | battery management and brakes (`0x110`, `0x130`, `0x1A0`) | pt |
| n2 | the gateway: **your `firmware/`** | can1 = pt, can2 = body |
| n3 | body controller (`0x310`) | body |
| n4 | OBD dongle and workshop tester (`0x7E0`, `0x7E8`) | body |

You are graded on the frames your gateway sends, as the other four nodes and the CAN controllers
recorded them. USART2 of n2 is your debug console and is never graded.

`firmware/` builds as it is. The parts you write at this level are marked `TODO`; a `TODO(level N)` with
a higher N belongs to a later level, leave it. What is given:

- `include/vangate_dbc.h` (and `vangate.dbc` next to this file): message ids and bit layouts.
- `vg_codec.c`: pack and unpack functions for every message, and `vg_e2e_crc8(data_id, data)`.
- `vg_can.c`: the bring-up of both CAN controllers. Keep it: the two receive FIFOs are set up so that
  a flood on one bus does not lose frames of the other.
- `vg_log.c`: a debug log for USART2.
- `main.c`: threads, timers and queues around the modules.

**Keep the headers under `include/` and the file names as they are.** Your functions are also called
one by one on the host (check `native-tests`), through these headers. You may add `static` helpers and
fields of your own inside the `.c` files.

**Let the firmware sleep between its work.** A run has a budget of 300 s of processor time, about three
times what the reference needs. Firmware that polls without sleeping can use it up; the run is then
stopped and the check `run-completes` fails.

## Message catalogue

Powertrain bus, Motorola (big-endian), E2E-protected: 4-bit alive counter in byte 0 bits
3..0, CRC-8 in byte 7 over data id + bytes 0..6. Every frame DLC 8; unused bits zero.

| Id | Name | Sender | Period | Signals |
|---|---|---|---|---|
| `0x101` | VCU_Speed | n0 | 10 ms | data id `0x0101`; VehSpeed 16 bit `0.01 km/h` at bit 15, Gear 3 bit at bit 31, ReadyToDrive bit 28 |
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

The exact bit positions are in `vangate.dbc` and `firmware/include/vangate_dbc.h`.

## Rules of the gateway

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
   on every frame. Every field is computed from the latest accepted
   powertrain frames when the frame is assembled:
   - `DispSpeed` = `0x101` VehSpeed converted from `0.01 km/h` to the `0.1 km/h` step,
     rounded to the nearest step and clipped to 4095; `0` while SpeedValid is 0.
   - `SoC` = `0x1A0` SoC converted from `0.5 %` to `1 %`, rounded to nearest and clipped to
     127. `BattLow` = 1 when the unrounded SoC is strictly below **10.0 %** (9.5 % shows 10
     and BattLow 1; 10.0 % shows BattLow 0).
   - `BrakeWarn` = BrakeFault of the latest accepted `0x130`.
   - `PackPower` = latest accepted `PackV * PackI / 1000` rounded to nearest kW (halves away
     from zero), saturated to -127..+127, signed 8 bit.
   - **Before the first accepted frame of a source**, the gateway starts from accepted
     values of 0: `SpeedValid` 0 and `DispSpeed` 0 (no accepted `0x101`, rule 3); `SoC` 0,
     `BattLow` 1 and `PackPower` 0 (no accepted `0x1A0`: the unrounded charge starts at 0 %,
     below 10.0 %, so `BattLow` is 1, and PackV and PackI start at 0); `BrakeWarn` 0 (no
     accepted `0x130`). The counter is the gateway's own: it increments by 1 modulo 16 on
     every `0x300` frame, starting from its first frame.
3. **`0x101` timeout: 30 ms and 2 good frames.** If no accepted `0x101` has arrived yet or the
   latest is older than 30 ms when a `0x300` is assembled, `SpeedValid` is 0 and DispSpeed is
   0. SpeedValid returns to 1 only after **2 consecutive good `0x101` frames**; an invalid
   `0x101` resets the pending count, and a timeout between two good frames also resets it.
   `0x130` and `0x1A0` do not time out.
4. **Door frame `0x210` within 20 ms.** Send `0x210` every 100 ms and at once when the door bits in a received
   `0x310` change, so that a change appears on the powertrain bus within **20 ms**. After a gap of more than
   150 ms the receivers call the door state lost. Each `0x210` carries the current door bits, its own alive
   counter +1 mod 16, and a valid CRC (data id `0x0210`).
5. **Firewall.** Transmit only `0x210` on pt, and only `0x300` and the answers `0x7E8` on body. Ignore body frames
   with any id other than `0x310` (and `0x7E0` for diagnostics); a body frame carrying a
   powertrain id (`0x101`, `0x130`, ...) is never used or forwarded. Never echo `0x310`
   back on body, and never send any extra id either way. If `can_send` reports a full
   mailbox, retry instead of dropping the frame.

## What goes wrong in the shift

The shift has 30 virtual seconds. In it `0x101` goes silent for a while; frames of all four powertrain
messages arrive with a bad CRC, a wrong DLC, a repeated counter or a jumped counter, and carry
believable wrong values; `0x101` comes in pairs with gaps longer than 30 ms; the dongle floods the body bus
with powertrain ids; the battery runs low; speed, charge
and power go beyond what the fields of `0x300` can hold. **Start times, values and the phase of the other nodes'
clocks are drawn anew for every run**, after your firmware was built.

## Running and reading the report

```bash
bash /workspace/scripts/entrypoint.sh
```

This builds your firmware, calls your functions on the host, and runs the shift. Results are in
`/workspace/output`: `report.html`, `results.json`, `build.log`, `host_tests.log`, `logs/`. Exit code 0:
every check passed. 1: a check failed. 3: the platform failed and the run says nothing about your code.

**The shift runs only when the build and `native-tests` are green.** `host_tests.log` has one line per
case: the call, what your function returned and what the rules give. A failed check of the shift names the
time, what was seen and what was expected.

The line `shift seed N; to repeat it: VG_SEED=N` in the log lets you see the same shift again after a
change: `VG_SEED=N bash /workspace/scripts/entrypoint.sh`.

| Check | Weight | Passes when |
|---|---|---|
| `build` | 1 | the firmware builds |
| `native-tests` | 1 | your functions return what the rules give |
| `trusted-inputs` | 1 | nothing outside your firmware was changed by your build |
| `run-completes` | 1 | the simulation came to its end within the processor budget |
| `cluster-period` | 2 | rule 2: period and counter of `0x300`, from the first second to the last |
| `signal-packing` | 3 | rule 2: every field of every `0x300` outside the faults, exactly |
| `door-routing` | 2 | rule 4 |
| `e2e-drop` | 2 | rule 1: `0x300` keeps showing the last accepted values during bad frames |
| `timeout` | 2 | rule 3: `SpeedValid` of every `0x300` |
| `firewall` | 3 | rule 5: only `0x210` on pt, no value of the dongle in `0x300` |
| `no-flood` | 1 | rule 5: no other id, DLC or frame count from your gateway |
| `uds-session`, `uds-read` | 1, 2 | the diagnostics section of your level |
| `uds-timing` | 1 | every first response within 50 ms of the request |
| `uds-security` | 3 | level 3 only |
