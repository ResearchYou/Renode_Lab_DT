# VanGate: the central gateway of an electric delivery van (design spec)

Branch: `stm32f4-multi/can-body-gateway`. Image tags: `stm32f4-multi-can-body-gateway` (full)
and `...-core` (course lab). Status: spec, pending the CAN spike's last part (10d: the
gateway's CAN2, a node alone on a bus, load and cost). Sections marked **[10d]** change with
its findings.

What is already known (`factory/spikes/can-probe/README.md`, renode-factory-w10
`factory/spikes/can-bus/FINDINGS.md`):
- The stock `CAN.STMCAN` crashes on RTR and DLC-0 frames and misroutes filters. The fixed
  `LabSTMCAN.cs` delivers exactly per filter (cz-can-model5..7). Every machine needs
  `sysbus WriteDoubleWord 0x40006400 0x10000` (and 0x40006800) after `LoadELF`.
- No bit timing: a frame arrives when the sender writes its mailbox; arrival jitter is the
  quantum (100 us quantum: p95 100 us, can-10c-e1-2). `can_send` takes 0 us of firmware time.
- Two frames sent in the same virtual slot both arrive (300/300), 0-100 us apart, but there
  is **no arbitration**: the machine created first is delivered first whatever the ids
  (review probe cz-can-arb3: n0's 0x200 before n1's 0x100 in 299/300; swapped, n0's 0x100
  first in 300/300). No check may depend on id priority or on arrival order inside one
  quantum.
- The stock `stm32f4.repl` builds `can2` as the slave of `can1` (shared filter banks).

## 1. Story

A Craiova start-up converts diesel delivery vans to electric drive. The van keeps its old
body electronics (doors, lights, instrument cluster) on a body CAN bus and gets a new
powertrain CAN bus (motor controller, battery management, brakes). Between them sits a
central gateway, the only ECU on both buses and the van's diagnostic entry point. The
gateway firmware is the participant's. A delivery shift is replayed in 30 virtual seconds
with what real vans see: a powertrain ECU that drops out for a moment, frames corrupted by
a loose connector, a cheap OBD dongle that floods the body bus with powertrain ids, and a
workshop tester that unlocks the gateway with seed and key.

## 2. Topology

Five Renode machines (`stm32f4_discovery-kit.repl` with `CAN.LabSTMCAN`), Zephyr 4.4.1,
500 kbit/s on both buses, two CAN hubs `pt` and `body`, quantum 100 us,
`SetGlobalSerialExecution true`.

| Machine | Role | Firmware | Buses |
|---|---|---|---|
| n0 | VCU (motor controller) | trusted | pt |
| n1 | BMS + ABS (one node, two message sets) | trusted | pt |
| n2 | Gateway | participant `gw.elf` | can1 = pt, can2 = body **[10d]** |
| n3 | Body controller + instrument cluster | trusted | body |
| n4 | Workshop tester + OBD dongle | trusted | body |

n0 and n3 log every frame they receive on their bus with true virtual time; with n4's own
UDS log they are the evidence. n2's USART2 is the participant's debug log (never graded).

## 3. The message catalogue (the participant's DBC, `include/vangate_dbc.h` + `docs/vangate.dbc`)

Powertrain bus, big-endian (Motorola) signals, every message protected by a 4-bit alive
counter and a CRC-8 (SAE J1850: poly 0x1D, init 0xFF, xor out 0xFF) over the data id and
bytes 0-6 (AUTOSAR E2E profile 1 style; the data id is per message).

