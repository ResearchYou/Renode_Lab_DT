# Candidate scenarios, lane S3 (the next scenarios)

Survey written 26 December 2026 in `~/lab-wt/scout-s3` (branch `dev/scout-s3`), from
`ROADMAP.md`, `NEW-SCENARIOS.md`, `SCENARIO_CONTRACT.md`, the 25–26 December sections of
`LEDGER.md`, the specs of `tidemark`, `undaverde`, `carpatsat` and `gridsync`, the two feasibility
spikes (`driver-probe`, `eth-probe`), `tidemark-scn/docs/TRUSTED.md`, `SANDBOX-THREATS.md` and
`STATUS.md`. No cluster run and no build was made for this file; every number below is quoted
from one of those files or marked **assumed**. Peripherals counted as proven are the ones the
brief lists and that a scenario or spike used: UART hubs, bxCAN, SPI, GPIO, timers, flash and
MRAM over power cuts, BLEMedium (nRF52840), RESD feeds, Ethernet on the STM32F746. Anything else
is called "unproven, spike".

Two rules from the 25–26 December ledger are applied in every candidate below. First, a fault
whose right answer is to stop gets its own run, and a check with nothing to judge in a run is
void, never pass (LEDGER 17:34). Second, every timed or counted limit is labelled by what sets its
margin: fixed by construction, quantised by the 500 us tick, drawn (worst of N on two seed bases),
or counted (with the statement sentence and five solutions). No candidate uses a mean waiting
time or another quantity that depends on an unmodelled random environment.

## 1. What the nineteen teach

The roadmap table has 19 rows; rows 5 (secure OTA) and 14 (XMODEM bootloader) were merged into
row 18 (SkyPatch), and rows 13 (BLE greenhouse) and 15 (elevator group) are only ideas, rejected
in S1/S2 (`NEW-SCENARIOS.md`). The table lists one line per row so nothing is hidden.

| # | Scenario | Firmware skill taught | Bus / peripheral | How the validator sees it |
|---|---|---|---|---|
| 1 | AquaLine | Modbus RTU master: CRC, framing, polling schedule, timeouts/retries, exceptions, level/chlorine control, turbidity interlock | RS-485 UART hub, 6 STM32F4, 5 trusted field devices and plant physics | trusted field-device logs, hub bus bytes, HMI writes (`ROADMAP.md` row 1) |
| 2 | VanGate | CAN gateway routing/filtering, Intel/Motorola packing, cyclic timing, bus-off recovery, UDS 0x10/0x22/0x27 and ISO-TP | bxCAN on two hubs, 5 STM32F4 | trusted CAN node logs, UDS tester responses, bus capture (`ROADMAP.md` row 2) |
| 3 | UnderDeck | Sensor fusion (complementary filter), cascaded PID, saturation/anti-windup, failsafe on sensor loss | TIM3 PWM, memory-mapped C# plant hub, 1 kHz physics | flight plant state/CSV, PWM and sensor-hub accesses (`ROADMAP.md` row 3) |
| 4 | VoltChain | Daisy-chain auto-addressing/PING location, precharge, SoC (coulomb + OCV), derating, OV/UV/OT/comms-loss protection, balancing | bidirectional UART daisy chain, 5 STM32F4, trusted physics hub | trusted CMU/PDU lines and replay physics (`ROADMAP.md` rows 4, `bms09`/`bms11`) |
| 5 | (merged into 18) | secure boot and OTA: signature, A/B swap, rollback, anti-rollback counter | nRF52840 two flash slots, UART update node | merged into SkyPatch (`ROADMAP.md` row 5) |
| 6 | CarpatSat | CCSDS packets, telecommand MAC/replay window, mode state machine, energy planning, two-copy record across power cut, latch-up/ADCS transients | bxCAN 500 kbit/s, 3 STM32F4, trusted EPS/ADCS/radio; MRAM over cuts | trusted `bus.log`, `radio.log`, true SoC, switch states (`carpatsat/SPEC.md` §5) |
| 7 | ColdGate | Zephyr networking, Modbus TCP-to-RTU bridging, transaction ids, concurrency, timeouts, busy exception | STM32F746 Ethernet (fixed-link PHY) + RS-485, trusted clients/devices | switch/client logs and byte capture (`ROADMAP.md` row 7, `cg03`–`cg08`) |
| 8 | HALO | Diagnose/fix three real-time bugs: priority inversion with long critical section, lock-order deadlock, ISR doing work; 2 ms deadline every 10 ms | two UART hubs, trusted bus controller, one participant STM32F4 | trusted bus-controller timing/consistency logs (`ROADMAP.md` row 8, `hc08`/`hc13`) |
| 9 | PressGuard | Safety telegrams over black channel (CRC, connection id, sequence, watchdog), dual-channel discrepancy, two-hand type IIIC, muting, valve monitoring, response time | 3 UART hubs, 2 same-ELF safety channels, trusted plant/IO and fault injector | trusted press plant edges, channel telegrams, timing (`ROADMAP.md` row 9, `ps19`) |
| 10 | UndaVerde | Safe phase sequencing, width-derived pedestrian phases, frame address/CRC filtering, bounded clock slew/holdover, green wave, plan change, preemption, fail-safe flash | four STM32F4 + RS-485 hub + C# signal-head models and trusted centre | `lamps<i>.log` edges, `bus.log`, `centre.log` (`undaverde/SPEC.md` §5) |
| 11 | GaraVoce | q15 FIR/IIR, low-frequency notches, double-buffer ownership, 8 ms hard deadline, click-free gain, audio clock-loss recovery | one STM32F4 at 16 MHz, trusted audio codec model | block timing and output samples in trusted codec evidence (`ROADMAP.md` row 11, `garavoce/SPEC.md`) |
| 12 | GridSync | PTP profile: four-stamp exchange, PI clock servo, outlier filter, holdover, best-master choice, bounded rate | 3 STM32F4 with drifting C# `GridClock` on CAN | C# model truth log (owns time) and message log (`gridsync/SPEC.md` §5) |
| 13 | BLE greenhouse (idea only, rejected S2) | duty-cycled sampling, time slots, energy budget, missed-slot recovery | nRF52840 BLEMedium | not built; rejected because slots repeat QuakeNet and radio energy is not accounted (`NEW-SCENARIOS.md`) |
| 14 | (merged into 18) | XMODEM-CRC receive, flash programming rules, image validation, jump to app | STM32F4 + host UART node | merged into SkyPatch (`ROADMAP.md` row 14) |
| 15 | Elevator group (idea only, rejected S1) | dispatching SCAN/LOOK, door interlock, overload, fire service | CAN car controllers and hall nodes | not built; rejected because mean waiting time depends on random passengers (`NEW-SCENARIOS.md`) |
| 16 | PinVault | Constant-time PIN check, count-before-answer, lock-out surviving battery pull, journal with page turnover and torn erase, tamper debounce, atomic secret change, account hiding | one nRF52840, flash store model | trusted store image/dumps and keypad protocol results (`pinvault/SPEC.md` §1, `REGISTRY.md`) |
| 17 | QuakeNet | 100 Hz accelerometer driver, beacon clock sync and holdover, band-pass + STA/LTA + AIC pick, Pd magnitude, TDMA ACK/retransmit, grid-search location, alert countdown | 6 stations with RESD-fed LIS2DW12, TDMA radio on UART hub, trusted sniffer/beacon | station/centre logs, sniffer frames, linked bench and station bench audit (`ROADMAP.md` row 17, `qn18`/`qn20`) |
| 18 | SkyPatch | Resumable signed OTA, signature over header, anti-rollback, power-cut-safe boot journal, trial boot/rollback, secure-boot slot choice, health confirm | 3 STM32F4 stations on radio hub + trusted gateway + raider, flash dumps after scripted cuts | trusted gateway/raider logs and flash dumps across cuts (`ROADMAP.md` row 18, `sp16-l1`) |
| 19 | TideMark | Driver from a datasheet: SPI mode 0 framing/CS, reset quiet time, identity, PROM CRC, 64-bit fixed-point compensation, conversion timing, FIFO/watermark IRQ, brown-out and bad-PROM faults | one STM32F4 + invented TM24 chip as C# SPI/GPIO/IRQ model | `tm24.log` bytes/frames/IRQ edges/timestamps and `uart.log` hook (`tidemark/SPEC.md` §5, `TRUSTED.md`) |

Plus two existing scenarios not in the numbered table: **GhostTag** (nRF52840 tag: SipHash-2-4
EID/MAC, epoch ratchet, flash lease journal with CRC/commit words, wear-energy budget, BLE
advertisements, gateway witness; validator reads trusted gateway log and flash dumps) and
**YubiKey** (STM32F4 HID challenge-response token: HMAC, replay rejection, counter ordering,
flash wear and a power cut between erase and program; validator reads host-side responses,
counters and flash state). Both are in `GATE.md` and `REGISTRY.md`.

