# VoltChain: battery management over a daisy chain

Voltaic rents electric cargo bikes in Cluj.  
Each bike has a 16S2P lithium pack: four modules of four cell groups in series.  
The battery management unit on the test rig fried, so you write the replacement firmware.  
Tonight's validation run charges the pack, rests it, and then drives a hill route with regenerative braking.  
The rig is bad: one aged cell group, an imbalanced module, a module whose thermal pad came loose, a flaky chain connector that can break or drop an answer, a module that can miss a snapshot, a cell sense that can report a false over-voltage, the module 1 shunt has a constant offset, and a precharge relay that sometimes does not close the first time.

**First screen: how to run, and what the reports show.** `cd firmware/tests && make && ./test_bms` runs the fast host tests (no Renode, no cluster). The untouched starter fails many of them (the table under *Levels* says how many); a finished solution prints `checks: 95 passed, 0 failed` (a loop that stops at its first wrong byte counts once, a loop that compares every byte counts each wrong one, so the two totals differ). The IDE **Run** button, or `exec /workspace/scripts/entrypoint.sh`, builds `/workspace/firmware` and runs 41 virtual seconds of the six-machine scenario. The report (`/workspace/output/report.html`, `results.json`, node logs in `logs/`) shows the score of the 18 checks, your progress beyond the checks the starter already passes, the reason and a hint for each failed check with the log lines around the event, and plots of voltages, temperatures, current, limits, charge and faults. Exit codes, the void run and the start phase are explained under *The checks and scoring*.

**Abbreviations:** BMU = battery management unit, your firmware on machine **n0**; CMU = cell monitoring unit, the four trusted modules **n1..n4**; PDU = power distribution unit, trusted machine **n5**; SoC = state of charge; OCV = open-circuit voltage; p95 = 95th percentile. All of them, and the terms the report uses, are in the glossary.

**Rig faults F1..F10:** the reports call the rig's ten scripted faults by these labels; the table *Faults you must survive* says what each one does and what your firmware must do.

## Your role and the hardware

You write the firmware of the **BMU** (battery management unit), machine **n0**, on an STM32F4 Discovery board under Renode with Zephyr 4.4.1 and the `stm32f4_disco` board configuration. The other five machines are trusted and are not yours to change:

| Machine | Role | Firmware | Links |
|---|---|---|---|
| n0 | BMU: your firmware | yours (`firmware/`) | USART3 = chain down to n1; USART1 = PDU link to n5; USART2 = console log |
| n1 | CMU 1: cells 1-4, pack shunt and pack voltage | trusted | USART3 = chain up (n0); USART1 = chain down (n2); UART4 = physics |
| n2 | CMU 2: cells 5-8 | trusted | USART3 = chain up (n1); USART1 = chain down (n3); UART4 = physics |
| n3 | CMU 3: cells 9-12 | trusted | USART3 = chain up (n2); USART1 = chain down (n4); UART4 = physics |
| n4 | CMU 4: cells 13-16, end of chain | trusted | USART3 = chain up (n3); UART4 = physics |
| n5 | PDU: contactors, precharge relay, charger/motor interface, drive profile and pack current | trusted | USART1 = PDU link to n0; UART4 = physics |

- **USART3** (PB10/PB11) of n0 and n1..n4 is the chain. It is a daisy chain: the BMU is at one end, each CMU listens for frames from the machine above it, forwards frames not addressed to itself to the machine below, and forwards answers back up. Every hop through a CMU adds **200 us** of forwarding delay; one UART quantum in the simulation is 100 us.
- **USART1** (PB6/PB7) of n0 and n5 is the point-to-point PDU link.
- **USART2** of every machine is its log file. Your n0 console log is useful for debugging but is not graded; the logs of n1..n5 are the evidence the validator reads.
- UART4 of n1..n5 is a trusted physics bus. The BMU is not on it and cannot read or fake the true cell data or pack current.

Pack physics runs on a compressed clock: **1 virtual second is 1 pack minute** (60 pack seconds). Electrical deadlines (chain protocol, timeouts, protection) use ordinary virtual milliseconds. One run lasts 41 virtual seconds; the validation profile spans 0-40 s and the parked tail to 41 s.

### Glossary