| Id | Name | Sender | Period | Signals |
|---|---|---|---|---|
| 0x101 | VCU_Speed | n0 | 10 ms | VehSpeed 16 bit 0.01 km/h; Gear 3 bit; ReadyToDrive 1 bit |
| 0x110 | ABS_Wheels | n1 | 10 ms | four 12-bit wheel speeds, 0.05 km/h, packed across byte boundaries |
| 0x130 | ABS_Status | n1 | 20 ms | BrakeFault 1 bit, AbsActive 1 bit |
| 0x1A0 | BMS_Status | n1 | 100 ms | SoC 8 bit 0.5 %; PackV 16 bit 0.1 V; PackI 16 bit signed 0.1 A |
| 0x210 | GW_Doors | n2 | 100 ms and on change | DoorOpen bits (from 0x310), with counter and CRC |

Body bus, little-endian (Intel) signals, no E2E:

| Id | Name | Sender | Period | Signals |
|---|---|---|---|---|
| 0x300 | GW_Cluster | n2 | 50 ms | DispSpeed 12 bit 0.1 km/h; SoC 7 bit 1 %; SpeedValid, BrakeWarn, BattLow bits; 4-bit counter |
| 0x310 | BCM_Doors | n3 | 100 ms | DoorOpen bits (driver, passenger, sliding, rear) |
| 0x7E0 / 0x7E8 | diagnostics | n4 / n2 | on request | ISO 15765-2 (ISO-TP) physical addressing |

## 4. What the gateway must do

1. **Route and repack** PT -> body: build 0x300 every 50 ms from the latest valid 0x101,
   0x1A0 and 0x130 (unit and byte-order conversion, rounding to the nearest step). Body -> PT:
   0x310 -> 0x210 (add counter and CRC), within 20 ms of a door change.
2. **Validate** every PT input: CRC, counter progress (a repeated or jumped counter is a
   fault; accept a jump of at most 2), DLC. Invalid frames are dropped and counted.
3. **Time out**: no valid 0x101 for 3 periods (30 ms) -> SpeedValid = 0 (the cluster shows
   dashes); valid again after 2 consecutive good frames.
4. **Firewall**: nothing from the body bus reaches PT except 0x210 built by the gateway;
   frames on the body bus with PT ids are never used or forwarded.
