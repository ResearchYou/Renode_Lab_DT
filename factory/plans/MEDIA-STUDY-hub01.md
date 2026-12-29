# hub01: what keeps two stations from sending at once

## Table (C1 = PressGuard record row, C2 = pressguard-wire row)
M = model arbitrates/tolerates, P = protocol rule, N = nothing, 2 = no medium with more than two stations.

| # | scenario | medium | stations | unasked senders | class | deciding file:line |
|---|---|---|---|---|---|---|
| 1 | AquaLine | rs485 (UART) | 6 | F5 burst, unit 5 (once); else PLC polls | P | problem.md:77,82; field_node/main.c:240,480 |
| 2 | VoltChain | physics (UART) | 5 | n5 only, 10 ms | P | pdu/main.c:550-552 |
| 3 | PressGuard (C1) | cellnet, P/E (UART) | 4 (E: 3) | n2, n0, n1 every 8 ms; n4 | **N** | gen_resc_hmi.py:92-95 |
| 4 | PressGuard | cellnet, N (UART) | 4 | n3, n0, n1, n4 | **N** | gen_resc_net.py:122-125 |
| 5 | PressGuard | plantnet, dev only (UART) | 3 | n2, n3, n4, 8 ms | **N** | gen_resc_plant.py:71 |
| 6 | QuakeNet | radio (UART) | 7 | n7, S1..S6 | P (TDMA) | problem.md:183-194 |
| 7 | SkyPatch | radio (UART) | 5 | gateway 5 s, 3 stations 5 s, raider | **N** (carrier sense) | radio.c:15-16,155-161 |
| 8 | ColdGate | rs485 (UART) | 3 | none (gw polls) | P | problem.md:4,78 |
| 9 | ColdGate | switch (Ethernet) | 3 | scada, panel | M, model read | Switch.cs:139-172 |
| 10 | UndaVerde | rs485 (UART) | 4 (+centre at L2/3) | centre only | P (not enforced) | levels/2/problem.md:32; CentreModel.cs:176-178 |
| 11 | VanGate | CAN pt | 3 | n0, n1 (n2 student) | M, model read | CANHub.cs:97-128; LabSTMCAN.cs:571-573 |
| 12 | VanGate | CAN body | 3 | n3, n4 (n2 student) | M, model read | same |
| 13 | CarpatSat | CAN hub | 3 | bus, radio | M, model read | CANHub.cs:97-128; LabSTMCAN.cs:540 |
| 14 | GhostTag | BLE ghostAir | 11 | tags, rogues | M, model read | WirelessMedium.cs:101-148 |
| 15 | HALO | halobus, halolink | 2 each | - | 2 | gen_resc.py:64-68 |
| 16 | GridSync | none | - | - | 2 | gen_resc.py:40 |
| C2 | pressguard-wire | every UART hub | 2 each | - | 2 | gen_resc_hmi.py:96-103, net:130-138, plant:72-73 |

## Calibration
C1 and C2 reproduced. PressGuard record (ba1c7231) `trusted/tools/gen_resc_hmi.py:92-95`:

    hub = [("n2", "usart1"), ("n0", "usart1"), ("n1", "usart1")]
    if hmi is not None:
        hub.append(("n4", "usart1"))
    script.uart_hub(HUB_CELL, hub)

Four stations, all send unasked, no arbitration: **N**. pressguard-wire (37be7c9e): every `uart_hub` call lists two stations
(`gen_resc_hmi.py:96,97,99,103`; `gen_resc_net.py:130-134,137,138`; `gen_resc_plant.py:72,73`), e.g.
`script.uart_hub(HUB_CELL, [("n2", "usart1"), ("n0", "usart1")])`.

## Models (read: renode-infrastructure add012af, the v1.16.1 submodule; copies in ~/lab-scratch/hub01/renode-src/)
- UARTHub.cs:120-139: every byte is forwarded to every other UART on its own. No arbitration.
- CANHub.cs:97-128: a whole `CANMessageFrame` is delivered to each other controller. No bit arbitration, no loss: frames cannot mix.
- WirelessMedium.cs:101-148: a whole packet is delivered to each radio in range on the channel. No collision model.
- Switch.cs:139-172: whole Ethernet frames. No collision possible.

## Scenarios (findings appended as read)

### 1. AquaLine (candidate, aqualine-sched 064b68a2): `rs485`, 6 stations, class P
`trusted/tools/gen_resc.py:79` (n0 PLC student, n1..n5 trusted, all usart3). Modbus: field nodes send from `trusted/field_node/src/main.c:240`
(reply, 5..20 ms after a valid request, `:53`) and `:480` (the F5 burst, unit 5, **unasked**, after 5 ms of silence, `faults.c:95-103`).
Rule: statement `ide/problem/problem.md:77,82` ("Devices reply 5..20 ms after a valid request", "Every request starts after T3.5 of silence"); no node speaks otherwise.
Q4: yes. A level 2 PLC that retries or polls before the reply collides with it (time-out below 20 ms; mutant `bus_flood` talks without stop and is caught by `run-completes`;
`bus_busy_retry_at_once` by `busy-retry`). The PLC is the only student machine, so blame is right; checks: `frame-gap`, `crc-valid`.
The F5 burst can fall between a request and its reply (5 ms silence vs a 6..15 ms delay); it is a fault by design and `overlaps_f5_burst` (`plc_report.py:415`) excuses it in `crc-valid` and `frame-gap`.