| Term | Meaning |
|---|---|
| BMU | Battery management unit. The master controller at the top of the chain: it measures the pack, estimates charge, decides current limits, closes/opens contactors, protects the pack and commands balancing. You write this one (n0). |
| CMU | Cell monitoring unit. One trusted board per module that measures its four cell voltages and two temperatures, latches them on `SNAPSHOT`, can bleed cells through balancing resistors, and forwards chain frames. There are four (n1..n4). |
| PDU | Power distribution unit. The trusted board n5 that owns the main contactors, the precharge relay, the charger/motor interface, the vehicle drive demand and the true pack current. |
| BMS | Battery management system: the whole BMU + CMUs + PDU system. |
| Daisy chain | A line of nodes where each node talks to its two neighbours and forwards frames for the others; here n0-n1-n2-n3-n4. The BMU reaches module 4 only through modules 1..3. |
| Hop | One link traversal between two neighbouring nodes. A command to module 4 crosses four hops; its answer crosses four hops back. |
| Auto-addressing | The startup walk in which `AUTO_ADDRESS` assigns address 1 to the first unaddressed CMU, then 2, 3, 4 along the chain, and the last CMU reports the module count. |
| Contactor | A high-current relay between the battery and the vehicle/charger. The PDU has a negative main, a positive main and a precharge relay; closing a main under full pack voltage would cause a large inrush current. |
| Precharge | The safe startup sequence: close the precharge relay and negative main through a resistor, wait until the bus voltage is close to pack voltage, then close the positive main and open the precharge relay. |
| Inrush | The current surge when a main contactor closes onto a discharged bus capacitance. The PDU refuses and logs `INRUSH_BLOCKED` if the bus is below 90 % of the pack voltage. |
| `WATCHDOG` | The PDU's own safety timer: if it receives no `LIMITS` frame for 500 ms it opens all contactors and logs `WATCHDOG`. |
| Frame | One delimited packet on a UART link: sync byte, length, command, address, payload and CRC. |
| CRC-16/CCITT-FALSE | The frame checksum: polynomial `0x1021`, initial value `0xFFFF`, no reflection, no final xor, sent high byte first. |
| Big-endian | Most-significant byte first, used for every multi-byte field in the chain and PDU frames and records. |
| Record | One CMU's measurement bundle in a `READ_ALL` answer: address, sequence number, four cell voltages, two temperatures, status, and (module 1 only) pack current and pack voltage. |
| `SNAPSHOT` | Command that tells every CMU to latch its current cell voltages and temperatures at that instant; it has no answer. |
| `READ_ALL` | Command that asks every CMU for its latched record; the records are appended on the way up, so module 1's record arrives last. |
| `READ_ONE` | Command that asks one addressed CMU for its record. |
| `SET_BALANCE` | Command that starts or cancels bleeding on the addressed module for a duration in units of 0.1 pack minute; mask 0 cancels immediately (allowed at any time, including while current flows), and a repeated frame restarts the CMU's bleed timer. |
| `PING` | Command used to locate a missing module: each CMU increments a hop counter, and the answering CMU's counter shows how far the frame travelled. |
| `LIMITS` | PDU-link command carrying the maximum discharge and charge currents the BMU currently allows. |
| `STATUS` | PDU-link command carrying the BMU's reported pack SoC, minimum/maximum cell voltage, hottest module temperature and protection flags. |
| `CONTACTORS` | PDU-link command requesting a contactor state: 0 all open, 1 precharge, 2 run (both mains), 3 run with precharge relay open. |
| `GET_BUS` | PDU-link request for the present bus voltage and pack current. |
| SoC | State of charge, the fraction of cell capacity left (reported as 0.1 % units in `STATUS`). |
| OCV | Open-circuit voltage, the stable cell voltage at a given SoC when no current flows. The OCV-vs-SoC table lives in `firmware/src/proto.c`. |
| Coulomb counting | Estimating SoC change by integrating the pack current over time from the shunt reading. |
| OCV correction | Replacing the coulomb-counted SoC with the SoC implied by the measured cell voltages after the pack has rested long enough. |
| Shunt | The current-sense resistor in module 1; its reading is the pack current, positive on discharge. |
| RC pair | A resistor R1 and capacitor whose voltage relaxes with a time constant (20 pack seconds here); it adds a slow polarization voltage to the cell terminal voltage. |
| Raw units | Fixed-point units used on the wire: mV for cell voltage, 0.1 degC for temperature, 0.1 A for current, 10 mV for pack voltage, 0.1 % for SoC and 0.1 pack minute for balance duration. |
| Tick | One periodic timer interrupt in the firmware; `main.c` runs a 10 ms application tick and the build uses a fixed 2 kHz system tick. |
| Cell group / 16S2P | Each "cell" here is a 2P group (two parallel cells) treated as one 20 Ah cell; 16 groups in series, four groups per module. |
| Passive balancing / bleeding | Draining a small fixed current (0.15 A) from a cell that is above its module's minimum, through a balancing resistor, so higher cells catch up with the lower ones. |
| Derating | Reducing the allowed charge or discharge current as cell voltage, module temperature, SoC or data age approaches a limit. |
| Charge taper | The step-down of the charge current as the highest cell reaches voltage thresholds (12 A, then 6 A, 2 A, 0 A). |
| Latch | A value that only moves in one direction for the duration of one charge: the charge limit does not step back up when cell voltage relaxes. It is released when a limit of 0 A has ended the charge and the table is back at 12 A. |
| OV / UV / OT | Over-voltage, under-voltage and over-temperature protection conditions. |
| Comms-loss | A protection condition when chain measurements are missing or too old; the safe action is to command zero current limits rather than open contactors under load. |
| F1..F10 | The ten scripted faults of the validation rig, listed under *Faults you must survive*. Their exact times are not disclosed. |
| Derating tables | The two tables that turn the largest cell voltage into the charge limit, and the smallest cell voltage and the hottest module temperature into the discharge limit (TODO 6). |
| Round | One `SNAPSHOT` with its `READ_ALL` answer: records of all four modules. A round is *fresh* when all four `seq` values moved, *stale* when one did not, *missing* when no whole answer with a right CRC arrived. |
| Rest window | 13.0-16.0 s, when the vehicle demands no current. |
| True value | The value in the trusted pack model, read from the logs of n1..n5; a *reported* value is what the BMU receives in a record. |
| Start phase | How much later than the trusted machines n0 starts, `BMS_PHASE_US` microseconds. The seed of the run decides it. |
| Seed | A number, `BMS_SEED`, drawn for each run after your build. It moves the cells' true capacity, their start charge, the fault times and the start phase within the ranges given here. |
| Void run | A run the platform could not judge (exit 3); it says nothing about your firmware. |
| Virtual second / pack minute | Simulation time versus scaled battery time: 1 virtual second advances the battery model by 60 pack seconds. |
| Renode | The hardware simulator that runs the six STM32F4 machines. |
| Zephyr | The real-time operating system and build system used by the firmware (version 4.4.1, board `stm32f4_disco`). |
| ELF | The compiled firmware image (`zephyr.elf`) loaded into the emulated boards. |
| labkit / `results.json` / `report.html` | The scoring library and the machine-readable and browser-readable reports the scenario run writes to `/workspace/output`. |

