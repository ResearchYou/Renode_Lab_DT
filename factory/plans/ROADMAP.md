# Scenario roadmap

Each scenario goes through the same pipeline (see `../SCENARIO_CONTRACT.md`):
design spec -> Renode spike (if the hardware path is new) -> trusted nodes and plant model ->
reference -> starter -> validator (labkit) -> mutation matrix -> measurements ->
persona sessions -> fixes from feedback -> platform image.

Status: `idea`, `spec`, `spike`, `build`, `test`, `personas`, `ready`.

| # | Scenario (branch) | Hardware and topology | What participants build | Status |
|---|---|---|---|---|
| 1 | AquaLine water plant (`stm32f4-multi/modbus-water-plant`) | 6x STM32F4 on one RS-485 bus (UART hub); 5 trusted field devices with plant physics | Modbus RTU master: CRC, framing, polling schedule, timeouts/retries, exceptions, level and chlorine control, turbidity interlock, alarms to an HMI node | test (`aqualine/recovered`, image `aql09b`: reference 20/20 three times, starter fails 4 checks, six attacks refused; open: the reference fails 3 checks at core level (`as-aql-image-reference-core`), measurements, persona round 3; rounds 1 and 2 passed 14/14 before the wipe) |
| 2 | CAN body gateway (`stm32f4-multi/can-body-gateway`) | 5x STM32F4 with bxCAN on two CAN hubs (powertrain, body) | Gateway routing and filtering, signal packing (Intel/Motorola), cyclic timing, bus-off recovery, UDS 0x10/0x22/0x27 with seed/key | spec (VanGate; CAN hub fixed with `spikes/can-probe/model/LabSTMCAN.cs`; E1/E2 measured in 10c, CAN2, bus-off and cost in 10d) ([vangate/SPEC.md](vangate/SPEC.md)) |
| 3 | Quadcopter altitude hold (`stm32f4/quad-altitude-hold`) | Flight controller + trusted C# plant (sensor hub registers, TIM3 PWM, 1 kHz physics) | Sensor fusion (complementary filter), cascaded PID, saturation and anti-windup, failsafe on sensor loss | spec (one machine; sensors through a memory-mapped C# hub, since polled I2C costs about 7.6 wall s per virtual s at 100 Hz) ([quad/SPEC.md](quad/SPEC.md)) |
| 4 | VoltChain battery management (`stm32f4-multi/bms-daisy-chain`) | BMU + 4 CMUs on a bidirectional UART daisy chain, PDU on its own link, trusted physics hub | Chain protocol with auto-addressing and PING localisation, precharge, SoC (coulomb + OCV), derating tables, OV/UV/OT/comms-loss protection, balancing | build (`bms/recovered`: trusted nodes, reference passes the full 41 s scenario 15/15, `as-bms-scenario-ref`; open: starter native tests do not compile, image and harness still the RP2040 placeholder, task bms05) ([bms/SPEC.md](bms/SPEC.md)) |
| 5 | Secure boot and OTA (`nrf52840/secure-ota`) | nRF52840 with two flash slots, update server node over UART | Signature check (ed25519 provided), A/B swap, rollback on failed health check, power cut mid-update, anti-rollback counter | merged into 18 |
| 6 | CubeSat on-board computer (`stm32f4-multi/cubesat-obc`) | OBC, EPS, ADCS, radio nodes on CAN; orbit/eclipse model | Mode state machine, CCSDS space packets, telecommand authentication, power budget in eclipse, watchdog | idea |
| 7 | Ethernet Modbus TCP gateway (`stm32f746/modbus-tcp-gateway`) | STM32F746 Ethernet + RS-485 field bus; trusted SCADA client node | Zephyr networking, Modbus TCP to RTU bridging, transaction ids, concurrency, timeouts | idea |
| 8 | HALO real-time clinic (`stm32f4-multi/halo-priority-clinic`) | Balloon flight computer + trusted bus controller on two UART hubs | Diagnose three shipped real-time bugs from traces and fix them: priority inversion with a long critical section (k_mutex alone is not enough), a lock-order deadlock, an ISR that does the work; HK deadline 2 ms every 10 ms | test (`halo/recovered`, images `hc04-l1`/`hc04-l2`: reference 11/11 on both levels, starters 9/11 and 7/11, mutation matrix 9/9; open: contract documents, hints, persona round on level 1) ([halo/SPEC.md](halo/SPEC.md)) |
| 9 | PressGuard two-channel press safety (`stm32f4-multi/pressguard-safety`) | 2 safety channels (1oo2, same ELF) + trusted press plant/IO block + trusted black-channel network with fault injection + HMI; 3 UART hubs | Safety telegrams over a black channel (CRC with implicit connection id, consecutive numbers, watchdog; IEC 61784-3 error model), dual-channel inputs with discrepancy timers, two-hand type IIIC, muting, valve monitoring, cross-monitoring, response time under ISO 13855 | build (`ps/recovered`: trusted plant and network, reference passes every segment; open: labkit validator, starter, image, task ps04) ([pressguard/SPEC.md](pressguard/SPEC.md)) |
| 10 | Traffic corridor (`stm32f4-multi/traffic-green-wave`) | 4 intersection controllers on RS-485, vehicle flow model | Coordinated timing (green wave), pedestrian requests, emergency preemption, fail-flash mode | idea |
| 11 | Fixed-point audio filter (`stm32f4/q15-audio-filter`) | STM32F4 with DMA ping-pong from an audio source node | q15 FIR/IIR, overflow handling, real-time deadline, SNR measured by the validator | idea |
| 12 | Clock sync (`stm32f4-multi/ptp-lite-sync`) | 4 nodes with different clock drifts on CAN or Ethernet | PTP-like offset/delay estimation, servo, holdover; sync accuracy graded | idea |
| 13 | BLE greenhouse (`nrf52840-swarm/greenhouse-duty-cycle`) | nRF52840 sensors + gateway on BLEMedium | Duty-cycled sampling, time slots, energy budget, missed-slot recovery | idea |
| 14 | UART bootloader (`stm32f4/xmodem-bootloader`) | STM32F4 + host node sending a firmware image | XMODEM-CRC receive, flash programming rules, image validation, jump to app | merged into 18 |
| 15 | Elevator group control (`stm32f4-multi/elevator-group`) | Car controllers + hall-call nodes on CAN | Dispatching (SCAN/LOOK), door interlocks, overload, fire service mode | idea |
| 16 | Smart lock (`nrf52840/smart-lock-hardening`) | nRF52840 + keypad node + attacker node | Constant-time PIN check, lockout with persistent counter, tamper response, BLE pairing rules | idea |
| 17 | QuakeNet earthquake early warning (`stm32f4-multi/quakenet-eew`) | 6 stations with RESD-fed LIS2DW12 accelerometers + a centre on a TDMA radio channel (UART hub); trusted beacon/sniffer node; per-machine clock drift | Sensor driver at 100 Hz, beacon clock sync with holdover, band-pass + STA/LTA + AIC picking, Pd magnitude, TDMA with ACK/retransmit, grid-search location, alert with S-wave countdown for Bucharest | build (`quakenet/recovered`: reference network passes 6/6, `as-qn-net`; open: starter, task statement and hints (qn04, half written), image and harness) ([quakenet/SPEC.md](quakenet/SPEC.md)) |
| 18 | SkyPatch signed OTA (`stm32f4-multi/skypatch-ota`) | 3 weather stations (participant bootloader + A/B app, same ELFs) + trusted gateway + trusted raider on one radio hub; scripted power cuts | Resumable update agent, header-covering signature and anti-rollback checks, power-cut-safe boot-state journal, trial boot with rollback, secure-boot slot choice, health confirm | build (`skypatch/recovered`: trusted gateway and test station, one-station transfer passes in 0.77 GB (`rv-sp-n1-default`); open: with three stations no transfer starts and the run takes 1083 s (`rv-sp-n3-v120-stdin`), bootloader, app, raider, validator) ([skypatch/SPEC.md](skypatch/SPEC.md)) |

Existing scenarios brought under the contract:

| Scenario (branch) | Status |
|---|---|
| GhostTag (`ghosttag/recovered`, image `gt15`) | personas (reference passes three times with one hash, starter fails, 9 attacks refused; manifest, SCENARIO.md, hints and measurements added in 105b9f4; open: results.json through labkit, persona round 9) |
| YubiKey level 3 (`yubikey/recovered`, image `yk08`) | personas (reference 28/28, starter fails 3 checks, results.json and report through labkit also on a failed build, manifest and hints: ce321a3, runs `yk08-*2`; open: persona round on `yk08`) |
| `rp2040-dual/*`, `stm32-dual/spi-protocol-v1` | not started |

Statuses above were rewritten on 2026-12-23 from the assessments after the wipe (ledger,
"Restart on relay"); the run ids are in the ledger.