5. **Diagnostics** (UDS over ISO-TP, served by the gateway itself):
   `0x10` session control (default 0x01, extended 0x03; S3 timeout 5 s back to default),
   `0x22` ReadDataByIdentifier (F190 VIN, 17 bytes: multi-frame with flow control and
   STmin; F195 software version; 0xD001 the gateway's own drop counters),
   `0x27` security access (level 0x01/0x02; key = the documented function of the 32-bit seed;
   3 wrong keys -> NRC 0x36, then 0x37 for 10 s), `0x2E` WriteDataByIdentifier 0xD010
   (speed display offset, only in the extended session and unlocked), correct NRCs
   (0x11, 0x12, 0x13, 0x22, 0x31, 0x33, 0x35, 0x36, 0x37, 0x7F) and 0x78 response-pending if
   an answer needs more than 50 ms (P2).
6. **Bus-off recovery** **[10d E4]**: only if the model drives a controller to bus-off. If it
   does not, this item is dropped (no emulation of error frames from trusted code).

Core (course lab): 1-4 with the E2E helper (`crc8_j1850`, counter check) given, and UDS 0x10
and 0x22 single-frame only. Full (hackathon): everything, ISO-TP multi-frame both ways.

## 5. The shift (fixed; problem.md lists the fault kinds, not the times)

| t (s) | Event |
|---|---|
| 0-1 | boot; n0/n1 start their cycles at 0.2 s |
| 1-30 | speed profile: 0 -> 50 km/h, stop-and-go, doors open at stops |
| 6.0-6.2 | F1: VCU silent (0x101 missing for 200 ms) |
| 9.0 | F2: three 0x101 frames with a bad CRC, then two with a repeated counter |
| 12.0-14.0 | F3: the OBD dongle floods the body bus with 0x101 and 0x130 (fake speed 180 km/h, BrakeFault) every 1 ms |
| 16.0-24.0 | F4: workshop session: 0x10 03, 0x22 F190, 0x27 with two wrong keys then the right one, 0x2E D010, 0x22 D001, then silence > S3 and a 0x2E that must fail (NRC 0x7F or 0x33) |
| 26.0 | F5: BMS reports SoC 9.5 % and PackI -180 A (BattLow on, sign handling) |

## 6. Checks (labkit ids, group, weight; evidence: n0, n3, n4 logs)

| Id | Group | W | Pass condition |
|---|---|---|---|
| `build` | build | 1 | `gw.elf` builds |
| `native-tests` | build | 1 | host tests (packing, CRC, ISO-TP reassembly) pass |
| `cluster-period` | timing | 2 | 0x300 every 50 ms +- 5 ms, counter +1 each, no gap > 60 ms |
| `signal-packing` | functional | 3 | DispSpeed, SoC, BrakeWarn, BattLow equal the values computed from the latest valid PT frames at send time (+-1 step) |
| `door-routing` | functional | 2 | every 0x310 change appears in 0x210 within 20 ms, valid CRC and counter |
| `e2e-drop` | robustness | 2 | F2: no 0x300 uses a bad-CRC or repeated-counter frame |
| `timeout` | robustness | 2 | F1: SpeedValid = 0 in the first 0x300 after 30 ms without 0x101; valid again after 2 good frames |
| `firewall` | security | 3 | F3: no frame with a PT id from the body reaches pt; 0x300 never shows the fake speed or BrakeWarn |
| `uds-session` | diagnostics | 1 | 0x10 responses and S3 timeout |
| `uds-read` | diagnostics | 2 | 0x22 F190 multi-frame correct (FF, FC honoured, STmin kept), F195, D001 matches the drop counts |
| `uds-security` | security | 3 | seed/key, NRC 0x35 then 0x36, 0x37 during the delay, 0x2E only when unlocked and in extended |
| `uds-timing` | timing | 1 | every first response within P2 = 50 ms, or 0x78 first |
| `no-flood` | efficiency | 1 | the gateway sends nothing it was not asked to (no echo of body frames, no extra ids) |

The report shows a timeline of both buses (gateway frames coloured), the decoded cluster
values against the truth, the UDS transcript, and the drop counters.

## 7. Cost **[10d E5]**

Five machines at quantum 100 us for 30 virtual s. 10c measured 24 s wall for 3 virtual s with
two machines (can-10c-e1-2); E5 gives the five-machine number. If 30 s does not fit the
5-minute budget, shorten the shift (faults are dense enough for 15 s) before raising the quantum.

## 8. Trust and anti-cheat

- n0, n1, n3, n4 are trusted and their ELFs are prebuilt in the image; the participant's ELF
  runs only on n2. Evidence comes from n0, n3 and n4.
- The seed/key secret is per image variant and is not in the participant tree (the algorithm
  is in problem.md; the constant comes from a header generated at image build).
- The fault times are fixed but not listed in problem.md; F3's fake values are drawn per run.

## 9. Implementation tasks (DeepSeek)

1. `10d` (running): CAN2 on the gateway, E4 alone, E5 load and cost.
2. (done, cz-can-arb3: no arbitration; machine order decides.)
3. `vg-01` trusted nodes n0, n1, n3, n4 (one Zephyr app with a role word, like AquaLine),
   `gen_resc.py`, the DBC header and `.dbc`, a scripted smoke gateway that only forwards.
4. `vg-02` reference gateway (core and full); the starters.
5. `vg-03` validator (labkit), entrypoint, Dockerfile, problem.md, hints, instructor notes.
6. `vg-04` mutation matrix (>= 12: Intel/Motorola swapped, off-by-one start bit, signed
   current read unsigned, CRC without data id, counter check off, timeout never clears,
   forward everything, ISO-TP ignores STmin, FC not awaited, seed/key without attempt limit,
   0x2E allowed in default session, busy-wait in the main loop), determinism, cost; personas.