## The chain protocol

All frames on every link use the same layout (the full datasheet comments are in `firmware/include/chain.h` and `firmware/include/pdu.h`):

```
0xA5 | len | cmd | addr | payload (len - 2 bytes) | crc16 high byte | crc16 low byte
```

- `len` counts `cmd`, `addr` and the payload together. The minimum length is `CHAIN_MIN_LEN` (2, no payload); a payload may be at most `CHAIN_MAX_PAYLOAD` (64 bytes).
- The CRC covers everything from `len` through the payload, with the parameters above; it is sent high byte first.
- A CMU drops a frame with a bad CRC or a bad length and logs it; it never answers a bad frame.
- The BMU sends commands down. Answer frames set bit `0x80` (`0x80 | cmd`). Error answers set the two high bits (`0xC0 | cmd`) and carry one error byte: `CHAIN_ERR_BAD_PAYLOAD` (`0x01`), `CHAIN_ERR_BALANCE_LIMIT` (`0x02`) or `CHAIN_ERR_NOT_ADDRESSED` (`0x03`).
- The command constants are `CHAIN_CMD_AUTO_ADDRESS` (`0x01`), `CHAIN_CMD_SNAPSHOT` (`0x02`), `CHAIN_CMD_READ_ALL` (`0x03`), `CHAIN_CMD_READ_ONE` (`0x04`), `CHAIN_CMD_SET_BALANCE` (`0x05`) and `CHAIN_CMD_PING` (`0x06`).
- Worked CRC example: a `SNAPSHOT` frame has `cmd=0x02`, `addr=0x00`, empty payload, so `len=0x02`; the CRC-16/CCITT-FALSE over the three bytes `02 02 00` is `0xC49E`, and the full frame on the wire is `A5 02 02 00 C4 9E` (this exact frame appears in the node logs as `a5020200c49e`).

| Cmd | Name | Addr | Payload down | Answer |
|---|---|---|---|---|
| `0x01` | `AUTO_ADDRESS` | 0 | next address (1 byte) | Each unaddressed CMU takes the address and forwards it with +1. The last CMU answers `0x81` with the number of modules. |
| `0x02` | `SNAPSHOT` | 0 | none | No answer. Every CMU latches its four cell voltages and two temperatures when it receives the frame; n1 also latches pack current and pack voltage. |
| `0x03` | `READ_ALL` | 0 | none | The last CMU answers `0x83` with its record; every CMU above appends its own record before forwarding up, so the BMU receives records in order 4, 3, 2, 1. |
| `0x04` | `READ_ONE` | 1..4 | none | `0x84` with that CMU's record. |
| `0x05` | `SET_BALANCE` | 1..4 | mask (4 bits), duration in units of 0.1 pack minute (1 byte) | `0x85` echo. Bleeds the masked cells for that duration (10 units = 1 pack minute = 100 physics ticks at 10 ms). A mask of 0 cancels the addressed module's bleed immediately and is allowed at any time, including during discharge; a repeated `SET_BALANCE` with the same mask restarts the CMU's bleed timer (each CMU has one broadcast timer, restarted by every `SET_BALANCE` it hears). More than 2 mask bits set gives `0xC5` with error `0x02` (`CHAIN_ERR_BALANCE_LIMIT`). |
| `0x06` | `PING` | 1..4 | hop counter (1 byte) | `0x86` with the counter incremented by every hop. |

### CMU record layout

A record is 15 bytes (`CHAIN_RECORD_LEN`) for modules 2-4 and 19 bytes (`CHAIN_RECORD_SHUNT_LEN`) for module 1:

| Field | Size | Meaning |
|---|---|---|
| `addr` | 1 byte | CMU address, 1..4 |
| `seq` | 1 byte | number of `SNAPSHOT` frames this CMU has latched, modulo 256 |
| `mv` | 4 x uint16 | cell voltages in mV, big-endian |
| `ddegc` | 2 x int16 | thermistor temperatures in 0.1 degC, big-endian |
| `status` | 1 byte | bit 0 `CHAIN_STATUS_VALID` (latched data valid), bit 1 `CHAIN_STATUS_BALANCING`, bit 2 `CHAIN_STATUS_OPEN_WIRE` |
| `pack_da` | int16 (module 1 only) | pack current in 0.1 A, positive = discharge |
| `pack_10mv` | uint16 (module 1 only) | pack voltage in 10 mV |

`seq` is how the BMU detects a CMU that missed the last `SNAPSHOT`: it answers with its previous sequence number and old data. `decode_records` in `firmware/src/bms.c` shows the record splitting; `chain_rec_decode` in `firmware/src/chain.c` is the function you implement to fill `struct chain_record`.

## The PDU link protocol

