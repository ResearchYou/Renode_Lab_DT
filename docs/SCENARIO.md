# VanGate: CAN body gateway for an electric delivery van (design)

Branch `stm32f4-multi/can-body-gateway`; images `renode-lab/vangate:vg04-l1` and
`renode-lab/vangate:vg04-l2` built from one tree with `--build-arg VG_LEVEL=1|2`.
Participant surface: `firmware/`, `ide/problem/problem.md` (level 2) and
`ide/problem/problem-l1.md` (level 1, installed as `problem.md` in the level-1 image),
`docs/hints.md`, `docs/vangate.dbc`. Reference: `reference/firmware/` (same tree with the
TODO modules filled; never copied into the participant image). Harness: `trusted/`.

## 1. Story and learning goals

A Craiova start-up converts diesel delivery vans to electric drive. The old body electronics
stay on a body CAN bus; the powertrain is on a second CAN bus; the gateway (`n2`) is the only
ECU on both and the diagnostic entry point. The participant writes its firmware and survives
a 30-virtual-second delivery shift with a VCU dropout, corrupted/repeated/jumped E2E
frames, a body-bus OBD flood carrying powertrain ids, and a workshop UDS session.

Skills: Motorola/Intel signal packing with scaling, rounding, saturation and signed values;
AUTOSAR-style E2E CRC-8 and alive-counter state; timeout and two-good-frame recovery;
directional latency (20 ms door routing); firewall and no-flood validation; ISO 15765-2
reassembly/segmentation and UDS server state (level 2); reading trusted bus logs.

## 2. Topology

```mermaid
flowchart LR
  n0["n0 VCU (0x101)"] --- pt(("pt CAN hub"))
  n1["n1 BMS+ABS (0x110 0x130 0x1A0)"] --- pt
  n2["n2 gateway (participant) can1"] --- pt
  n2 ---|can2| body(("body CAN hub"))
  n3["n3 body controller (0x310)"] --- body
  n4["n4 OBD dongle + tester (0x7E0/0x7E8)"] --- body
```

Five `stm32f4_discovery-kit.repl` STM32F4 machines, Zephyr 4.4.1, 500 kbit/s, 100 us quantum,
`SetGlobalSerialExecution true`, fixed 2 kHz tick. `n0`, `n1`, `n3`, `n4` share one trusted
ELF (`trusted/node/`, built at image build to `/workspace/harness/node.elf`); role, seed and
level are written at flash `0x080FC000..8` by `gen_resc.py`. `n2` runs the participant
`gw.elf`. Evidence is n0/n1/n3/n4 USART2 logs; n2 console is not graded.

## 3. Message catalogue

| Id | Name | Sender | Period | Layout |
|---|---|---|---|---|
| `0x101` | VCU_Speed | n0 | 10 ms | Motorola, data id 0x0101; VehSpeed 16 bit 0.01 km/h bit 15, Gear 3 bit bit 31, ReadyToDrive bit 28, counter byte 0 bits 3..0 |
| `0x110` | ABS_Wheels | n1 | 10 ms | Motorola, data id 0x0110; four 12-bit wheel speeds 0.05 km/h, bit 15/19/39/43 |
| `0x130` | ABS_Status | n1 | 20 ms | Motorola, data id 0x0130; BrakeFault bit 15, AbsActive bit 14 |
| `0x1A0` | BMS_Status | n1 | 100 ms | Motorola, data id 0x01A0; SoC 8 bit 0.5 % bit 15, PackV 16 bit 0.1 V bit 23, PackI signed 16 bit 0.1 A bit 39 |
| `0x300` | GW_Cluster | n2 | 50 ms | Intel; DispSpeed 12 bit 0.1 km/h bit 0, SoC 7 bit 1 % bit 12, SpeedValid bit 19, BrakeWarn bit 20, BattLow bit 21, counter 4 bit bit 24, PackPower signed 8 bit bit 32 |
| `0x310` | BCM_Doors | n3 | 100 ms | Intel byte 0 bits 0..3 DoorOpen |
| `0x210` | GW_Doors | n2 | 100 ms + change | Motorola, data id 0x0210; DoorOpen byte 1 bits 0..3, counter 4 bit, CRC byte 7 |
| `0x7E0`/`0x7E8` | UDS | n4/n2 | on request | ISO 15765-2 normal addressing, 8-byte frames |