### 2. VoltChain (bms 2fb978fd): `physics`, 5 stations, class P (single talker)
`trusted/tools/gen_resc.py:74` (n1..n5 uart4). Only n5 transmits, every 10 ms (`trusted/pdu/src/main.c:550-552`); the CMUs only receive there
(their send loop `trusted/cmu/src/main.c:176` is fed UP/DOWN only; no `LINE_PHY` send). The student's BMU (n0) is not on the hub, so no student solution can break it.
`chain01`, `pdu`, `chain12/23/34` (`:64-70`) have 2 stations each.

### 3. HALO (audit tree 0879d266): class 2
`trusted/tools/gen_resc.py:64-68`: `halobus` and `halolink` each connect n0 and n1 only.

### 4. PressGuard (record ba1c7231): class N
| medium | stations (usart) | unasked senders |
|---|---|---|
| `cellnet`, P and E, `gen_resc_hmi.py:92-95` | n2, n0, n1 (+n4 in P), usart1 | n2 INPUT every 8 ms (`trusted/plant/src/main.c:380-386`); n0, n1 OUTPUT 8 ms, STATUS 100 ms (`reference/firmware/src/main.c:329-344`); n4 HMI commands, scripted times (`trusted/hmi/src/main.c:129`) |
| `cellnet`, N, `gen_resc_net.py:122-125` | n3 usart3, n0, n1, n4 | n3 forwards (`trusted/net/src/main.c:238`); n0, n1 as above; n4 |
| `plantnet` in `gen_resc_plant.py:71` | n2, n3, n4 | 8 ms senders (`trusted/fake_ch/src/main.c:386`). Development harness `run_plant.sh` only; `run_segments.sh` does not call it |

Q5: A and B are one ELF booted together with one period: their OUTPUT telegrams fall on the same instant every 8 ms (`~/lab-reports/20261226/oc06.md:6-10`, measured
send times; wire bytes not captured). n2 has the same 8 ms period. Repair: one two-station hub per pair of ends, as `pressguard-wire` 37be7c9e does.