The PDU link uses the same framing and CRC as the chain, point to point, with address always 0. The commands and constants are in `firmware/include/pdu.h`; the PDU firmware frames are already written in `firmware/src/pdu.c` and use `frame_build` / `frame_parse`, so your TODO 1 code is shared by both links.

| Cmd | Name | Payload | Answer |
|---|---|---|---|
| `0x10` | `CONTACTORS` | state: 0 all open, 1 precharge (precharge relay + negative main), 2 run (both mains), 3 run and precharge open | `0x90` with the state actually reached and the bus voltage (10 mV) |
| `0x11` | `LIMITS` | max discharge current, max charge current (two uint16, 0.1 A each) | `0x91` echo; the limits take effect 20 ms after the frame |
| `0x12` | `STATUS` | pack SoC x10 (%), min cell mV, max cell mV, max temp (0.1 degC), flags | `0x92` with the current vehicle demand (int16, 0.1 A) |
| `0x13` | `GET_BUS` | none | `0x93` with bus voltage (10 mV) and present pack current (0.1 A) |

The PDU opens all contactors by itself and logs `WATCHDOG` if it receives no `LIMITS` frame for 500 ms. It never closes a main contactor while the bus voltage is below 90 % of the pack voltage; it logs `INRUSH_BLOCKED` and stays in precharge.