### Firmware skills an embedded curriculum has that NO row teaches

Concrete skills only; each is a task a firmware engineer is asked to do, not a topic name.

1. **Cortex-M exception diagnosis and crash recording**: HardFault/MemManage/BusFault
   handlers, CFSR/HFSR/MMFAR/BFAR decode, stacked frame recovery, stack-overflow detection, a
   CRC-protected crash record that survives watchdog reset and is dumped by the bench.
2. **MPU regions and privilege separation**: unprivileged task with read/write/execute regions,
   a faulty module contained on MemManage, the supervisor restarting it while plant outputs
   continue.
3. **Tickless idle and multi-source wake with latency budget**: enter deep sleep/`WFI`, wake on
   timer, UART and external IRQ, check-before-sleep race, measure and bound wake-to-response
   time without a current meter.
4. **Fixed-priority cyclic scheduling with WCET budget**: build a scheduler from a task table
   with periods/deadlines, measure job execution time from GPIO pulses, detect deadline miss,
   contain an overrunning job and change mode without a missed deadline.
5. **Flash translation layer**: erase-before-program discipline, logical-to-physical mapping,
   bad-block retirement, ECC, garbage collection, recovery from a cut during GC.
6. **TCP stream framing under backpressure**: length-prefixed/COBS framing over a byte stream,
   partial reads/writes, several clients, bounded ring buffer, reconnect and duplicate
   suppression against a slow or resetting peer.
7. **Brushless motor commutation and current limit**: six-step Hall commutation, dead-time and
   PWM duty, phase-current limit, speed PI with anti-windup, stall and over-current trip.
8. **Power-electronics closed-loop conversion**: solar MPPT/boost converter, input voltage and
   inductor-current control, duty limit, mode transition, regulation and protection against a
   switching plant model.
9. **Alarm management on a human interface**: rotary-encoder decode and contact debounce,
   threshold hysteresis, alarm priority/latching, acknowledge and re-alarm timing, safe display
   updates.
10. **Token-passing building-automation bus (BACnet MS/TP style)**: master/slave state machine,
    token rotation and timeout, preamble and CRC-8, reply-postponed, address claim, no-
    respond/retry rules.
11. **Metering protocol segmentation and windowing (DLMS/COSEM HDLC style)**: HDLC flags and
    stuffing, CRC-16/CRC-32, segmentation/reassembly, RR/RNR window flow control, association
    state, optical-port UART timing.
12. **Railway route interlocking**: route locking tables, flank protection, approach locking,
    sequential release, point-machine command/feedback with timeout, signal aspect edges.
13. **Stepper motion planning**: step pulse generation from a timer, trapezoidal acceleration
    profiles, lookahead queue, homing and endstop handling, missed-step limits.
14. **Attitude estimation with a Kalman filter**: fixed-point 2-state predict/update, innovation
    gating, covariance symmetry, gyro bias estimation against a trusted IMU plant.
15. **Analog sensor acquisition and calibration (ADC/DAC)**: ADC sampling with DMA, oversampling,
    offset/gain calibration, DAC output — *no row uses ADC or DAC; Renode STM32F4 ADC/DAC
    unproven, spike*.
16. **USB device enumeration and HID reports**: descriptors, endpoint stalls, SETUP handling —
    *YubiKey's HID host is a mock, not proven USB; Renode STM32F4 USB unproven, spike*.

Candidates below cover skills 1–14, one candidate each (14 of the 16 entries); skills 15 and
16 are left uncovered until an ADC/DAC or USB spike exists.

## 2. Candidates

Each candidate is in the fixed form: story; new skill and two nearest scenarios; levels and
size; topology; evidence; deciding numbers; five mutants, two accepted designs, one red-team
idea; wall time; what would kill it and the cheapest spike; what the twin cannot observe.
Line counts are **assumed** estimates from the reference's expected shape (basis stated in each
line), not measured; TideMark's 170/175 were estimates until build step 3 measured them
(`tidemark/SPEC.md` §1, §8).

### C1. Tickless — battery gas-meter telemetry node