### 5. QuakeNet (6978183f): `radio`, 7 stations in a graded run (n7, n1..n6), class P (TDMA)
`trusted/tools/gen_resc.py:252`; `trusted/tools/grade.py:383-389` runs `--no-teststation --stations 1,2,3,4,5,6`, all six with the student's ELF (no centre n0).
Unasked: n7 BEACON each superframe (`trusted/n7/src/main.c:323`), stations' HEARTBEAT every 2 s and PICK on an event (`firmware/src/main.c:324`, `radio_send`).
Rule: statement `ide/problem/problem.md:33,183-194`: 200 ms superframe, 20 ms slots, one owner each; first byte at most 5.4 ms into the slot.
Numbers: longest frame 14 B = 14.6 ms of charged air time; guard 20 ms at 180-200 ms; legal start 2..5.4 ms; drift up to 550 ppm a station (1.1 ms apart per 1 s, 8.8 ms over the 8 s beacon gap if uncorrected; the statement requires learned drift).
Renode emits the bytes at once (`problem.md:56-59`), so real interleaving needs two writes at the same instant, i.e. an error near a whole 20 ms slot; the air time is only charged by the grader.
F4 is a deliberate collision (n7 noise inside S4's PICK, `trusted/n7/src/main.c:361-367`).
Q4: a student can break it; `tdma-discipline` (`trusted/tools/check_core.py:484`) is meant to catch it (slot, CRC, sender against `n<k>.radio`). All stations run the same student ELF, so blame stays with the student; a garbled frame can be reported under another station number (not traced), and a garbled beacon would surface as sync failures.

### 6. SkyPatch (43da698f): `radio`, 5 stations, class N (listen-before-talk, no guarantee)
`trusted/tools/gen_resc.py:129` (n3 gateway, n0..n2 stations, n4 raider). Unasked: gateway STATUS? every 5 s (`trusted/gateway/src/main.c:49,475`), station HELLO every 5 s
(`trusted/station/app/src/main.c:125`, `radio.c:169`), raider scripted frames (`trusted/raider/src/main.c:345`).
What helps: station `QUIET_US 4000` + rank x `TX_SLOT_US 8000` (`radio.c:15-16,155-161`), gateway `GW_QUIET_US 3000`, raider `RAID_QUIET_US 1000`, each sender sleeping its line time.
What does not: quiet is counted from the last byte heard and bytes arrive at once; two senders whose quiet expires or timers fire at the same instant both see a free bus (by reading; not observed).
Q5: rare: needs the same tick; ranks and unequal quiet times separate replies to one frame, not independent timers (two 5 s timers). The raider colliding is within its role.
The student's `ota_agent.c` queues through the given `radio.c`; writing usart3 directly would bypass it (`airtime` catches excess bytes, mutant `retry_20ms`; a lost frame is otherwise absorbed by retries).
Smallest repair: none needed for the logs seen; to make it certain, one hub per station-gateway pair (changes the shared-radio story) or a whole-frame hub.

### 7. ColdGate (008c5dc9): `rs485` 3 stations class P; `switch` 3 stations class M
`trusted/tools/gen_resc.py:99` (gw usart6, fridge, rack). Devices send only as a reply to a whole request (`trusted/node/device/src/main.c:96-97,155,208`); a late reply is dropped if a new byte arrives first (`:111-114`).
Rule: statement `ide/problem/problem.md:4` ("only one transaction may be outstanding on the bus at a time"), R11 `:78`, R13 `:80`.
Q4: yes: a gateway that sends before the reply (or during a reply sent in up to three parts, `:142-160`) garbles it. Checks meant for it: `bus-timing`, `own-answer` (mutants `periodic_poll`, `retry_once`). The gateway is the only student machine, so blame is right.
`switch` (`:95-98`: gw, scada, panel): Ethernet, **M, model read** (Switch.cs:139-172, whole frames). Both clients send on their own plan (`trusted/node/client/src/main.c:186`).

### 8. UndaVerde (6e41a515): `rs485`, 4 controllers (+ CentreModel at levels 2 and 3), class P (single talker by design, not enforced)
`trusted/tools/gen_resc.py:181-186` (c0..c3 usart3; centre_model on c3 when run level is 2, which `model/corridor.py:2599` writes for levels 2 and 3). Level 1: silent bus.
Only unasked sender: the centre (`trusted/renode/CentreModel.cs:176-178`). Controllers: statement `levels/2/problem/problem.md:32` "you need not send anything: no check reads what a controller sends"; no caller of `uv_bus_send` in firmware, levels or reference.
Q4: a student *may* send. Then bytes can interleave with a centre frame (same instant): the other controllers would drop it (CRC). Every controller runs the same student ELF, so blame stays with the student, but no check names it: it would show as `bus`-dependent checks failing (SYNC lost). CentreModel ignores incoming bytes (`:50`).

### 9. VanGate (d1cfece2): CAN `pt` and `body`, 3 stations each, class M (model read)
`trusted/tools/gen_resc.py:106-118`: pt = n0, n1, n2.can1; body = n2.can2, n3, n4. Unasked: the trusted nodes, on their periods (`trusted/node/src/main.c:210,605`, `can_send`); n2 is the student's gateway.
Model: `trusted/renode/LabSTMCAN.cs:571-573` raises `FrameSent` with a whole frame; CANHub.cs:97-128 delivers it whole. No arbitration by identifier and no bus load is modelled: nothing can mix.

### 10. CarpatSat (a1638e3f): CAN `hub`, 3 stations, class M (model read)
`trusted/tools/gen_resc.py:158` (bus, radio, obc can1). Unasked: `bus` node EPS every 100 ms and ORBIT every 500 ms (`trusted/node/bus/src/main.c:32-33,129`), `radio` node (`:192`), obc (student). Same CANHub and a LabSTMCAN model (`:540` `FrameSent`): frames atomic.

### 11. GhostTag (7571d48e): `ghostAir` BLE medium, 11 machines, class M (model read)
`docker/scripts/generate_swarm_resc.py:151` (medium), `:69` (each radio). Unasked: tags and rogues advertise (`firmware/main.c:100`); 3 gateways only scan, passively (`support/gateway/main.c:192-200`, `BT_LE_SCAN_TYPE_PASSIVE`), so they send nothing.
Model: BLEMedium is a WirelessMedium (BLEMedium.cs:21): whole packets to every radio in range on the same channel (WirelessMedium.cs:101-148). No collision or loss by overlap: a real network would lose packets here, Renode does not. The nRF52840 radio's own behaviour on two arrivals was not read.

### 12. GridSync (e7315279): no shared medium, class 2
`trusted/tools/gen_resc.py:40` creates three `pmu` machines, each with its own `GridClock.cs` and its own log directory; no `connector Connect`, no medium.

## Summary
The only hubs where nothing keeps senders apart are PressGuard's (repair exists on `pressguard-wire`) and, much more weakly, SkyPatch's (listen-before-talk).
The other UART media with three or more stations rely on polling, a single talker or time slots. None of those rules is enforced by the medium; in AquaLine, ColdGate and QuakeNet a named check is meant to catch a student who breaks it, in UndaVerde none is.

## Not verified
- Nothing was run: coincidences and interleaving are by reading (PressGuard's send times come from oc06).
- Renode sources are the public v1.16.1 submodule files, not the binaries in the lab images; scenario overlays that replace a hub were not searched for beyond the trees' generators.
- LabSTMCAN was read only around its send; transmit-mailbox priority not checked. The nRF52840 radio model was not read.
- Mutant lists were not read for every scenario; Q4 names only mutants seen. How QuakeNet's and UndaVerde's graders report a garbled frame was not traced to the end.
- Line numbers are of the refs named (registry record or candidate).