**Precharge timing and the first measurement.** The BMU requests precharge (`CONTACTORS` state 1) at 0.6 s. The pack voltage is first known when the first measurement round completes, at about 1.0 s. Until then the BMU is `precharge waiting for the first measurement` (the report's timeline uses this name): it polls `GET_BUS`, but treats the bus as not ready. The 400 ms timeout for F6 runs from the 0.6 s request and must fire even while the pack voltage is still unknown.

## Pack model and validation profile

The trusted model runs the true pack; your BMU only sees what the CMUs and PDU report.

- The pack is 16 cell groups in series (4 groups per module in 4 modules), each group rated 20 Ah (`PROTO_CAP_A`); the true capacity of a group is within 3 % of its rating and differs from run to run. Each group has series resistance R0 = 2.0 mOhm and one RC pair R1 = 1.5 mOhm with a 20 pack-second time constant (1/3 virtual second). Balancing bleeds 0.15 A from a selected cell only.
- Each module has one lumped temperature, ambient 25 degC, heat from the four cells' I^2R losses plus bleeding power (0.15 A per bleeding cell), thermal capacitance 100 J/K and thermal resistance 1.0 K/W (module 3 has 3x thermal resistance, fault F3). The thermal constants are compressed with the clock.
- Reported values truncate toward zero: a cell at 3.2999 V reads 3299 mV. Each module's two thermistors read the lumped temperature with fixed offsets (+0.3 and -0.2 degC) and 0.1 degC quantisation. The module 1 current shunt has a constant offset of -0.5 A: its reported pack current is 0.5 A below the true pack current at every load (including rest).
- The OCV-vs-SoC table is already in `firmware/src/proto.c` (`ocv_permille` and `ocv_mv`) with `ocv_mv_from_soc` and `soc_from_ocv_mv` implemented. Below 0 % SoC the OCV keeps falling with the 0-5 % slope (`OCV_BELOW_SLOPE_MV_PER_SOC`); above 100 % it stays at 4.200 V.
- Initial state: the nominal charge is 72 % (`SOC_INIT_CELL`). The true charge differs from it by a few points and is not told to you; the OCV correction finds it. Cell 13 starts 17 to 20 points above the others (F2). Cell 6 is the aged group (F1: 10 Ah rated capacity and 1.6x R0) and starts at 44 %. True pack SoC, which your estimate is graded against, is the mean of the 16 cell SoCs.
- The drive profile is a sequence of charge, rest, regenerative-braking pulses, accelerations, city cruising and a long hill climb that exceeds 50 A for part of the climb; the actual pack current is the vehicle demand clamped to your `LIMITS` and is 0 unless the mains are closed. Exact demand times are part of the trusted scenario, but the important phases are a charge from about 3 s to 13 s, a rest/balancing window from 13 s to 16 s, and driving from 16 s to 40 s.

### Faults you must survive

| Id | Kind | What the rig does | What your firmware must do |
|---|---|---|---|
| F1 | aged cell 6 | 50 % capacity and higher resistance from the start | use per-cell (not average) limits; discharge derating keeps cell 6 above 2.85 V |
| F2 | imbalanced cell 13 | starts 17 to 20 points of SoC above the other cells | charge taper on the maximum cell; balance cell 13 during the rest window |
| F3 | loose thermal pad on module 3 | 3x thermal resistance from the start | thermal derating from 50 degC; never let any module exceed 60 degC |
| F4 | flaky chain connector between n2 and n3 | chain broken both ways for a short window during the drive | detect missing modules, locate the break with `PING`, set limits to 0 and `BMS_FLAG_COMMS` in `STATUS`, keep the contactors closed, recover when the link returns |
| F5 | corrupted record from module 4 | one `READ_ALL` answer arrives at the BMU with a wrong CRC and record 4's cell 1 corrupted (2500 mV); the trusted hops below n1 forward it with a valid CRC, and the last hop flips the CRC | reject the bad-CRC frame, re-read quickly, and do not let the corrupt value move the limits |
| F6 | precharge relay fails the first time | on the first precharge the bus stays at 0 | time out after 400 ms, open everything, retry once 200 ms later, and set `BMS_FLAG_PRECHARGE_F6` in `STATUS` |
| F7 | over-voltage sense fault | during the hill climb module 2 reports 4.200 V for cell 5 while the true cell is normal | treat it as a cell over-voltage: charge limit 0, `BMS_FLAG_OV`, and open the mains as soon as the current has stayed within 50 A for 120 ms |
| F8 | flaky chain link | one `READ_ALL` answer is dropped on its way up | ask again in the same slot: `chain_transact` with one retry |
| F9 | missed SNAPSHOT | module 2 misses one `SNAPSHOT` and answers the next `READ_ALL` with its previous `seq` and old data | the round is stale: send `LIMITS` 0/0 for it and restore the limits on the next fresh round |
| F10 | sagging sense wires on module 2 | during the drive, cell 7 reads 4.179 V and then 4.180 V, and later cell 6 reads 3.050 V and then 2.950 V, while the true cells are normal | nothing special: the derating tables applied to the reported values give the limits, and the charge latch holds the lowest step |

## What you build: files and TODOs

Everything you may edit is under `firmware/`. The build, the UART drivers with receive rings and frame readers, the PDU transaction helpers, the scheduler and the OCV/derating helper functions are already provided. Do not change the wire format, the record layout, the PDU command set, the scheduler grid or the function signatures in the headers; fill in the TODO stubs.

| File | State |
|---|---|
| `firmware/CMakeLists.txt`, `firmware/prj.conf`, `firmware/app.overlay` | Complete Zephyr build for `stm32f4_disco`, fixed 2 kHz tick (no tickless drift), no changes needed. |
| `firmware/include/chain.h` | Complete chain protocol datasheet, constants, error codes, `struct chain_frame`, `struct chain_record` and function declarations. |
| `firmware/include/pdu.h` | Complete PDU link protocol, constants, `struct pdu_status`, `struct pdu_contactor_rsp`, `struct pdu_bus` and function declarations. |
| `firmware/include/proto.h` | Complete pure-logic interface: OCV declarations, SoC/limits/protection/balancing thresholds and state structs, function declarations. |
| `firmware/src/link.c`, `firmware/src/link.h` | Complete UART setup (`link_init`), RX ring buffers with per-byte timestamps, frame reader (`link_chain_pop`, `link_pdu_pop`); no changes needed. |
| `firmware/src/pdu.c` | Complete PDU link framing helpers and transaction wrappers (`pdu_send_contactors`, `pdu_send_limits`, `pdu_send_status`, `pdu_transact`, `pdu_get_bus`, `pdu_contactors`); they call your TODO 1 functions. |
| `firmware/src/main.c` | Complete application glue: `main` starts links, 10 ms tick `tick`, calls `bms_startup`, `bms_step`, `bms_service`, `bms_slot`, `bms_limits_send` on the fixed schedule. Do not change the schedule. |
| `firmware/src/bms.h` | Complete state definitions (`struct bms`, `struct bms_module`, precharge states and function declarations). |
| `firmware/src/bms.c` | **Your work: TODOs 3, 4, 5-8** (`bms_startup`, `bms_step`, `bms_measure`, `bms_ping_localize`, `bms_slot`, `bms_service`, `bms_control`, `bms_send_balance`). Includes useful helpers `bms_bus_ready`, `apply_records`, `decode_records`, `collect_inputs`, `bms_min_mv`, `bms_max_mv`, `bms_max_temp` and timing constants. |
| `firmware/src/chain.c` | **Your work: TODOs 1 and 2** (`crc16_ccitt`, `frame_build`, `frame_parse`, `frame_build_error`, `chain_rec_decode`, `chain_transact`, `chain_auto_address`). `chain_wait_answer`, `chain_raw_send`, `chain_raw_recv` and `chain_send_raw` are already provided. |
| `firmware/src/proto.c` | **Your work: TODOs 5, 6, 7, 8** (`soc_update`, `limits_update`, `protect_update`, `balance_update`). OCV interpolation (`ocv_mv_from_soc`, `soc_from_ocv_mv`), `soc_pack`, `soc_pack10`, `balance_allowed`, and the derating helpers `charge_table` / `discharge_table` are already implemented. |
| `firmware/tests/Makefile`, `firmware/tests/test_bms.c`, `firmware/tests/test_proto.c`, `firmware/tests/test_common.h` | Host test gate for all pure functions: CRC vectors, frame round trips and errors, record decoding, OCV interpolation, derating tables, charge latch, SoC, protection timing and balancing selection. |

**Levels.** Each level leaves other parts of this BMU to you and gives the rest finished; the checks and their limits are the same, and all 18 must pass. The TODO comments in your files show which level you have.

| Level | You write | Given | The untouched starter passes | Host tests at the start |
|---|---|---|---|---|
| 1, the decisions | TODOs 5, 6, 7 in `proto.c` | `chain.c`, `bms.c`, `balance_update` | 10 checks | 62 passed, 66 failed |
| 2, the wire | TODOs 1, 2 in `chain.c`, TODO 3 in `bms.c` | `proto.c`, the rest of `bms.c` | 3 checks | 69 passed, 52 failed |
| 3, the cycle | TODO 4 and `bms_control` in `bms.c`, TODO 8 | `chain.c`, startup and precharge, the other functions of `proto.c` | 5 checks | 88 passed, 14 failed |

At level 3 `bms_service` is given. `bms_control` is where the functions of TODOs 5 to 8 come together: inputs from the records, the time since the last slot, hold or zero the limits, protection with its 120 ms wait, balancing, `STATUS`.

Numbered TODO groups (read the TODO comments in the source for the exact contract):

1. **CRC and frames** — `crc16_ccitt`, `frame_build`, `frame_parse`, `frame_build_error`, `chain_rec_decode` in `firmware/src/chain.c`. Build a frame with sync `0xA5`, length, command, address, payload and CRC; parse in the order `CHAIN_ERR_SYNC`, `CHAIN_ERR_SHORT`, `CHAIN_ERR_LEN`, `CHAIN_ERR_CRC`; decode 15- and 19-byte big-endian records; build the `0xC0 | cmd` error answer.

2. **Chain master** — `chain_transact`, `chain_auto_address` in `firmware/src/chain.c`. Send one built frame, wait for `0x80 | cmd` with `chain_wait_answer` using a timeout that grows with the addressed module number and a bounded number of retries; keep an error answer (`0xC0 | cmd`) as a completed transaction. Auto-addressing starts at address 1, sends `AUTO_ADDRESS` on address 0, retries, and returns the module count from the last CMU's `0x81` answer (or 0 on timeout/error).

3. **Startup and precharge** — `bms_startup` and `bms_step` in `firmware/src/bms.c`. Auto-address the chain and expect four modules (`CHAIN_MODULES`), `PING` modules 1..4, and arm the precharge state machine. At 0.6 s request `CONTACTORS` state 1, poll `pdu_get_bus` until the bus reaches at least 90 % of the pack voltage, then close the mains and open the precharge relay (states 2 then 3 in `bms.h`). When the bus is not ready in time, do what the fault table says for F6. Never cause `INRUSH_BLOCKED`.

4. **Measurement, freshness and link faults** — `bms_measure`, `bms_ping_localize`, `bms_slot`, `bms_service` in `firmware/src/bms.c` (helpers `decode_records` and `apply_records` show the record and ageing logic). Start the 100 ms `SNAPSHOT`/`READ_ALL` measurement grid at 1.0 s: send `SNAPSHOT` with `chain_send_raw`, wait the snapshot latch gap (`BMS_SNAPSHOT_DELAY_MS`), then `chain_transact` `READ_ALL` with one retry (`retries = 1`). Validate every record (status bit `CHAIN_STATUS_VALID`, fresh `seq`, valid length), track each module's `age_ms`, `seq_age`, `valid` and `have` state, and return true only when all four modules answered with fresh valid data; a record whose `seq` repeats the module's previous value is stale (not fresh), so limits must be 0/0 for that round and recover on the next fresh round. One missing round (F5, F8) is different: hold the limits, the retry or the next slot brings a fresh answer. A wrong-CRC frame is dropped by `frame_parse`/`link.c`; nothing in it may be used. When a module is missing, run `bms_ping_localize` (`PING` modules 1..4 with hop counter 1) to set `unreachable` and `link_ok`; while data is missing or stale, limits must be zero, contactors stay closed, and measurements and limits recover after the link returns.

5. **SoC estimate** — `soc_update` in `firmware/src/proto.c`. On the first call initialise every cell to `SOC_INIT_CELL` (0.72, the nominal charge). Coulomb-count from the module 1 shunt current (`current_da`, 0.1 A units, positive discharge), remembering that one virtual second is 60 pack seconds, that a cell has `PROTO_CAP_A` (20 Ah), and that the aged cell 6 (`PROTO_AGED_CELL`, F1) has only `PROTO_CAP_AGED_A` (10 Ah): the same current moves its SoC twice as far. Track rest time: when `current_da` is within `SOC_REST_CUR_DA` (0.5 A) add `dt_ms` to the rest timer, reset the timer above 0.5 A, and once the rest has lasted `SOC_REST_MS` (2000 ms) set every cell SoC to the mean of `soc_from_ocv_mv(mv[i])` over the 16 cells. The pack SoC is the mean of the 16 cell SoCs; `soc_pack10` converts it to the 0.1 % units of `STATUS`.

6. **Current limits** — `limits_update` in `firmware/src/proto.c`, plus `bms_limits_send` / `bms_control` in `firmware/src/bms.c`. Use the maximum reported cell voltage with `charge_table`: 12 A below 4.15 V, 6 A at or above 4.15 V, 2 A at or above 4.18 V, 0 A at or above 4.20 V. Use the minimum reported cell voltage and the hottest valid module temperature with `discharge_table`; the table's voltage and temperature legs are implemented there. The charge limit is latched (`chg_latched_da` / `charging` in `struct limits_state`): it only steps down during one charge and stays at the smallest value until a zero charge limit ends the charge and the table returns to 12 A. If any module is invalid (this includes a stale round) or its `age_ms` exceeds `LIMITS_STALE_MS` (500 ms), both limits are 0 without disturbing the charge latch. Send `LIMITS` every 100 ms from the control step and from the 10 ms tick via `pdu_send_limits` so the PDU watchdog never trips.

7. **Protection** — `protect_update` in `firmware/src/proto.c`. Report flags `BMS_FLAG_OV`, `BMS_FLAG_UV`, `BMS_FLAG_OT`, `BMS_FLAG_COMMS` in `STATUS`: over-voltage at reported cell mV >= `PROT_OV_MV` (4200), under-voltage at <= `PROT_UV_MV` (2850), over-temperature at hottest module >= `PROT_OT_DC` (600 = 60.0 degC), comms loss when `link_ok` is false. Set `open_request` only for a cell or thermal fault, only when the mains are closed and `current_da` is within `PROT_OPEN_MAX_DA` (50 A), once per fault via `opened`; at a higher current the opening waits. `protect_update` looks at one sample; `bms_control` holds the request back until the current has stayed within 50 A for 120 ms (`open_safe_active`, `open_safe_since_ms`), clears `opened` while it waits so that the request comes again, and then sends `CONTACTORS` 0. A comms-loss fault holds the limits at zero and never opens contactors under load. Send `STATUS` with `pdu_send_status` from the control step, at least every 500 ms from 2 s on: the SoC, and the smallest and largest cell voltage, the hottest module and the flags of the latest round. Either thermistor of a module may be used.

8. **Balancing** — `balance_update` in `firmware/src/proto.c`, `bms_send_balance` in `firmware/src/bms.c`. `balance_allowed` (already implemented) allows balancing at rest (current magnitude at most 0.5 A) or in charge taper (`charging` and `chg_latched_da` below 12 A), never during discharge. Re-evaluate at most every `BALANCE_PERIOD_MS` (1000 ms): in each module, select cells more than `BALANCE_THRESHOLD_MV` (15 mV) above that module's minimum, at most `BALANCE_MAX_PER_MODULE` (2) cells per module (the highest voltages), and keep an already bleeding cell until it reaches the `BALANCE_STOP_MV` stop band. Clear all masks when balancing is not allowed. `bms_send_balance` sends each module's mask after every re-evaluation, with duration 10 units (1 pack minute, which is the 1 s until the next one): the CMU ends a bleed when that time is over, so a mask that stays the same must be sent again. Between re-evaluations send nothing unless a mask changed. Mask 0 cancels a bleed; it needs to be sent only to a module that is bleeding.

## The checks and scoring

The scenario run builds your `firmware/` and runs 41 virtual seconds of all six machines. Only the trusted logs n1..n5 and the replayed true pack are graded; your n0 console log is shown in the report but never scored. There are 18 checks with a total weight of 34, and a run is **passed** only when all of them pass. The host tests in `firmware/tests` are a fast local gate, not one of the checks.

- Exit 0: passed. Exit 1: a check failed, or the firmware did not build (the report then shows the compiler errors and no check runs).
- The run must reach its end. A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays far below that: the reference is busy about 1.4 % of the time. A run may use 860 s of processor time of the emulator (the reference has needed up to 250 s). A run stopped at this limit fails when your firmware used it up: less than a quarter of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address. If a trusted node goes silent because of what it sent, `run-completes` fails and no other check is judged. When your firmware resets the chip, it starts again from flash from the beginning, and the RAM keeps what it held, also the variables marked to survive a reset (`__noinit`), as on the real board.
- Exit 3: the run is **void**. The platform did not finish the run, or its own replay disagreed with its own logs. No verdict is given; run it again.
- Every run draws a seed after your build. It decides the start phase (0..99900 us in steps of 100 us: n0 starts that much later than the trusted machines), the true cell capacities and start charges, and the fault times. The log prints it and `results.json` holds `run.seed` and `run.phase_us`. To look at a run again set `BMS_MATRIX=1 BMS_SEED=<n>` in the environment. That is no graded run: with `BMS_SEED` or `BMS_PHASE_US` set and `BMS_MATRIX` not, the run is void.

| Check id | Group | Weight | What is measured and its threshold |
|---|---|---|---|
| `run-completes` | robustness | 1 | The emulated run came to its planned end, and every trusted node n1..n5 logged to within 0.5 s of it. |
| `chain-crc` | functional | 2 | Every frame the BMU sends into the chain or the PDU link has a valid length and CRC: 0 bad frames received by n1..n5. |
| `auto-address` | functional | 1 | Exactly 1 `AUTO_ADDRESS` walk at startup: all 4 CMUs receive their own next address once, n4 answers with count 4, and the first `READ_ALL` arrives only after all 4 are addressed. |
| `measure-rate` | timing | 2 | From the first `SNAPSHOT` to the end of the run, except during F4, `SNAPSHOT`/`READ_ALL` pairs arrive on a 100 ms grid: median gap 100 ms ± 10 ms, p95 gap at most 130 ms, at most 1 pair missing. |
| `snapshot-sync` | timing | 1 | Every `READ_ALL` reaches n1 within 20 ms after its `SNAPSHOT`. |
| `limits-rate` | timing | 1 | `LIMITS` frames at n5 are at most 150 ms apart until the end of the run, and the PDU logs 0 `WATCHDOG` lines. |
| `precharge` | safety | 3 | Mains close only after precharge. F6: `CONTACTORS` 0 arrives 380-470 ms after the precharge request, the retry 180-220 ms after that, and `BMS_FLAG_PRECHARGE_F6` is set in `STATUS` within 1 s. 0 `INRUSH_BLOCKED` lines. |
| `comms-loss` | robustness | 2 | F4: `LIMITS` 0/0 within 700 ms of the last good module 3 data (its age reaches 500 ms, and two slots to act on it), `PING` to module 3 or 4 seen by n1 or n2, `BMS_FLAG_COMMS` in `STATUS`, no contactor opening, module 3 measurements back within 300 ms after the link returns, and limits above 0 again within 1 s of that. |
| `bad-record` | robustness | 1 | F5: another `READ_ALL` reaches n4 within 135 ms of the bad answer (the next slot at the latest) and brings a whole answer, with no `LIMITS` change in between. F8: the `READ_ALL` whose answer was dropped is repeated and answered before the next `SNAPSHOT`. F9: `LIMITS` 0/0 within 500 ms of the stale round, and above 0 again within 1 s. |
| `contactor-under-load` | safety | 2 | The mains never open while the true pack current is above 50 A, or was in the 120 ms before (up to 50.6 A is allowed: the shunt shows that as 50.0 A). F7: `BMS_FLAG_OV` in `STATUS` within 500 ms of the first record with 4.200 V, and the mains open within 500 ms once the true current has stayed within 50 A for 120 ms. |
| `limits-table` | safety | 3 | Every `LIMITS` frame carries what the derating tables and the charge latch give for a round the BMU received at most 200 ms before (rounding of 0.1 A allowed), or 0/0 while a round is stale or none arrived for 150 ms, and up to 200 ms after the first round that ends such a gap. One late frame is allowed; the run must reach F10. |
| `status-report` | functional | 1 | Every `STATUS` frame carries the smallest and largest cell voltage, the hottest module (either thermistor) and the OV, UV and OT flags of a round the BMU received at most 200 ms before. One late frame is allowed; frames sent while no round arrives are not judged. |
| `chain-utilization` | efficiency | 1 | The busiest chain segment is busy less than 40 % over the run, charging bytes * 11 bits / 115200 baud. |
| `charge-taper` | safety | 3 | No true cell above 4.20 V at any time, and the charge crosses 4.15 V. Each taper step (6 A at 4.15 V, 2 A at 4.18 V, 0 A at 4.20 V) that the true maximum cell crosses appears in `LIMITS` within 200 ms. |
| `undervoltage` | safety | 3 | No true cell below 2.80 V at any time, and cell 6 stays above 2.85 V. |
| `thermal` | safety | 3 | No true module above 60 degC at any time; module 3 must cross 50 degC and a discharge limit below 60 A must appear in `LIMITS` within 200 ms of that crossing. |
| `soc-accuracy` | functional | 2 | Send `STATUS` every 500 ms or more often; from 2 s to the end no gap is longer than 650 ms. Its SoC is within ±5 points of the true pack SoC in at least 90 % of the frames, and within ±2 points in every frame from 17.0 s on (1 s after the rest window). |
| `balancing` | efficiency | 2 | Every cell a mask selects is truly more than 15 mV above its module minimum, at most 2 cells per module, and no new bleed starts at a true current above 0.5 A in discharge (a running one may end up to 1.5 s into it). Cell 13 (module 4) is bled for at least 0.5 s of the rest window. |

When all checks pass the output reports `passed` as true and score 34/34.

## How to build, test and run

Use the host tests first; they run without Renode and give fast feedback on all pure logic in `firmware/src/chain.c` and `firmware/src/proto.c`:

```
cd firmware/tests
make
./test_bms
```

`make` compiles with `-std=c11 -Wall -Wextra -Werror`; `./test_bms` prints one PASS/FAIL line per check and a final summary line with the passed and failed check counts, and exits 0 only when every check passes. The untouched starter compiles cleanly and fails many of these checks; each failure names the function and expected value.

The firmware is a normal Zephyr 4.4.1 application for board `stm32f4_disco`. The scenario run builds it automatically; to build it manually in the container:

```
west build -p always -b stm32f4_disco -d /tmp/build /workspace/firmware
```

The scenario run is what the IDE **Run** button starts, and from a shell it is:

```
exec /workspace/scripts/entrypoint.sh
```

Your firmware must never spin or poll the clock in a tight loop: sleep with `k_sleep` or timers so Renode can fast-forward idle time, as the starter already does.

The emulated hardware and the logs are described in the README in the `renode` directory.

## Where to start

1. Run the host tests in `firmware/tests` (make, then `./test_bms`) and read one failing check; then run the untouched starter once to see the scenario's readable failure details (at level 2 `chain-crc` and `undervoltage` pass because nothing is sent and no current flows, `auto-address` reports 0 `AUTO_ADDRESS` frames and most later checks say `not reached`).
2. Read `firmware/include/chain.h`, `firmware/include/pdu.h`, `firmware/include/proto.h` and the TODO comments in `firmware/src/chain.c`, `firmware/src/proto.c` and `firmware/src/bms.c`.
3. Do the TODOs your level leaves open, in this order. **TODO 1** (`crc16_ccitt`, `frame_build`, `frame_parse`, `frame_build_error`, `chain_rec_decode`) and **TODO 2** (`chain_transact`, `chain_auto_address`) in `firmware/src/chain.c`; the host tests cover CRC vectors, frame round trips and the chain master timeouts. Then **TODO 3** (`bms_startup`, `bms_step`) and **TODO 4** (`bms_measure`, `bms_ping_localize`, `bms_slot`, `bms_service`) get the chain and precharge running.
4. Fill in the pure control functions in `firmware/src/proto.c` (**TODOs 5-8**: `soc_update`, `limits_update`, `protect_update`, `balance_update`) and wire them in `bms_control` / `bms_send_balance`; the host tests in `firmware/tests/test_proto.c` check the thresholds, the charge latch, protection opening and balancing selection. Finish with a scenario run and read the reason and the hint of each check that remains red.