- **Story.** A gas-meter logger on a lamp post wakes for pulse counts and temperature, answers a concentrator only when asked, and must last months on one battery.
- **New skill.** Tickless idle with several wake sources, check-before-sleep race handling and bounded wake-to-response time, judged by a trusted C# peer that logs edges/bytes and counts accesses. Nearest: **HALO** (three Zephyr concurrency bugs, no sleep or wake latency) and **TideMark** (IRQ-driven driver that never sleeps between events).
- **Levels.** L1: pure `ring_count`/`wake_due`/`uart_frame` with host suite; loop sleeps between 1 s ticks and UART requests and answers in time (~130 lines, assumed from TideMark's level 1 shape). L2: tickless config, stopping the periodic tick, pre-sleep check of pending flags, late-edge/wake-storm handling, access budget (~150 added, assumed; both ≤250).
- **Topology.** One STM32F4 + C# "MeterPeer" on USART2 and a `LimitTimer` + optional IRQ line on NVIC. Proven: UART hub/line hook, `LimitTimer`, IRQ latency 100 us quantum + 1 us (`drv01-q3c`, `TRUSTED.md`), WFI skipping (`aql-memprobe5`: 6 machines 6 v s 28 s wall vs 25 wall s per v s spinning, `SCENARIO_CONTRACT.md` §3). **Proven peripherals only, buildable now.**
- **Evidence.** MeterPeer logs every byte, IRQ edge and simulated register/timer read with virtual time; checks read (1) request bytes → answer bytes and virtual delta; (2) IRQ wake edge → handler action/answer; (3) access counter during idle windows. Firmware cannot write `peer.log`; it only drives UART and reads MMIO.
- **Deciding numbers.** Wake latency target **assumed** 5 ms with ≥25 % margin over measured 100 us + 1 us, quantised by 500 us tick; answer deadline quantised; idle access count counted (statement sentence + five solutions). Twin must first measure wake-to-log latency, sleep rounding and UART-wake vs IRQ-wake behaviour.
- **Mutants / alternatives / red team.** Mutants: busy-poll UART (access counter); sleep 1 s after work and miss a request (deadline); disable IRQ before sleep without re-check (dropped wake); timer 1.5 s (tick deadline); not re-arm/wrong source (missing answers). Accepted: tickless kernel vs fixed-tick `k_sleep` if limits pass; IRQ-driven vs workqueue answer. Red team: sleep and print a fixed answer — peer sends varied nonces and checks bytes and wake time.
- **Wall time.** 30 virtual s on one machine at TideMark's 26.3 s/30 v s (`tm02-l2one-1`) + 25 s build + 15 s host/validator ≈ **65 s**; two machines ≈ 85 s (estimate).
- **Could kill it.** (a) Tickless wake on UART RX in Zephyr/Renode; (b) access counter distinguishing sleep from polling. Cheapest spike **4–6 h**: one board + C# MeterPeer, 3 seeds; pass if wake time is deterministic and a polling tree fails the counter.
- **What the twin cannot observe.** Real current/energy (no power model; budget is access count/wake time); whether WFI was literally entered; UART wire time (0 v s measured, `TRUSTED.md`).

### C2. BACnetMSTP — building-automation bus with token passing

- **Story.** A stairwell fan-coil controller joins an office RS-485 token-passing bus: it takes the token when addressed, passes it when idle, answers who-is/read-property for its objects, and keeps the bus alive when another master dies.
- **New skill.** Master/slave token-passing MAC and MS/TP framing (preamble, CRC-8, address types, token timeout, reply-postponed, address claim). Nearest: **AquaLine** (Modbus RTU master polls; no token or multiple masters) and **VanGate** (CAN arbitration/filtering and ISO-TP; no token).
- **Levels.** L1: pure CRC-8, frame build/parse, token state and object table with host suite; loop answers who-is/read-property and passes token in slot order (~140 lines, assumed from AquaLine/TideMark shape). L2: lost-token recovery, `Reply_Postponed`, duplicate/address claim, second master arriving, silence (~120 added, assumed; both ≤250).
- **Topology.** 2–3 STM32F4 nodes on one RS-485 UART hub: participant + trusted master(s)/object node + trusted sniffer. UART hub proven (AquaLine, QuakeNet, PressGuard); sniffer role proven (`ps18`). **Proven peripherals only, buildable now.**
- **Evidence.** Trusted nodes log every received frame with virtual time and bytes; checks read (1) token handover order and hold times from frame timestamps; (2) reply bytes/object values against the requester's ask; (3) no transmission outside this node's token/reply windows and no corrupted/misaddressed frame accepted. Firmware cannot write other nodes' logs; frames arrive on the hub.
- **Deciding numbers.** Exact frame bytes/CRC/address counted; token hold and reply latency quantised by 500 us tick, **assumed** limits with ≥25 % margin; retry count counted (statement + five solutions). Twin first measures hub frame delivery ordering/latency and simultaneous-node broadcast.
- **Mutants / alternatives / red team.** Mutants: CRC-8 wrong poly/span (frame rejected); token held too long (hold check); transmit outside token (bus discipline); reply-postponed ignored (peer reply collides); address claim wrong or not re-claimed (claim check). Accepted: slot-order vs next-master rotation if rules allow both; direct vs segmented read-property reply. Red team: fixed "yes" for every read-property — peer asks two objects with different values/ids on different seeds; sniffer catches token violations.
- **Wall time.** 3 nodes, 30 virtual s at ~0.43 wall s per machine-virtual s (QuakeNet 7 machines 62 v s ≈185 s, `ROADMAP.md` row 17) ≈ 39 s Renode + 25 s build + 20 s host/validator ≈ **85–95 s** (estimate).
- **Could kill it.** (a) MS/TP timing assumes bus byte time, which the UART hub does not model (`undaverde/SPEC.md` §9); (b) timing constants are from memory and need a text check (`mb01` lesson). Cheapest spike **3–4 h**: two trusted nodes + participant token rotation for 30 v s; pass if timestamps/ordering repeat. Fallback: grade frame order and timeout violations, not slot durations.
- **What the twin cannot observe.** RS-485 electrical collisions and byte time; per-node reception microseconds; bit errors below a whole frame; bus termination.

### C3. StackWatch — crash recorder that survives reset

- **Story.** A field pump controller crashes occasionally; after reset it must leave a readable record of the fault, its address and stack, and put outputs in a safe state.
- **New skill.** Cortex-M fault handlers, CFSR/HFSR/MMFAR/BFAR and stacked-frame decode, stack-overflow detection, and a CRC-protected record in MRAM that survives watchdog/bench reset. Nearest: **TideMark** (handles an external chip's brown-out/bad PROM; not CPU faults) and **SkyPatch** (flash journal records controlled update events, not CPU exceptions).
- **Levels.** L1: pure `fault_class`, stacked-PC extraction and record build/validate with host suite; handler writes one record and sets safe output (~140 lines, assumed). L2: stack canary/MPU guard, MemManage/BusFault/UsageFault distinction, multiple records with generation/CRC, watchdog reset and post-boot UART dump, bad-pointer path from a trusted device (~100 added, assumed; both ≤250).
- **Topology.** One STM32F4 + MRAM window at `0x60000000` (proven across cuts, `s1-probe-4`, `carpatsat/SPEC.md` §2) + reset macro with RAM fill (`power_cut`, proven in SkyPatch) + UART log hook + C# injector handing a bad pointer/register over SPI/memory, logging when. Fault entry and register observability in Renode 1.16.1 are **assumed, spike**.
- **Evidence.** After each injected fault the harness dumps MRAM and reboots; checks read (1) record fault class/PC/address/stack against the injector log outside the machine; (2) post-boot UART dump bytes and reset-to-dump time against the record; (3) safe output line/GPIO edge within the deadline, from a C# pin observer. Firmware cannot write the dump or injector log.
- **Deciding numbers.** Exact fault class/address counted; dump and safe-state latency quantised by 100 us/500 us, **assumed** 5/10 ms with ≥25 % margin; no lost fault counted (statement + five solutions). Twin first measures fault entry cost, register availability in Renode, reset+MRAM behaviour.
- **Mutants / alternatives / red team.** Mutants: handler resets without writing (no record); wrong stacked-frame offset (wrong PC); clear CFSR before reading (unknown class); bad record magic/CRC (rejected after boot); guard missed so overflow undetected (overflow row). Accepted: 8- vs 16-word header; one record with sequence vs ring of records if newest is found. Red team: always write a fixed plausible record — injector varies fault kind/address; RAM-only record fails after RAM fill and MRAM dump.
- **Wall time.** Three 5–10 v s runs on one machine at ~1.3 wall s/v s (`drv01-q7b`: 39 s/30 v s) + resets ≈ 25–30 s Renode + 25 s build + 15 s host/validator ≈ **65–75 s** (estimate).
- **Could kill it.** (a) Renode/Zephyr may not expose CFSR/MMFAR or enter faults as expected; (b) deterministic stack overflow. Cheapest spike **5–6 h**: null store, divide-by-zero, bad function pointer, overflow; pass if class/address match all four and logs repeat.
- **What the twin cannot observe.** Real watchdog hardware timing (reset macro is the reset); stack contents beyond the fill pattern; exact exception entry cycles; whether the fault was genuine if the injector is compromised.

### C4. DLMSlink — smart-meter optical port with HDLC segmentation and windowing

- **Story.** A three-phase meter's optical service port serves a handheld reader: long registers arrive in several HDLC frames, the reader uses a sliding window with RR/RNR, and a bad or truncated frame must not lose the association.
- **New skill.** HDLC flags/byte stuffing/CRC-16/32, segmentation/reassembly, RR/RNR window flow control with sequence numbers, association timeout and half-duplex turn-around. Nearest: **AquaLine** (single-frame Modbus request/response; no segmentation/windows) and **TideMark** (SPI sensor frames; no transport layer).
- **Levels.** L1: pure CRC, escape/unescape, frame parser and window state with host suite; answers single-frame gets and reassembles a 2-frame request (~150 lines, assumed). L2: multi-frame response segmentation, RR/RNR, retransmission after lost/bad sequence, association timeout/abort, turn-around (~110 added, assumed; both ≤250).
- **Topology.** One STM32F4 + trusted Zephyr meter-reader on a UART hub with line log; optical half-duplex is request/response on the hub (collisions not modelled, `undaverde/SPEC.md` §9). UART hub proven; **proven peripherals only** (a protocol standard read is still needed).
- **Evidence.** Trusted reader logs bytes with virtual time; checks read (1) HDLC flags/stuffing/CRC/addressing/sequence; (2) reassembled payload values against the reader's request and register values; (3) window count, RR/RNR honouring, no duplicate/lost segment. Firmware cannot write the reader log; only sends UART bytes.
- **Deciding numbers.** Frame correctness/counts exact; window size counted (statement sentence + five solutions); timeouts quantised by 500 us tick, **assumed** 100 ms limit with ≥25 % margin; payload exact. Twin first measures hub turn-around latency (UART output 0 v s, `TRUSTED.md`), ordering and timestamp resolution.
- **Mutants / alternatives / red team.** Mutants: CRC init/span wrong (rejected); no 0x7D unescape (parse fails); segment order wrong or middle segment dropped (payload mismatch); RNR ignored (window check); no retransmit after dropped sequence (reader never gets payload). Accepted: window 2 vs 4 (if any window allowed); split at byte vs register boundary. Red team: return fixed example/cached values — reader asks seed-drawn registers/values; segment count and payload compared with seed.
- **Wall time.** 2 nodes, 20 virtual s at ~0.4–0.5 wall s per machine-virtual s (between TideMark 0.88 single and QuakeNet 0.43) ≈ 16–20 s Renode + 25 s build + 15 s host/validator ≈ **60–70 s** (estimate).
- **Could kill it.** (a) Standard timeout/segmentation rules are from memory and need a text read (no network); (b) strict wire timing impossible (no byte time). Cheapest spike **3–4 h**: hub ordering/latency measurement plus document read; grade bytes/order/deadlines on virtual time.
- **What the twin cannot observe.** UART bit time/baud (0 v s), optical echo/collision, inter-character gaps, whether firmware waited for RNR if the reader was slow enough not to overrun.

### C5. TimeCage — fixed-priority task scheduler with overrun containment

- **Story.** A lab oven runs four periodic jobs (sensor, control law, alarm scan, status blink) with different periods; when the heater job overruns, the safety job must still make its deadline and the miss must be logged.
- **New skill.** Rate-monotonic/fixed-priority scheduler design from a task table, timer-driven releases, measured job execution time from GPIO pulses, deadline-miss detection, overrun containment and mode change. Nearest: **HALO** (fixes three bugs in existing code; no task design or WCET measurement) and **UndaVerde** (lamp phase timing in a cooperative loop).
- **Levels.** L1: pure priority/deadline-test/tick arithmetic with host suite; cyclic or threaded loop running four jobs with start/end GPIO pulses (~130 lines, assumed). L2: preemptive fixed-priority threads, per-job WCET accounting, overrun watchdog, emergency mode table keeping the safety deadline, UART miss log (~110 added, assumed; both ≤250).
- **Topology.** One STM32F4 + C# `PinLog` receiving 8 GPIO outputs through the proven GPIO-port map (`drv01-q5e`); timers proven (`drv01-q4`). **Proven peripherals only, buildable now.** Input-direction fallback is not needed for outputs.
- **Evidence.** `pinlog.log` records every marker edge with virtual us; checks read (1) job start edges vs period grid and release latency; (2) start-to-end pulse widths vs the deadline table; (3) reported miss matches the late edge and the safety job still meets its deadline during overrun/mode change. Firmware cannot write the pin log.
- **Deciding numbers.** Periods/deadlines from the written table, quantised by 500 us tick/100 us quantum; **assumed** a fixed workload's pulse width repeats across runs (measure first; else grade only edges/deadlines); miss-detection latency **assumed** ≤2 periods with ≥25 % margin. Twin first measures pulse-width repeatability and thread-switch/GPIO latency.
- **Mutants / alternatives / red team.** Mutants: wrong priority order (RM test and missed deadline); release one tick off (period grid); no overrun detection (miss not logged); overrun starves safety job (safety deadline); mode change drops safety job (mode table). Accepted: cyclic executive if deadlines hold; different priority ties allowed by written rule. Red team: pulse edges around an empty job — assert control output reflects the plant value presented in that period; hung safety job caught by missing edges (LEDGER 19:14: budget is not a liveness check).
- **Wall time.** One machine, 20 virtual s at 26.3 s/30 v s (`tm02-l2one-1`) ≈ 17–20 s Renode + 25 s build + 15 s host/validator ≈ **60–65 s** (estimate).
- **Could kill it.** (a) Execution-time evidence may quantise to the 100 us quantum or vary with host load (`drv01` shows 0..13 us CS pulses); (b) GPIO output capture only was measured, which is enough here. Cheapest spike **4–5 h**: two runs of a fixed 1000-iteration job with start/end pulses; pass if widths repeat byte for byte, else grade edges only.
- **What the twin cannot observe.** Real instruction cycles/cache, exact preemption cost, host CPU load, interrupts not raised by the model.

### C6. Spindle — brushless spindle driver with Hall commutation and current limit

- **Story.** A CNC bench spindle has a three-phase brushless motor with Hall sensors and an H-bridge; the driver starts, holds speed under load, never exceeds phase current, and trips safely on stall.
- **New skill.** Six-step BLDC commutation from Hall states, PWM duty and dead-time, phase-current limiting, speed PI with anti-windup, stall/over-current trip. Nearest: **UnderDeck** (aerial complementary filter + PID; no motor, Hall commutation or electrical plant) and **GaraVoce** (fixed-point audio filtering; no actuator).
- **Levels.** L1: pure Hall→phase table, scaling, PI step and clamps with host suite; loop with open-loop ramp and closed-loop speed (~150 lines, assumed). L2: load steps, current-limit clamp, dead-time, stall detection, fault trip and restart hysteresis (~110 added, assumed; both ≤250).
- **Topology.** One STM32F4 TIM1 PWM + trusted C# `MotorPlant` at 1 kHz over a memory-mapped hub (TIM PWM and C# hub proven in UnderDeck), Hall inputs driven by the model (model→GPIO input **spike**). Speed/load drawn per seed.
- **Evidence.** `motor.log` records every PWM compare, Hall edge, phase current, rotor angle/speed and fault flag; checks read (1) speed tracks drawn target/load inside the band from plant state; (2) phase current never exceeds the drawn limit and duty obeys dead-time; (3) drawn jam causes PWM off/fault within the deadline, no restart without command. Firmware cannot write the plant log; only writes registers the plant sees.
- **Deciding numbers.** Speed error **assumed** ±5 %, drawn worst over two bases of 1000, 25 % margin; current limit fixed by construction with plant margin; stall trip quantised/drawn with 25 % margin; commutation sequences counted (statement + five solutions). Twin first measures plant cost at 1 kHz and GPIO-input drive.
- **Mutants / alternatives / red team.** Mutants: wrong Hall table entry (stall/reverse); reversed duty or missing dead-time (plant current spike); PI without anti-windup (overshoot); current limit ignored (current check); stall undetected (trip check). Accepted: PI vs bang-bang speed control if band/current pass; two duty blending schemes if plant allows. Red team: fixed safe constant duty that happens to hit one target — seed draws targets/loads/stall; copying the plant speed register 1:1 ignores drawn plant gain and fails load steps.
- **Wall time.** One machine, 10 virtual s at UnderDeck's ~1 wall s/v s for 1 kHz (`ROADMAP.md` row 3: 50 s flight ≈50 s wall) + 25 s build + 15 s host/validator ≈ **50–60 s** (estimate; plant cost to measure).
- **Could kill it.** (a) Plant stability/cost at 1 kHz; (b) C# model driving STM32 GPIO inputs unmeasured. Cheapest spike **4–5 h**: toy plant emitting Hall edges and reading PWM for 10 v s; pass if logs repeat and wrong commutation stalls.
- **What the twin cannot observe.** Real inductance/back-EMF waveforms, analog current-sense noise/ADC, nanosecond dead-time, PWM carrier beyond the timer model, thermal drift.

### C7. MPPT — solar charge controller with a boost converter plant

**Probed on 1 Jan** ([mppt-probe](../spikes/mppt-probe/README.md)): no for energy lost over a whole run with one panel; a second probe with two panels and windows after each change decides.

- **Story.** A weather-station charger extracts power from a 12 V solar panel into a battery through a boost converter, finds the maximum power point as clouds pass, never overcharges, and survives a panel short.
- **New skill.** Perturb-and-observe MPPT on a switching converter plant, input-voltage/inductor-current control, duty clamp, battery charge-state protection and restart. Nearest: **VoltChain** (battery SoC/OCV/OV/UV/OT and balancing; no converter or MPPT) and **UnderDeck** (PID plant; no energy conversion or MPPT trade-off).
- **Levels.** L1: pure duty-step/MPPT update, power estimate, battery clamp with host suite; loop running P&O on a slow plant (~130 lines, assumed). L2: drawn PV curve and cloud steps, current limit, CV/CC transition, panel-short and battery-full trips, restart hysteresis (~120 added, assumed; both ≤250).
- **Topology.** One STM32F4 + trusted C# `SolarPlant` at 1 kHz memory-mapped hub reading PWM duty and logging panel/battery voltage/current and true available power (timer PWM + hub proven UnderDeck). New plant model; no new peripheral interface.
- **Evidence.** `solar.log` records true PV parameters, duty, voltages/currents and mode; checks read (1) harvested fraction of the seed's true maximum in the plant log, beside a fixed-duty baseline (LEDGER 10:14 rule); (2) battery voltage/current never exceeds drawn limits and CV tapers; (3) short/full event → PWM off in time and restart only on recovery. Firmware cannot write the plant log.
- **Deciding numbers.** Harvest fraction drawn, limit ≥25 % below reference worst over two bases and well above the fixed-duty baseline (or it does not measure MPPT); protection limits fixed by construction with plant margin; trip latency quantised/plant-tick. Twin first measures plant step cost and P&O convergence at chosen step/frequency; no ADC needed.
- **Mutants / alternatives / red team.** Mutants: perturbation fixed one way (off MPP); MPPT frozen on cloud step; over-voltage unchecked; current limit ignored; immediate restart after fault. Accepted: P&O vs incremental-conductance if harvest/protection pass; two duty step sizes if limits hold. Red team: fixed duty tuned to the mean curve — cloud step and baseline check fail; print plant true power instead of computing from V/I — plant exposes only V/I to firmware.
- **Wall time.** One machine, 10 virtual s at 1 kHz ≈ 10–13 s Renode + 25 s build + 15 s host/validator ≈ **50–60 s** (estimate).
- **Could kill it.** (a) Harvest-fraction limit may sit on the plant like CarpatSat's energy floor; (b) P&O needs enough virtual time. Cheapest spike **4–5 h**: toy PV/battery plant plus fixed-duty baseline, 5 seeds; pass if simple P&O harvest is ≥2× baseline maximum with deterministic logs.
- **What the twin cannot observe.** Inductor current ripple, switching harmonics, analog sensing errors (unless drawn), panel temperature, true stored energy beyond model battery state.

### C8. MedPanel — infusion-pump alarm panel on a rotary encoder and display

- **Story.** A hospital infusion pump has a two-line display, a rotary encoder and a silence key; it shows drug/rate/volume from a trusted pump plant, raises occlusion/empty/air alarms with priorities, latches until acknowledged, and re-alarms if the condition persists.
- **New skill.** Human-interface alarm management: quadrature encoder decode and debounce, threshold hysteresis, alarm priority arbitration, latch/acknowledge/re-alarm timing, safe display updates. Nearest: **PinVault** (keypad PIN/tamper; no display, priority or encoder) and **PressGuard** (two-hand/safety channels; no HMI state machine).
- **Levels.** L1: pure encoder decode, debounce, alarm truth table and priority selector with host suite; status-line loop (~130 lines, assumed). L2: hysteresis and latch/ack/re-alarm timer, occlusion vs empty priority, volume integration from plant flow, silent/audible state, change-only display updates (~120 added, assumed; both ≤250).
- **Topology.** One STM32F4 + trusted C# `PanelPlant`: encoded A/B/key GPIO inputs with drawn bounce, plant state (flow, reservoir, occlusion, drawn alarm times), SPI display model with CS GPIO (SPI device model proven `drv01-q5e`; model→GPIO input **spike**). Display is a text-register model.
- **Evidence.** `panel.log` records every display frame written over SPI with virtual time, input edges driven, and true plant state; checks read (1) alarm appears on display and audible GPIO in time, with right priority; (2) hysteresis: hovering value does not chatter and alarm clears/latches per rule; (3) encoder changes the right field by right count, bounce does not double-move, silence/ack suppresses then re-alarms at the drawn period. Firmware cannot write `panel.log`.
- **Deciding numbers.** Alarm onset **assumed** 200 ms limit over plant tick/100 us quantum, reference at 50 ms (25 % margin by construction); debounce window fixed against 5–20 ms drawn bounce with margin; re-alarm period timed/counted from statement; priority exact. Twin first measures GPIO-input drive, SPI display write latency and encoder edge injection at 100 us.
- **Mutants / alternatives / red team.** Mutants: raw count without debounce (bounce check); no hysteresis (chatter); alarm never clears or never latches (re-alarm); low priority hides high (priority); encoder quarter-count wrong (selection). Accepted: stable-window vs edge-lockout debounce if bounce spec allows; full redraw vs diff update (no flicker rule). Red team: alarm straight from a debug flag without the state machine — seed-drawn event timelines need right priority/latch/re-alarm; fixed t=5 s alarm fails other seeds.
- **Wall time.** One machine, 15 virtual s at 100 Hz ≈ 15–20 s Renode + 25 s build + 15 s host/validator ≈ **60–65 s** (estimate).
- **Could kill it.** (a) C# model driving STM32 GPIO inputs unmeasured; (b) display/bounce model cost. Cheapest spike **4–5 h**: encoder and key edges from the model to the board at 100 us, SPI display frames back, two runs equal; pass if edge timing is deterministic and bounce is rejected by a window.
- **What the twin cannot observe.** LCD flicker/contrast/pixel timing, human reaction time (ack comes from the model at a drawn time), buzzer frequency, encoder detents.

### C9. FlashFTL — SPI NOR flash translation layer with bad blocks and GC

- **Story.** A data logger stores records in a raw SPI NOR flash with factory bad blocks and wear; power can fail during garbage collection; the board must present a simple append/read log that survives cuts.
- **New skill.** Flash translation layer: erase-before-program, logical-to-physical map, bad-block retirement, ECC encode/decode, garbage collection, cut recovery. Nearest: **GhostTag** (40-byte journal with leases and energy budget; no mapping, GC or ECC) and **PinVault** (lock journal with page turnover/torn erase; no bad blocks or translation layer).
- **Levels.** L1: pure ECC (e.g., SECDED Hamming), record CRC, map validation and mount/scan with host suite; append/read on a healthy chip (~140 lines, assumed). L2: erase/program protocol, bad-block mark/remap, GC copying live pages, cut-safe GC commit, reboot recovery (~130 added, assumed; both ≤250).
- **Topology.** One STM32F4 + trusted C# `NorFlash` on SPI1 with CS GPIO (SPI model proven `drv01-q5e`; flash erase/program model new) + `power_cut` and flash dump (proven SkyPatch). Whether an external SPI model's array survives reset/power cut without re-init is **spike** (MRAM survives `s1-probe-4`, external flash model not measured).
- **Evidence.** `norflash.log` records every command/byte, erase/program busy time, injected cell errors, and the model array is dumped by the harness; checks read (1) no program to non-erased word; (2) records read back equal to what was written in the dump after each cut and at end; (3) bad blocks retired, drawn single-bit error corrected, double-bit not accepted, mount finds newest committed record. Firmware cannot write log/dump.
- **Deciding numbers.** Model busy times fixed by construction; record/ECC counts exact; cut points enumerated over operations (LEDGER 19:58: enumerate the discrete cut space, fly predicted worst seeds) with every cut requiring newest committed record intact; no noisy continuous limit. Twin first measures command timing, erase wall cost, and cut state retention.
- **Mutants / alternatives / red team.** Mutants: program without erase (violation logged); ignore bad-block list (wrong data); single-bit uncorrected or double-bit accepted; GC drops live page; GC map switch not atomic and cut between (cut check). Accepted: static two-sector mapping vs log-structured if capacity/cut rules pass; any ECC implementation if the statement fixes correction/detection counts. Red team: empty map each boot and report success — pre-cut records must be readable; never erase so first write works and reuse fails — reuse/capacity check.
- **Wall time.** One machine + SPI flash, ~20 virtual s with several cuts ≈ 20–25 s Renode + ~10 s reset runs + 25 s build + 20 s host/validator ≈ **80–90 s** (estimate).
- **Could kill it.** (a) Flash model state across cut/reset; (b) erase busy time vs wall cost. Cheapest spike **5–6 h**: C# NorFlash on SPI, cut mid-program/mid-erase, dump after reset; pass if array matches model and two runs replay byte-identically.
- **What the twin cannot observe.** Wear physics beyond model counters, real SPI clock/8 us per byte (0 v s, `TRUSTED.md`), write-disturb, retention.

### C10. StreamGate — Ethernet TCP telemetry concentrator with slow-consumer backpressure

- **Story.** Three sensor boards push telemetry over Ethernet to a concentrator that forwards to two operator clients; one client is slow, another disconnects and reconnects, and no record may be lost or block the fast client.
- **New skill.** TCP stream framing, partial reads/writes, bounded per-client buffering under backpressure, reconnect and duplicate suppression, dead-peer detection. Nearest: **ColdGate** (Modbus TCP-to-RTU bridge with transaction ids; request/response, no multi-client streaming backpressure) and **SkyPatch** (radio update with gateway/raider; no TCP).
- **Levels.** L1: pure frame codec (length+CRC or COBS), ring buffer and duplicate filter with host suite; one client receiving framed telemetry and status request (~160 lines, assumed). L2: two clients plus reconnecting source, per-client backpressure and bounded queue, duplicate suppression, graceful close (~100 added, assumed; both ≤250).
- **Topology.** 3 STM32F746 boards on a Renode Ethernet switch: participant concentrator, trusted source, trusted client(s); fixed-link PHY, `CONFIG_TEST_RANDOM_GENERATOR=y`, quantum ≤100 us tick (proven `eth02`); switch `FrameProcessed` capture with master time, byte-identical replays (proven `eth02`). **Ethernet proven**; multi-client server assumed (ColdGate probe served two clients, 60 v s 125 s, `STATUS.md` 23:58).
- **Evidence.** Switch capture and peer logs record frames/bytes with master time; checks read (1) each source record appears once and in order at each healthy client from captured bytes; (2) slow client: queue stays bounded, fast-client latency within limit, slow data follows stated loss policy; (3) reconnect: no duplicate accepted, recovers within deadline. Firmware cannot write capture/peer logs.
- **Deciding numbers.** Fast-client latency **assumed** 50 ms over measured 165–265 us RTT (`eth-probe` README), quantised by 100 us quantum with 25 % margin; queue bound counted (statement + five solutions); duplicate count exact; reconnect deadline **assumed** 1 s quantised. Twin first measures multi-client TCP, retransmission visibility, and link state across a machine reset.
- **Mutants / alternatives / red team.** Mutants: assume `send()` writes all (partial-write check under slow client); buffer one record (overflow); no duplicate filter (duplicate check); blocking send starves fast client (latency); no dead-peer detection (reconnect). Accepted: ring drop-oldest vs drop-newest only if statement fixes policy; poll vs callback loop; thread-per-client vs event loop if deadlines pass. Red team: forward raw bytes or print "ok" — client decodes sequence/payload; old frame replayed after reconnect caught by duplicate filter; dropping slow client fails its policy check.
- **Wall time.** 3 F746 machines, 30 virtual s at measured 66.2 s Renode (`eth02-cost3`, 726 MiB) + ~25 s build + 20 s host/validator ≈ **115–125 s** (estimate); 20 v s ≈ 90–100 s.
- **Could kill it.** (a) RX-descriptor bursts "not tested" (`eth-probe` README); (b) cluster load can double wall time (LEDGER 00:21). Cheapest spike **4–5 h**: three F746 nodes, 100 fps source, slow + reconnecting clients, 10 v s; pass if capture shows exact frames and repeat is byte-identical.
- **What the twin cannot observe.** Real PHY/link negotiation (fixed-link only), cable/switch latency, RX descriptor overflow, TCP congestion-window subtleties, IPv6 (off).

### C11. RailLock — railway route interlocking with point machines

- **Story.** A junction signal box has two signals and three point machines; the signaller asks for a route, the firmware locks conflicting routes, moves/proves the points, clears the signal only when the route is proved, and releases it as track circuits clear in sequence.
- **New skill.** Route-interlocking table logic: route locking, flank protection, approach locking, sequential release by track occupation, point command/correspondence timeout, signal aspect edges. Nearest: **PressGuard** (safety channels and telegrams; no routes, points or track sequence) and **UndaVerde** (traffic phase sequencing; no point machines or route locking).
- **Levels.** L1: pure route table/conflict matrix, correspondence timer and aspect function with host suite; one route loop (~150 lines, assumed). L2: conflicting routes, flank protection, approach timer, sequential release, point failure/out-of-correspondence, emergency release under written conditions (~120 added, assumed; both ≤250).
- **Topology.** One STM32F4 + trusted C# `InterlockingPlant` with GPIO inputs (track circuits, point correspondence, aspects, buttons) and outputs (point commands, aspects); model simulates drawn point travel 1–2 s, per-seed train script, drawn point failure, logs every edge (output capture proven `drv01-q5e`; input drive **spike**).
- **Evidence.** `rail.log` records commands/feedback/lamp edges, true train position and point state; checks read (1) no conflicting routes/points/signals and no clear without all points proved and circuits clear; (2) sequence: clear only after correspondence, point move timeout, danger before points move under a locked route; (3) release in drawn occupation order, approach timer holds, emergency release only under written condition. Firmware cannot write the plant log.
- **Deciding numbers.** Safety properties exact/counted (statement + five solutions); point timeout/approach timer/release latency quantised by 500 us tick, **assumed** limits (e.g., 5 s point move, compressed approach lock) with 25 % margin; train script per seed (deterministic, no random passengers — avoids elevator failure). Twin first measures GPIO-input drive, plant tick cost, edge quantisation.
- **Mutants / alternatives / red team.** Mutants: clear without correspondence; no flank protection; approach timer missing/short; release on first not last circuit; no point timeout or clear while moving. Accepted: table-driven vs per-route function with same truth table; normal vs sequential release if statement allows. Red team: hard-code the example route/button — seed draws route and press time; plant compares actual outputs. All-red-always passes safety only; positive checks need the requested route.
- **Wall time.** One machine + C# plant, 60 virtual s (bench compressed route sequence) at ~1 wall s/v s ≈ 60 s Renode + 25 s build + 15 s host/validator ≈ **100–115 s** (estimate; 30 v s if bench allows).
- **Could kill it.** (a) Teaching overlap with PressGuard; (b) input drive and plant cost. Cheapest spike **4–5 h**: C# plant + scripted train; pass if a simple correct interlock clears and a conflicting-route mutant is caught within 30 v s.
- **What the twin cannot observe.** Relay/point electrical behaviour, track-circuit physics, mechanical travel beyond model delay, lamp optics.

### C12. StepperStage — stepper motion stage with acceleration profiles and homing

- **Story.** A microscope sample stage moves on two stepper axes with endstops; the user asks for a target in millimetres and the firmware accelerates, cruises, decelerates, hits it without losing steps, homes safely and queues two moves.
- **New skill.** Step-pulse timing from a timer with trapezoidal/S-curve profiles, motion queue, homing/endstop handling and position accounting without an encoder. Nearest: **UnderDeck** (continuous PID on a floating plant; no step pulses/profiles/endstops) and **Spindle** (commutation and electrical current; stepper motion is pulse timing and kinematics).
- **Levels.** L1: pure profile calculator (`steps_for`, ramp timing, step interval) and queue functions with host suite; GPIO step/direction loop reading endstops (~130 lines, assumed). L2: queued moves with lookahead, deceleration into endstop/home, soft limits, drawn slip detection (~120 added, assumed; both ≤250).
- **Topology.** One STM32F4 + trusted C# `StagePlant` memory-mapped hub logging step/direction edges with virtual time, true position, endstops at drawn positions and a drawn slip event; GPIO output capture proven `drv01-q5e`, timer/hub proven UnderDeck; input drive **spike**.
- **Evidence.** `stage.log` records every pulse/direction edge, true position, endstop state; checks read (1) final true position equals request within one step and no loss under limits; (2) acceleration/velocity bounds from edge intervals, no interval below minimum; (3) no step into a closed endstop beyond stall allowance, home established, fault on drawn slip or soft limit. Firmware cannot write the plant log.
- **Deciding numbers.** Position ±1 step exact/counted (statement + five solutions); max velocity/accel fixed by construction with timer quantisation (100 us/500 us) and 25 % margin; move/homing times drawn with worst-of-N; slip detection quantised. Twin first measures step-edge interval stability and plant cost.
- **Mutants / alternatives / red team.** Mutants: constant speed no ramp (accel bound); off-by-one steps (position); axis direction inverted (position); endstop ignored (limit); slip undetected (fault). Accepted: trapezoidal vs S-curve if both limits pass; lookahead queue vs stop-between-moves if time allows. Red team: emit all steps at max rate or round every target to the example — seed draws signed targets on both axes/reversals; plant checks pulses vs request and profile check catches the rate.
- **Wall time.** One machine, 10 virtual s at ~1 wall s/v s ≈ 10–13 s Renode + 25 s build + 15 s host/validator ≈ **50–60 s** (estimate).
- **Could kill it.** (a) 500 us tick caps step rate (choose speeds that fit); (b) plant simple if only pulses are counted. Cheapest spike **3–4 h**: 1 kHz plant, step edges near tick boundary, two runs equal; pass if intervals repeat.
- **What the twin cannot observe.** Stepper torque/resonance/missed steps (only drawn slip), vibration, endstop bounce beyond model, microstepping currents.

### C13. KalmanAtt — inertial attitude estimator with a 2-state Kalman filter

- **Story.** A flight controller reads gyro and accelerometer from a trusted IMU; it estimates pitch/roll and gyro bias with a Kalman filter, rejects a vibration/outlier sample, and holds attitude through a short accelerometer loss.
- **New skill.** Fixed-point Kalman filter: predict/update, covariance symmetry/clamp, innovation gating, gyro-bias state, sensor-loss holdover. Nearest: **UnderDeck** (complementary filter + PID; alpha blend with no covariance/bias/gating) and **QuakeNet** (STA/LTA accelerometer detector; no state estimator).
- **Levels.** L1: pure predict/update, covariance update, innovation gate and fixed-point helpers with host suite; 100 Hz roll/pitch loop printing estimates (~140 lines, assumed). L2: gyro-bias state, accelerometer fault/outlier gating, holdover on gyro, covariance sanity/clamp (~100 added, assumed; both ≤250).
- **Topology.** One STM32F4 + trusted C# `ImuPlant` at 100–200 Hz memory-mapped hub logging true attitude/rates, raw samples with drawn noise/bias/vibration and fault times (hub/timer pattern proven UnderDeck). No new peripheral interface.
- **Evidence.** `imu.log` records true attitude, raw sensor values and faults; UART hook logs estimated angles with virtual time; checks read (1) error against true attitude under motion/bias ramp; (2) error bounded on drawn bad accel sample; (3) gyro holdover keeps error under limit during accel loss and re-converges after. Firmware cannot write `imu.log`; UART text compared to plant truth.
- **Deciding numbers.** Estimation error must be class drawn (controlled drawn disturbance, 25 % over two bases) or the contract's class `noise` only if noise is the plant's own with sigma ≥4.5 over ≥2000 draws (LEDGER 17:10); convergence time quantised by 100 Hz period with 25 % margin; outlier rejection counted (sample moves estimate ≤X). Twin first measures filter error distribution vs plant noise; decide limit class before fixing limits.
- **Mutants / alternatives / red team.** Mutants: covariance update sign wrong (diverges); bias state removed (bias ramp error); innovation gate removed (bad sample moves estimate); stale accel used in holdover; no covariance clamp (fixed-point overflow). Accepted: 2-state roll/pitch vs quaternion if limits pass; different Q/R if limits pass — host suite asserts only statement rules (LEDGER 16:33). Red team: copy accel angle only — fails under acceleration/vibration or gyro holdover; constant output fails motion seeds; plant exposes only noisy sensors, not truth.
- **Wall time.** One machine, 15 virtual s at 100–200 Hz ≈ 15–20 s Renode + 25 s build + 15 s host/validator ≈ **60–65 s** (estimate).
- **Could kill it.** (a) Error limit may need the noise class or have small worst-of-N margin; (b) overlap with UnderDeck's sensor-fusion teaching. Cheapest spike **4–5 h**: native flight of fixed-point Kalman vs complementary filter, 1000 seeds, two bases; pass if separation and margin are clear.
- **What the twin cannot observe.** Real MEMS vibration/quantisation beyond model, fixed-vs-float CPU timing (values still checked), temperature drift, magnetometer/yaw, motor vibration.

### C14. PartiSafe — MPU-isolated plugin supervisor

- **Story.** A building controller runs a third-party thermostat-curve plugin beside a fan-coil control loop; a buggy plugin walks off an array, and the supervisor must contain the fault, keep the fan-coil loop running, restart the plugin and report the fault.
- **New skill.** MPU region programming and privilege separation: unprivileged plugin with its own stack/data, MemManage containment, supervisor recovery. Nearest: **StackWatch** (fault diagnosis/crash record; no isolation or privilege separation) and **HALO** (priority/mutex bugs; no MPU).
- **Levels.** L1: pure region-layout/fault-cause/restart-state functions with host suite; supervisor sets one MPU guard around plugin stack and catches overflow (~140 lines, assumed). L2: separate code/data/stack regions, unprivileged thread, SVC interface, containment/restart backoff, fault counter/record, safe output while plugin down (~120 added, assumed; both ≤250).
- **Topology.** One STM32F4 + trusted C# fan-coil plant on a GPIO/memory-mapped interface (UnderDeck hub pattern) + harness-triggered bad plugin access (plugin index comes from a trusted device value). MPU and unprivileged Zephyr threads on STM32F4 **unproven, spike**.
- **Evidence.** `plant.log` records fan-coil outputs and the shared sentinel/plugin mailbox; checks read (1) plant output edges continue without gap through the fault; (2) sentinel/neighbour memory intact after the bad access (MPU on); (3) plugin generation increments after restart, fault count matches injections, and a corrupt generation does not pass. Firmware cannot write the plant log; faulting access is driven by a trusted device value.
- **Deciding numbers.** Supervisor loop deadline/jitter quantised by 100 us/500 us, **assumed** ≤2 ms with 25 % margin; containment counted (no corruption of supervisor/plant state; statement + five solutions); restart time counted/quantised. Twin first measures MPU fault delivery and unprivileged-thread syscalls in Renode/Zephyr.
- **Mutants / alternatives / red team.** Mutants: MPU never enabled (sentinel corrupted); plugin region all-access (supervisor data corrupted); plugin stays privileged (write succeeds); supervisor faults too (loop stops); no restart/endless restart (generation check). Accepted: fixed vs dynamic region layout if protection holds; SVC-only vs MPU-protected mailbox interface. Red team: swallow the fault in `k_thread` without MPU — sentinel corruption shows; fake "fault" print without MPU — injector hits another address and sentinel check fails.
- **Wall time.** One machine, 10 virtual s ≈ 10–13 s Renode + 25 s build + 15 s host/validator ≈ **50–60 s** (estimate).
- **Could kill it.** (a) Zephyr/Renode MPU and userspace support may be missing; (b) crafting a plugin that misbehaves naturally without a shortcut. Cheapest spike **5–6 h**: Zephyr 4.4.1 unprivileged thread writing a bad address; pass if MemManage reaches supervisor and plant pulse continues.
- **What the twin cannot observe.** Real bus-fault/unaligned/exec-never details beyond MPU regions, memory timing, stack use beyond the guard address, side channels.

## 3. Ranking

Scores 1–5: (a) novelty of the skill (5 = no existing row is close), (b) exactness of judgment
from trusted evidence (5 = exact bytes/edges/state with deterministic model), (c) build cost in
the lab's five build steps (1 = cheapest, 5 = heaviest: new plant/protocol and a risky spike),
(d) risk (1 = low, 5 = likely to die in a spike). Order is the build order: novelty first,
then exactness, then cost and risk. One sentence per cell.

| Rank | Candidate | (a) new | (b) judged | (c) cost | (d) risk | Reason (a / b / c / d) |
|---:|---|---:|---:|---:|---:|---|
| 1 | Tickless | 5 | 5 | 3 | 2 | (a) no row sleeps or grades wake latency; (b) every fact is a UART byte, IRQ edge or device-access count with virtual time; (c) reuses UART hub, `LimitTimer` and IRQ line, one new C# peer; (d) only risk is tickless wake behaviour, settled by one short spike |
| 2 | BACnetMSTP | 5 | 5 | 3 | 2 | (a) token-passing MAC is absent from AquaLine/VanGate/QuakeNet; (b) frame bytes, hold times and replies sit in trusted node logs; (c) proven UART hub and a Zephyr master, one protocol state machine; (d) bus byte-time is invisible but open-spec rules can be graded on frame order/time stamps |
| 3 | StackWatch | 5 | 4 | 4 | 3 | (a) CPU fault registers, stack overflow and crash record are new; (b) MRAM dump, injected fault kind/address and reboot UART are external but need Renode fault measurements; (c) two runs, reset macro, C# injector and MRAM checker; (d) fault entry in Renode/Zephyr is unproven until the spike |
| 4 | TimeCage | 4 | 5 | 3 | 3 | (a) scheduler design and WCET budget differ from HALO's bug-fix clinic; (b) GPIO marker edges in virtual time are exact if pulse width repeats; (c) one C# pin model and one small kernel; (d) pulse-width determinism and GPIO input direction are unmeasured |
| 5 | Spindle | 4 | 5 | 4 | 3 | (a) Hall commutation and current limit are new despite UnderDeck's PID; (b) motor plant state and PWM/Hall logs are ground truth; (c) new 1 kHz plant model and PWM/Hall wiring; (d) plant cost and Hall input drive are the risks |
| 6 | DLMSlink | 4 | 5 | 3 | 3 | (a) HDLC segmentation and window flow control are new; (b) frame bytes, CRC, window counts and reassembled values are exact; (c) one trusted UART reader and a parser state machine; (d) standard details must be verified and bus byte time is absent |
| 7 | MedPanel | 4 | 5 | 3 | 3 | (a) alarm priority/latch/re-alarm and encoder decode are new; (b) display SPI frames and drawn plant events give exact onset/hysteresis timing; (c) trusted panel model on proven SPI/GPIO; (d) GPIO input direction and encoder injection are unmeasured |
| 8 | StreamGate | 4 | 4 | 4 | 4 | (a) multi-client TCP backpressure and reconnect framing differ from ColdGate; (b) switch capture gives exact bytes and duplicate counts, but latency limits are load-sensitive; (c) 3 F746 boards and a trusted client/source pair; (d) RX descriptor bursts untested and wall time ~120 s |
| 9 | FlashFTL | 4 | 4 | 4 | 4 | (a) FTL bad blocks, ECC and GC go beyond GhostTag/PinVault journals; (b) flash array dump and command log are exact; (c) new C# external flash model with cut/reset retention; (d) external model state across reset is unmeasured |
| 10 | RailLock | 4 | 4 | 4 | 4 | (a) route interlocking and point sequences are new safety logic beside PressGuard; (b) plant logs prove conflicts/sequences exactly; (c) new multi-signal C# plant and a long virtual run; (d) teaching overlap with PressGuard and GPIO input risk |
| 11 | StepperStage | 3 | 5 | 3 | 3 | (a) motion profiles and homing are new but closer to Spindle; (b) step pulses and true position are exact; (c) small hub plant; (d) tick resolution caps step rate and the plant is simple |
| 12 | MPPT | 3 | 4 | 4 | 3 | (a) power-conversion MPPT is new beside VoltChain/UnderDeck; (b) plant true power is ground truth but a harvest-fraction limit needs headroom; (c) new switching plant model; (d) the limit could sit on the plant like CarpatSat's floor |
| 13 | PartiSafe | 5 | 3 | 4 | 4 | (a) MPU isolation and privilege separation are completely new; (b) containment is externally visible via sentinel/plant, but "why it faulted" is weakly judged; (c) needs a crafted trusted plugin and userspace setup; (d) Zephyr/Renode MPU support is unproven |
| 14 | KalmanAtt | 3 | 3 | 3 | 4 | (a) Kalman filtering differs from UnderDeck's complementary filter but same sensor domain; (b) error limits risk the noise-class margin problem; (c) small IMU plant; (d) separating Kalman from complementary may shrink the limit |

Order built: **Tickless, BACnetMSTP, StackWatch, TimeCage, Spindle, DLMSlink, MedPanel,
StreamGate, FlashFTL, RailLock, StepperStage, MPPT, PartiSafe, KalmanAtt.**

Three to specify first and the spike each needs before a spec:

1. **Tickless.** Spike (4–6 h): one board + C# MeterPeer, tickless idle with UART RX and IRQ
   wake, 3 seeds; prove wake-to-response virtual time is deterministic and a busy-poll firmware
   fails an access-count check. No new standard.
2. **BACnetMSTP.** Spike (3–4 h): two trusted nodes and the participant on one UART hub running
   token rotation for 30 virtual s; prove frame timestamps/ordering are repeatable and
   timeout/claim checks separate a wrong state machine. Plus a document read of the MS/TP
   timing and CRC clauses (no cluster).
3. **StackWatch.** Spike (5–6 h): one board, null/double/unaligned/bad-PC faults and a stack
   overflow, dump CFSR/HFSR/MMFAR/BFAR and MRAM across `power_cut`; prove fault class/address
   and record survive and logs repeat byte for byte.

## 4. Rejected while writing

Ideas dropped before or during this survey, with the reason (the two earlier lists are in
`NEW-SCENARIOS.md`):

- **I2C sensor hub with clock stretching/NACK handling.** `drv01-q2`/`q6`: the I2C model sees
  no NACK, no stop, no address, no bus speed; clock stretching is not representable.
- **I2C EEPROM wear-levelling/atomic config store.** Same I2C limits; replaced by SPI
  `FlashFTL`.
- **BLE GATT connection / pairing / bonding scenario.** GhostTag proves only BLEMedium
  advertising; connection state and radio energy accounting are unmeasured (S2 also rejected
  BLE greenhouse for radio-energy reasons).
- **USB HID/keyboard device with real USB enumeration.** YubiKey's HID host is a mock; no
  spike proves Renode STM32F4 USB device mode.
- **Analog ADC/DAC signal-conditioning (calibration, oversampling, DAC loop).** No scenario
  uses ADC or DAC; Renode STM32F4 ADC/DAC is unproven and needs its own spike first.
- **Audio spectrum analyser / vibration FFT monitor.** Close to GaraVoce's fixed-point audio
  path and QuakeNet's detector; no new firmware skill beyond what those two cover.
- **CANopen/ISOBUS node or J1939.** CAN framing/routing/filtering repeats VanGate; the new
  part is only the object dictionary.
- **Modbus RTU slave/concentrator.** Same protocol and framing as AquaLine; writing the slave
  side is a smaller change than a new scenario.
- **PID heater / oven temperature control.** UnderDeck already teaches cascaded PID,
  saturation and anti-windup; only the plant story changes.
- **Watchdog-only reset supervisor.** Folded into StackWatch (needs fault diagnosis to be
  more than a counter).
- **Battery fuel gauge / impedance tracking.** VoltChain already teaches coulomb + OCV SoC,
  derating and protection; only the estimator formula would change.
- **Single-lift controller with door/overload/fire mode.** Safety logic close to PressGuard;
  the per-call timing feels like the rejected elevator group without the mean-wait problem.
- **Weather-aware irrigation scheduler.** Depends on weather/soil draws like the elevator's
  passengers unless a full exact plant is written; the plant work is MPPT-like and the skill
  is a timer table.
- **PTP over Ethernet (second clock sync).** GridSync already teaches four-stamp
  exchange/PI servo/holdover on CAN; Ethernet adds only the transport, which ColdGate and
  StreamGate cover.
- **Ethernet HTTP/REST configuration server.** Zephyr networking is already ColdGate's skill;
  an HTTP parser is not firmware-specific and TCP framing/backpressure is the stronger
  StreamGate task.
- **LoRa/LoRaWAN or sub-GHz radio mesh.** No radio model besides UART hub/BLEMedium; link
  quality would be assumed.
- **OLED/graphics UI beyond text fields.** Display pixel timing is not modelled; text-field
  SPI display in MedPanel is enough for the HMI skill.
- **Step-loss detection by sensorless back-EMF in StepperStage.** Analog/ADC sensing is
  unproven; kept a drawn slip fault by model.

## 5. What I could not check

Statements that rest on memory of Renode, Zephyr or the ARM Cortex-M rather than on a
measurement in this lab. None was run for this file; read them before building on them:

1. **Cortex-M faults under Renode 1.16.1 STM32F4.** That HardFault/MemManage/BusFault/
   UsageFault enter handlers as expected and that CFSR/HFSR/MMFAR/BFAR and the stacked frame
   are readable with the expected values (StackWatch, PartiSafe). Not in any spike or ledger
   section read.
2. **MPU in Zephyr 4.4.1 on `stm32f4_disco`.** That the ARMv7-M MPU is modelled in Renode,
   how many regions, how unprivileged threads and SVC calls behave, and that MemManage can be
   caught and recovered (PartiSafe). Unmeasured.
3. **Zephyr `CONFIG_TICKLESS_KERNEL` wake correctness in Renode.** Wall-time saving from WFI
   is measured (`aql-memprobe5`), and drift at the fixed tick is measured, but dynamic tick
   wake on UART RX/timer/IRQ at the right virtual time is not (Tickless).
4. **Execution-time determinism of a fixed C workload in Renode virtual time.** `drv01-q5e/q3c`
   show CS rise 0..13 us and IRQ latency 101 us, but whether a fixed loop's GPIO pulse width
   repeats across runs/pods and in whole quanta is not measured (TimeCage, StackWatch safe
   output).
5. **Driving board GPIO inputs from a C# model.** `drv01-q5e` measured board GPIO output to a
   C# `IGPIOReceiver`; the reverse direction (model writing an STM32 GPIO input pin/EXTI) is
   only planned in `undaverde/SPEC.md` and unmeasured (Spindle Hall, TimeCage/MedPanel/RailLock/
   StepperStage/PartiSafe inputs). The IRQ *line* from a model into the NVIC is proven
   (`drv01-q3c`).
6. **External C# flash chip state across `machine Reset`/power cut.** MRAM over reset/cut is
   proven (`s1-probe-4`, `sp09`), and SkyPatch flash dumps work, but a C# `ISPIPeripheral`
   flash model retaining its array across a harness power cut is unmeasured (FlashFTL).
7. **C# SPI/I2C/GPIO model timing and transactions.** SPI frames/CS and 0 us bus time are
   measured (`drv01-q5e`, `tm02-main-6`); whether a display write or flash command has
   transaction ordering/timestamps as assumed (SPI clock not visible) is assumed beyond
   `drv01`.
8. **Zephyr TCP server with several concurrent clients and partial writes.** `eth02` proved
   two-node TCP echo and a switch capture; ColdGate's probe served two clients at once
   (`STATUS.md` 23:58); bursts filling RX descriptors are explicitly "not tested" (`eth-probe`
   README), and a reset of one machine keeping the link is assumed (StreamGate).
9. **Zephyr thread scheduling and `k_mutex`/ISR behaviour.** No new claim beyond HALO/TideMark measurements;
   Zephyr thread priorities, workqueue and `k_sleep` rounding (500 us) are from
   `TRUSTED.md` (`tm02-main-6`), but scheduler latency of Zephyr preemptive threads under
   Renode is assumed (TimeCage).
10. **Zephyr UART hub broadcast semantics for token buses.** Frame delivery to all nodes and
    log capture are used in AquaLine/QuakeNet/PressGuard; whether a token passed by one node
    reaches all nodes at the same virtual timestamp and whether loopback is visible are not
    separately measured (BACnetMSTP, DLMS link).
11. **Standard clause numbers and timing values.** BACnet MS/TP token/CRC rules and timing,
    DLMS/COSEM HDLC window/timeout rules, rail interlocking conventions and BACnet object
    encodings are written from memory; none was read against a text here (no network), and
    the `mb01` lesson says a cited number must be checked or marked unchecked and not chosen
    as a limit before that (BACnetMSTP, DLMSlink, RailLock).
12. **C# model wall cost for the new plants.** Estimates for the 1 kHz motor/solar/IMU plants
    and the 100 Hz panel use UnderDeck's measured 50 s wall for a 50 s 1 kHz flight
    (`ROADMAP.md` row 3); plant complexity, tick rate and Renode overhead on another node are
    assumed. `eth02` shows node load varies wall time by up to 1.5–2× (LEDGER 00:21) and
    CarpatSat saw 108 s vs 141 s on two nodes, so all wall estimates here are estimates.
13. **Mutant kill assumptions.** The five mutants and accepted/red-team outcomes per candidate
    are expectations from how the trusted model would log them, not measured; each needs its
    own matrix after the spike and reference.
14. **Line estimates.** All typed-line counts (130/150/175 etc.) are assumed from the shape of
    the reference; TideMark's 170/175 were themselves estimates until build step 3 measured
    them (`tidemark/SPEC.md` §1, §8).
15. **Timing constants in candidate limits.** Every "assumed 5 ms / 50 ms / 200 ms / 2 ms"
    limit is a design target to be set from the build-step-1 measurement with ≥25 % reference
    margin, not a quoted lab number.
16. **Power/current in the twin.** No scenario measures energy; Tickless's access counter and
    the motor/solar plant states are C# model quantities, not Renode current.
17. **GPIO input bounce/encoder edges from C#.** Contact bounce and quadrature injection
    (MedPanel, RailLock) are assumed to be possible through the same GPIO receiver path; not
    measured.
18. **`machine Reset` / reset macro with several machines.** The reset macro and RAM fill are
    measured on one STM32F4 (and MRAM in `s1-probe-4`); resetting one machine under serial
    execution while a UART hub is active is assumed (StackWatch, FlashFTL).