All PT messages DLC 8; CRC-8 SAE J1850 (poly 0x1D, init 0xFF, xor 0xFF) over big-endian data
id + bytes 0..6. Full bit layout in `docs/vangate.dbc` and `trusted/common/vangate_dbc.h`.

## 4. Requirements and judging checks

| # | Requirement | Check id (weight) |
|---|---|---|
| 0 | Firmware builds, trusted host suite passes | `build` (1), `native-tests` (1) |
| 1 | 0x300 every 50 ms +- 5 ms, counter +1, no gap > 60 ms | `cluster-period` (2) |
| 2 | DispSpeed, SoC, BrakeWarn, BattLow, PackPower match latest valid PT values at send time (+-1 step) | `signal-packing` (3) |
| 3 | Every 0x310 door change in 0x210 within 20 ms, valid CRC/counter; periodic 0x210 | `door-routing` (2) |
| 4 | Bad DLC/CRC/repeated counter/jump > 2 dropped and counted; good frames routed | `e2e-drop` (2) |
| 5 | 0x101 timeout 30 ms, SpeedValid=0, recovery after 2 good frames | `timeout` (2) |
| 6 | Firewall: no PT id from body reaches pt, fake F3 values never shown | `firewall` (3) |
| 7 | `0x10` session control (level 2: S3 5 s timeout) | `uds-session` (1) |
| 8 | `0x22` reads VIN multi-frame, F195, D001 drop counters match (level 1: F195 and unknown-DID NRC 0x31) | `uds-read` (2) |
| 9 | Seed/key, `35,35,36`, lockout 2 s `37`, unlocked `0x2E`; absent at level 1 | `uds-security` (3) |
| 10 | First UDS response within P2 = 50 ms or `0x78` first | `uds-timing` (1) |
| 11 | Gateway sends only expected frames (0x300 20/s max, 0x210 periodic/changes, no echo/extra) | `no-flood` (1) |

Thresholds come from the SPEC section 6. Checks at level 1: the 12 above without
`uds-security`; tester n4 sends `0x10 03`, `0x22 F195` and an unknown DID (`0x22 12 34`). `native-tests` compiles
`trusted/native/test_vangate.c` against the participant module sources with the fixed
headers in `firmware/include/` (level 1: packing, CRC/counter, timeout; level 2 adds ISO-TP
and UDS). `check_gw.py` is unchanged; the validator wraps it with positive requirements
(the gateway must actually send 0x300 in each fault window and an F2 frame with a valid
truth speed, >= 2 0x300 during F3, >= 500 0x300 and >= 200 0x210) so a silent starter cannot
pass `e2e-drop`, `firewall` or `no-flood` vacuously. The positive requirements move the
measured rows `timeout_never_clears` (+`e2e-drop`), `period_60ms` (+`no-flood`) and
`doors_change_only` (+`no-flood`); `check_gw.py` itself is unchanged. The silent starter
passes only `build` (baseline measured at both levels).

## 5. Shift fault schedule (trusted node firmware)

| Id | Window | What |
|---|---|---|
| F9 | 3.00-3.16 s | 40 ms 0x101 silence, then alternating good/bad-CRC frames (+40 km/h) |
| F10 | 4.50-4.74 s | 0x101 every 40 ms, timeout between frames |
| F1 | 6.00-6.20 s | 0x101 silent 200 ms |
| F11a | 10.50-10.60 s | 0x101 counter step 2 |
| F11b | 11.00-11.10 s | 0x101 counter step 3 and +40 km/h fake speed |
| F3 | 12.00-14.00 s | body flood of fake 0x101/0x130 every 1 ms (seeded fake speed ~175-185 km/h, BrakeFault 1) |
| F4 | 16.00-24.00 s | tester: 10 03, 22 F190, 22 F195, 2E locked, 3 wrong keys (35,35,36), 27 01 during 2 s lockout (37), unlock, 2E D010, 22 D001, > S3 silence, 2E after S3 (7F/33). Level 1 only 10 03, 22 F195 and 22 12 34 |
| F6 | 20.00-21.50 s | BrakeFault 1 (AbsActive 20.2-20.6 s) |
| F7 | 22.00-22.40 s | 0x1A0 bad CRC with SoC 3.0 % |
| F8 | 23.00-23.20 s | 0x130 valid CRC repeated counter BrakeFault 1 |
| F5 | from 26.00 s | 0x1A0 SoC 9.5 % and PackI -180 A (BattLow, PackPower -63 kW) |

F2 is 9.00-9.14 s: six bad-CRC then eight repeated-counter 0x101 frames (+40 km/h).

## 6. Trust and anti-cheat

Trusted nodes are prebuilt in the image; the participant build and host suite run as uid
65534 in `/tmp/vg-user` copies; the generated per-image key constant lives in
`/workspace/harness/include/gw_seedkey_const.h` (root-owned 0644, copied over any
participant copy before build; readable by the participant process). The fixed
`firmware/include/` headers keep the host interface; a participant changing them or the
key function fails `native-tests` or `uds-security`. The reference tree is never in the
image. Validator/report are labkit format; the seed and phase are drawn per run and printed
first with the replay command.

## 7. What no run can show

- A gateway that passes every check only on the fixed seed/phase draws is still checked by
  the reviewer on other draws; the reference has passed every pair tried so far, but a
  phase near the 50 ms boundary can move the F2/F11b 0x300 sample slightly.
- The nine level-2-only UDS/ISO-TP mutants (`isotp_ignores_stmin`, `isotp_fc_not_awaited`,
  `seedkey_no_attempt_limit`, `write_in_default_session`, `s3_never_expires`,
  `vin_truncated`, `nrc_wrong_for_locked`, `key_any`, `seed_in_delay`) fail level 2; at
  level 1 their behaviour is not sent/seen, so they are marked
  `L1: not applicable (level 2 only)` rather than counted as level-1 survivors.
- `stale_ref` (no reference resync after a jump > 2) is caught by `native-tests` and by
  `signal-packing`: after the F11b counter step the stale reference drops later valid
  0x1A0 frames, so PackPower at 22.6 s is -21 expected vs +16 sent.
- ISO-TP flow-control in the gateway's receive path is only exercised for tester requests
  that are single frames; a gateway that ignores FC on incoming multi-frame requests is not
  exercised by the shift (the tester's requests are single frames).
- Level 1 does not exercise security access, `0x2E`, S3 or ISO-TP flow control.

## 8. Reference and mutants

The level-1 starter (`firmware-l1/`, installed by `--build-arg VG_LEVEL=1`) differs from the
reference by 215 changed lines (+153/-62): `gw_e2e.c` 43, `gw_cluster.c` 107, `gw_doors.c` 28,
`main.c` 19, `gw_uds.c` 18 (`gw_isotp.c` and the other given files 0); it gives the CAN
plumbing, timers, drop tables, ISO-TP single-frame skeleton and `gw_uds` skeleton and leaves
the decisions (validation, repacking/timeout, doors, firewall/doors in `on_body`, level-1
UDS responses). The level-2 starter `firmware/` is unchanged from vg04 (about 1,090 changed
lines over the six module files). `trusted/mutations/` holds 45 patches: the 35 vg04
patches (including the two starter shortcuts `forward_only`, `short_static_300`), five new
level-1 UDS decision mutants (`uds_echo_wrong_session`, `f195_wrong_did`,
`nrc_unknown_did_wrong`, `uds_answer_late`, `uds_reply_wrong_id`) and five host/target split
mutants (`split_packing`, `split_crc_counter`, `split_timeout_rule`,
`split_isotp_reassembly`, `split_uds_state`). `starter` and `reference` have no patch.
`EXPECTED` holds the predicted failed ids per level; `run_mutations.sh apply|run|batch|compare`
applies patches without `patch(1)` and compares results.
