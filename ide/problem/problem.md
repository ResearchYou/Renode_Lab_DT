> **This session runs the level named in `LEVEL.md`, the file next to this one.** `CONFIG_HALO_LEVEL` in `prj.conf` shows the level and cannot change it.
>
> **What this level asks and where to look first.** The level 1 starter fails `hk-deadline` and `hk-latency`; the level 2 starter fails those two plus `uplink`, `dump-log` and `no-safe-mode`.
> Every check must pass, and the report's per-window latency table is the first place to look.

# HALO-7 flight computer: real-time clinic

## Story

HALO-7 is a stratospheric balloon gondola carrying a science payload.
Its flight computer (FC) runs Zephyr and talks over two UART links to the gondola's trusted bus controller (BC), which owns the radio and the power switches.
Every 10 ms the BC sends a SYNC frame and expects a housekeeping packet (HK) back within 2 ms; three missed packets in a row put the flight in safe mode and power-cycle the FC, losing the science of that pass.
HALO-6 lost three passes the same way: the software worked on the bench and failed only when science blocks, a sensor calibration and a command script from the ground arrived together.
Your job is to fix the flight software before HALO-7 launches and prove the fix on this Renode integration bench.

## Hardware and bench

Two STM32F4 Discovery boards (Cortex-M4F) run Zephyr 4.4.1 under Renode with a fixed 2 kHz tick and a 100 us global quantum. The run lasts 10.6 virtual seconds. Each board counts its own uptime in that virtual time, and the two can be up to about 100 ms apart by the end; every deadline is measured on the BC's clock.

| Node | Role | Firmware | UARTs |
|---|---|---|---|
| n0 | Flight computer (FC) | Your code in `firmware/` | USART3 = `halobus`; USART1 = `halolink`; USART2 = console |
| n1 | Bus controller (BC) | Trusted, outside your code | USART3 = `halobus`; USART1 = `halolink`; USART2 = evidence log |

Two UART hubs keep the 10 ms housekeeping traffic apart from the large science and command frames:

- `halobus` carries only SYNC from the BC and HK from the FC.
- `halolink` carries science blocks (SCI) and commands (CMD) from the BC, and the FC's replies: the compressed block (SCI_OUT), the acknowledgement of a command (ACK), the log dump (LOG) and the context-switch trace (TRACE).
- USART2 is a console for your own log lines; it is useful for debugging and is never graded. Every graded fact comes from the BC's evidence log.

The BC is trusted and has its own fixed plan: every command, science block, calibration request, log dump request and trace request in the run comes from it. You may change anything under `firmware/` (priorities, locks, threads, queues, the coder) as long as the wire contract in `firmware/include/halo.h` stays intact.

## Protocol and timing

Every frame on both links has the form:

```
0xA5 | type | len_lo | len_hi | payload (len bytes) | crc16_hi | crc16_lo
```

`crc16` is CRC-16/CCITT-FALSE (polynomial `0x1021`, initial value `0xFFFF`) over type..payload; multi-byte payload fields are little-endian. A receiver resynchronises on `0xA5` after a bad CRC or length. The full datasheet is `firmware/include/halo.h`.

### halobus

| Type | Direction | Payload | Timing |
|---|---|---|---|
| `0x01` SYNC | BC to FC | `frame` u16 | every 10 ms from 0.1 s, frame 1 first |
| `0x81` HK | FC to BC | `frame` u16, `meteo_seq` u16, `meteo_t_ms` u32, `pressure_pa` u32, `temp_cdeg` i16, `meteo_chk` u16, `tlm_backlog` u8, `cmd_count` u16, `param_crc` u16 | 21 bytes, one per SYNC, answers the latest SYNC frame number |

### halolink

| Type | Direction | Payload | Notes |
|---|---|---|---|
| `0x10` SCI | BC to FC | `block` u16, `n` u16, `samples` i16[n] | n = 512 samples |
| `0x90` SCI_OUT | FC to BC | `block` u16, `n` u16, `nbits` u32, coded bytes | output of `halo_compress` |
| `0x20` CMD | BC to FC | `id` u16, `op` u8, `arg` u32 | ops below |
| `0xA0` ACK | FC to BC | `id` u16, `status` u8, `param_crc` u16 | status 0 ok, 1 bad op, 2 bad arg |
| `0xB0` LOG | FC to BC | `part` u16, `last` u8, text... | DUMP_LOG reply, parts of at most 200 text bytes |
| `0xB1` TRACE | FC to BC | `count` u8, events (8 bytes each) | TRACE reply |

Command ops:

- 0 NOP: no effect.
- 1 PARAM_SET: `arg` is index u8 << 24 | value u24, index < 64. The FC stores the value in its 64-entry parameter table and recomputes the CRC-16 (which covers the parameter and calibration tables), which every ACK and HK carries. The table is all zero at boot.
The `param_crc` in an HK must include every PARAM_SET whose ACK the BC had received before the SYNC that triggered that HK: for example, if the ACK for PARAM_SET id 10 arrived before the SYNC for frame 20, the HK for frame 20 carries the table with id 10 and all earlier acked PARAM_SETs applied.
- 2 CAL (calibration): `arg` is a signed `int32` ground-pressure correction in Pa. Ask the meteo task to rebuild the 64-point calibration table with that correction (formula in `firmware/include/halo.h`).
- 3 DUMP_LOG: send the logbook in LOG parts.
- 4 TRACE: send the last 64 trace-ring events.

`param_crc` is CRC-16/CCITT-FALSE over the 256 bytes of the parameter table followed by the 256 bytes of the calibration table (the 64 `uint32` entries of each table in order, each little-endian). The calibration table is all zero before the first CAL.

A trace event is 8 bytes: `t_us` u32, `kind` u8, `thread` u8, `arg` u16. Kinds are 1 switch-in, 2 switch-out, 3 interrupt service routine (ISR) enter, 4 ISR exit, 5 lock wait, 6 lock take, 7 lock give, 8 mark. Thread ids 0..7 are the table in `firmware/include/halo.h`.

### Meteo and science contracts

- Flight profile: altitude h = 21000 + 6 t m, where t is firmware uptime in seconds. In the 20-32 km standard-atmosphere layer, T = 216.65 + 0.001 (h - 20000) K and p = 5474.889 (216.65 / T)^34.1632 Pa. `pressure_pa` is round(p); `temp_cdeg` is round((T - 273.15) * 100).
- `meteo_chk` is CRC-16/CCITT-FALSE over the 12 bytes `meteo_seq`, `meteo_t_ms`, `pressure_pa`, `temp_cdeg` in HK layout. `meteo_t_ms` is the firmware uptime at which the values were computed; the meteo task publishes a new snapshot every 100 ms. The published snapshot must be consistent in every housekeeping frame (`meteo_chk` valid), whatever the tasks are doing.
- Keep a lock around the snapshot when one task writes it and another copies it. On a real Cortex-M4 an interrupt can arrive in the middle of the copy, and the HK then carries half of the old snapshot and half of the new one. **The lab cannot judge a missing lock around a short copy:** Renode takes interrupts only between blocks of instructions, and bytes from the other board arrive only every 100 us, so such a copy looks indivisible here. `hk-consistent` sees a torn snapshot only when the unprotected stretch is long, for example when values are computed between two writes. A pass is therefore no proof that the lock can go.
- Each CAL carries a signed ground-pressure correction `c` in Pa. The 64-point table is `cal[i] = floor(5474.889 * (216.65 / T)^34.1632 + 0.5) + c` with `T = 216.65 + 0.001 * (250 i)` K, `i = 0..63` (the formula is in `firmware/include/halo.h`; the starter's model is in `firmware/src/atmosphere.c`, the CAL loop in `firmware/src/meteo.c` and the calibration table and `param_crc` in `firmware/src/params.c`). The table is all zero before the first CAL and is part of `param_crc` after the parameter table; the BC accepts the old or new table on a CAL's ACK and for 250 ms after it, and every HK later than 250 ms after the CAL's ACK must carry the new table, so a CAL that is never serviced or ignores its correction fails `uplink`.
- A science block has 512 int16 samples. `halo_compress` in `firmware/src/compress.c` is an adaptive Rice coder: difference from the previous sample (0 before the first), zigzag, 8 groups of 64 samples, each group picks the smallest k in 0..15, emits k in 4 bits, then for each sample either q ones, a zero and k low bits when q < 24, or 24 ones and the raw 17 bits on escape; bits are MSB first, `nbits` counts the bits before zero padding. The BC decodes SCI_OUT and accepts any bitstream that decodes to the original samples, so the size bound is what matters.

### Plan windows and timing

| Quantity | Value |
|---|---|
| Virtual run length | 10.6 s; TRACE at 9.5 s; last SYNC at 9.99 s |
| SYNC period | every 10 ms from 0.1 s, frame 1 first |
| HK deadline | 2.0 ms after each SYNC |
| Meteo period | every 100 ms |
| Science blocks | 258 in the plan: 8 blocks every 200 ms from 0.5 to 1.9 s, 200 blocks every 20 ms from 2.0 to 6.0 s, 50 blocks every 20 ms from 8.0 to 9.0 s |
| ACK limit | 50 ms after its CMD |
| DUMP_LOG | returns within 1.0 s of the request |
| TRACE | one reply for each request, with the last 64 events |

The plan differs by level:

- Level 1 (course lab): CAL at 3.0, 3.5 and 4.0 s; the command script from 6.5 s; no DUMP_LOG; science pass 2 from 8.0 s.
- Level 2 (hackathon): CAL at 3.0, 3.5, 4.0 and 8.5 s; the command script from 6.5 s; DUMP_LOG at 7.0 and 8.6 s; six TRACE requests (ids 161-166), one every 1.4 ms from 7.4995 s; three single commands at 7.80, 7.85 and 7.90 s (ids 167-169): a PARAM_SET of index 63, a PARAM_SET of index 64 (there is no such entry: status 2, bad argument) and op 5 (there is no such op: status 1, bad op); science pass 2 from 8.0 s.

The command script is how the ground station uploads commands: in blocks of 16 commands sent back to back, about 41 us apart, without waiting for the ACKs, one block every 9.0 ms. The script here has 10 blocks (ids 1-160, the last block at 6.581 s). The bench fills it with NOPs, so it loads the command path and changes nothing else. Up to 16 commands can therefore arrive before you have answered the first one.

These are the times for a phase of 0. Each run draws a phase from 0 to 9.999 ms and sends every command (CAL, script, DUMP_LOG, TRACE, single commands) that much later. SYNC and the science blocks do not move. The first log line prints the phase and how to repeat the run with it.

## The flight software and files you edit

The starter is not a skeleton: it is a complete flight software tree that builds, boots and answers the bus, with three concurrency faults that a real team could ship. Nothing in it says TODO. Everything under `firmware/` is yours to edit.

Current threads and priorities in `firmware/src/main.c` (lower number = higher priority):

| Thread / context | Priority | Trigger | Work |
|---|---|---|---|
| `bus_sched` | 2 | SYNC on halobus | copy the meteo snapshot, read counters, send HK |
| uplink RX handler | interrupt | halolink RX | parse frames, execute commands and send ACK |
| `telemetry` | 8 | SCI block | compress and send SCI_OUT (about 8-12 ms of CPU) |
| `meteo` | 10 | every 100 ms, CAL | evaluate the atmosphere model, publish the snapshot; CAL rebuilds the calibration table with the command's correction (about 13 ms of CPU) for `param_crc` |
| `logbook` | 12 | DUMP_LOG | format and send the logbook (about 120 ms) |

Files:

| File | Content |
|---|---|
| `firmware/include/halo.h` | Protocol datasheet: frame types, message structs, opcodes, status codes, trace kinds and thread ids, function prototypes. Keep the wire contract. |
| `firmware/src/main.c` | UART devices, shared kernel objects (`info_lock`, `log_lock`, `sync_tick`, `sci_tick`, `cal_tick`, `dump_tick`, `trace_tick`), thread priorities and definitions, bus RX handler `bus_isr`, SYNC queue `bus_sync_put` / `bus_sync_take`. |
| `firmware/src/log_share.h` | Declarations of the shared kernel objects. |
| `firmware/src/bus_sched.c` | SYNC -> HK path: `send_hk` and `bus_sched_thread`. |
| `firmware/src/uplink.c` | halolink transmitter and receiver: `halolink_isr`, `execute_cmd`, `handle_frame`, `uplink_send_ack`, `halolink_send`, `uplink_cmd_count`, `uplink_backlog`. |
| `firmware/src/telemetry.c` | Two-slot science pool and the `telemetry_thread` that calls `halo_compress`. |
| `firmware/src/compress.c` | Adaptive Rice coder `halo_compress`. |
| `firmware/src/meteo.c` | `meteo_update`, `meteo_calibrate`, `meteo_request_cal` and `meteo_thread`. |
| `firmware/src/atmosphere.c` | Standard-atmosphere model: `atmo_altitude_m`, `atmo_temp_k`, `atmo_pressure_pa`, `atmo_pressure_view`, `atmo_temp_cdeg_view`. |
| `firmware/src/infobus.c` | Published meteo snapshot: `infobus_publish_locked`, `infobus_snapshot_locked`, `infobus_publish_seq`. |
| `firmware/src/logbook.c` | Logbook ring and flush: `logbook_init`, `logbook_add_cmd`, `logbook_add_cal`, `logbook_add_meteo`, `logbook_format`, `logbook_flush`, `logbook_thread`. |
| `firmware/src/params.c` | 64-entry parameter table, calibration table and 4 KiB configuration image: `params_init`, `params_set`, `params_crc`, `params_cal_begin`, `params_cal_set`, `params_cal_verify`, `params_cal_end`, `params_cal_commit`, `params_persist`. |
| `firmware/src/trace.c` | User-tracing hooks and the 1024-event RAM ring: `trace_record`, `trace_mark`, `trace_collect`, plus the `CONFIG_TRACING_USER` hook functions. |
| `firmware/src/frame.c` | Framing, CRC-16 and payload packing/unpacking: `halo_crc16_update`, `halo_crc16`, `halo_frame_build`, `halo_hk_pack`, `halo_sync_unpack`, `halo_cmd_unpack`, `halo_ack_pack`, `halo_meteo_chk`. |
| `firmware/CMakeLists.txt`, `firmware/prj.conf`, `firmware/Kconfig`, `firmware/boards/stm32f4_disco.overlay` | Zephyr build configuration for `stm32f4_disco`, the 2 kHz fixed tick, `CONFIG_HALO_LEVEL`, the USART1 overlay. |

The image level is baked in as `CONFIG_HALO_LEVEL` (1 or 2); the trusted BC's plan follows the same level.

## What each level asks

What is graded is observable behaviour at the bus controller, never the shape of your code.

**Both levels.** The firmware must build; boot and answer the first SYNC with HK by 0.5 s; answer every SYNC from frame 50 to the last, frame 990, with one HK within 2.0 ms; keep HK latency p99 at or below 1.4 ms and max at or below 1.8 ms; carry a valid `meteo_chk` in every HK; keep every meteo snapshot fresh and equal to the model; return every planned science block decoded, within the size and time bounds; ACK every command once, in order, within 50 ms with the correct status and `param_crc` (parameter and calibration tables); carry the correct `param_crc` and `cmd_count` in every HK; and reply to every TRACE with your last 64 events. The BC must never see three missed HK in a row; it starts counting at your first HK, or at 0.5 s if none has come by then.

**Level 1 (course lab).** The science pass, the three CAL windows (3.0, 3.5, 4.0 s), the command script and the second science pass arrive on the plan. There is no DUMP_LOG; `dump-log` passes as "not in plan (level 1)". All 12 checks must pass. The untouched starter fails `hk-deadline` and `hk-latency` around the CAL windows and through the science pass; the other checks pass.

**Level 2 (hackathon).** Everything in level 1, plus a CAL at 8.5 s, DUMP_LOG requests at 7.0 and 8.6 s, six TRACE requests from 7.4995 s and the three single commands from 7.80 s. Each DUMP_LOG must return every part within 1.0 s while HK continues to be answered, and no three HK frames in a row may go missing. All 12 checks must pass. The untouched starter fails `hk-deadline` and `hk-latency`, and additionally `uplink`, `dump-log` and `no-safe-mode` after the DUMP_LOG at 7.0 s; in some phases `science` fails as well, because the same fault stops the science thread.

## The twelve checks and scoring

The trusted validator scores the BC evidence log with these 12 checks (labkit ids). Each check is weighted; the run passes only when all 12 pass, and the reported score is the sum of the weights of passing checks (102 in all). A failed check prints a readable reason naming the failing frames or blocks.

| Id | Weight | What is measured and threshold |
|---|---|---|
| `build` | 1 | Gate: `firmware/` builds a Zephyr ELF for `stm32f4_disco`. A build failure still writes the report with the compiler log and blocks every other check. |
| `run-completes` | 1 | The simulation runs to its end: the BC logs the end of its plan at 10.01 s, and Renode needs at most 290 s of processor time and 1100 MiB of memory and writes at most 64 MiB of log. A run stopped at this limit fails when your firmware used it up: less than half of the run was reached (a loop that reads a register or the clock again and again slows the emulation that much, also when it is short), your processor was found busy for more than half of the time, or the run got stuck later in a loop that never sleeps, for example one of resets. Otherwise it is not judged: the grading machine was probably busy, so run it again. A reset of the chip starts your firmware again from flash and keeps the RAM; the bus controller and its log carry on, and the run is not restarted. A run also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report names the address. If your firmware ends the run early, for example by sending without end or by never sleeping, this check fails and no other check is judged. Firmware that merely stops answering does not end the run. |
| `boot` | 2 | First HK by 0.5 s. |
| `hk-deadline` | 25 | Every SYNC from frame 50 to the last, frame 990, gets exactly one HK, within 2.0 ms. A late, missing or second HK fails, and so does an HK for a frame number the BC has not sent. |
| `hk-latency` | 10 | Over all HK latencies: nearest-rank p99 <= 1.4 ms (70 % of the deadline) and max <= 1.8 ms (90 %). |
| `hk-consistent` | 10 | `meteo_chk` is valid in every HK (CRC-16 over the 12-byte snapshot fields). |
| `meteo-fresh` | 8 | In every HK, `meteo_t_ms` is at most 350 ms before the SYNC (2.5 meteo periods, plus 100 ms because the two boards' clocks drift apart by up to about 100 ms during a run) and at most 100 ms after it, and `pressure_pa` and `temp_cdeg` are within 2 Pa and 2 cdeg of the flight profile at `meteo_t_ms`. Rounding uses 0.5 of each. |
| `science` | 15 | All 258 planned blocks returned exactly once, decoding to the original samples, coded size <= 62 % of raw (512 samples x 16 bits), each within 300 ms of its SCI. |
| `uplink` | 10 | Every CMD acked once, in order, within 50 ms, with status 0, or 1 for an unknown op and 2 for a PARAM_SET index over 63. `param_crc` in the ACK covers every command up to and including its own. `param_crc` and `cmd_count` in an HK include every command whose ACK reached the BC before the SYNC, and none the BC had not sent when the HK arrived. For the calibration table there are 250 ms after the CAL's ACK in which the old and the new table are both right. |
| `dump-log` | 8 | Each DUMP_LOG returns contiguous parts from 0 (at most 5 parts, each at most 200 text bytes), `last` set only on the final part, final part within 1.0 s, and every SYNC in the next 50 ms gets its HK. The text must contain, in order, the record of every command acked more than 50 ms before the request (record format in `firmware/include/halo.h`; the starter's logbook already writes it). Level 1 passes as not in plan. |
| `no-safe-mode` | 10 | The BC never saw 3 missed HK in a row, counted from the first HK or from 0.5 s, whichever is earlier. |
| `trace` | 2 | One reply for each TRACE request, with 64 events, `t_us` never going back, the newest event at most 250 ms older than the reply, kinds 1..8, thread ids 0..7, and ISR enter/exit paired. |

The report also shows HK latency over time with the plan windows shaded, per-window latency statistics, telemetry latency, coded science size, and the FC console. These extras have no weight but are the fastest way to see a fault move or disappear.

## How to build and run

In the IDE, press **Run**. A run builds `firmware/` for `stm32f4_disco` with Zephyr 4.4.1, runs this Renode bench for 10.6 virtual seconds against the trusted BC, and writes `output/results.json` and `report.html`. The run exits 0 when all 12 checks pass and 1 when one fails. Exit 3 is a void run: the bench itself failed, nothing was judged, and you should press Run again. The build log has the compiler errors if the build fails; the FC console is in the report and in the output directory, and the graded BC evidence log is also written there. From a checkout, run the digital-twin service with Docker Compose:

```
docker compose up digital-twin
```

The simulation may use 290 s of processor time (correct firmware needs about 90 s); a run stopped there fails `run-completes` or is not judged, as the check table says. The firmware must never busy-wait or poll the clock in a tight loop: Renode serves every SysTick read as an MMIO access, so a spinning STM32F4 costs about 25 wall seconds per virtual second. Sleep with `k_sleep` or `k_msleep`, or wait on semaphores, mutexes and message queues so Renode can skip idle time. The starter's threads already sleep.

## Where the hints are

- `docs/hints.md`: an ordered 15-hint ladder (8 hints for level 1, then 7 for level 2), from a gentle symptom to a specific direction. No patch code.
- `ide/problem/incidents/`: HALO-6 incident extracts from the BC evidence log. Level 1 has `b1-cal.txt` (the first late HK in the CAL at 3.0 s). Level 2 has all three: `b1-cal.txt`, `b2-dump.txt` (the DUMP_LOG request at 7.0 s with the HKs that follow) and `b3-uplink.txt` (late HKs during a command script). The extracts were recorded with HALO-6's flight plan: its script had other commands and started at 6.0 s, so times and ids differ from your runs.
- `docs/SCENARIO.md`: the design spec (topology, protocol, plan, timing and fault schedule).

## Where to start

1. Read `firmware/include/halo.h` and the thread setup in `firmware/src/main.c`, then run the untouched starter once and read the failed check lines and the incident files. Compare the report's HK latency chart with the plan windows.
2. Follow one failing path at a time: `firmware/src/bus_sched.c`, `firmware/src/meteo.c` and `firmware/src/infobus.c` for the HK path and snapshot publishing; `firmware/src/logbook.c` and `firmware/src/infobus.c` for the log flush; `firmware/src/uplink.c` and `firmware/src/params.c` for the command path.
3. Keep the wire contract and `meteo_chk`, `param_crc`, Rice-coded SCI_OUT and ACK-after-execution behaviour intact while you change concurrency. Rerun and check all 11 lines, not only the one you were chasing.

## Glossary

| Term | Meaning |
|---|---|
| FC / BC | Flight computer (n0, your firmware) / bus controller (n1, trusted, owns the radio and power switches). |
| `halobus` / `halolink` | The two Renode UART hubs: 10 ms SYNC/HK traffic / science blocks, commands and replies. |
| `SYNC` | 10 ms frame from the BC carrying the frame number the next HK must echo. |
| Housekeeping (HK) | The 21-byte periodic status packet: frame number, meteo snapshot and CRC, telemetry backlog, command count and parameter-table CRC. |
| Safe mode | What the story's BC enters after three missed HK in a row; it power-cycles the FC and loses the pass. |
| UART / USART | Serial port peripheral; here emulated by Renode, with bytes delivered almost instantly (no baud simulation). |
| Renode | The emulator that runs both STM32F4 boards and their UART hubs. |
| Zephyr | The real-time operating system the firmware is built with (version 4.4.1). |
| Virtual time | The emulated clock of the Renode machines. A run lasts 10.6 virtual seconds, which takes wall time on the cluster. |
| Fixed tick | Both firmwares use a non-tickless 2 kHz Zephyr tick, which keeps their clocks within about 100 ms of each other over a run; sleeps round up to 500 us. |
| Thread priority | Zephyr scheduling priority; a lower number runs first. |
| ISR | Interrupt service routine: code that runs when a UART interrupt arrives, preempting threads. |
| Context switch | A change of which thread or ISR is running, recorded in the trace. |
| Trace | The FC's 1024-event RAM ring of context switches and ISR entries/exits, returned on a TRACE request; it is a debugging aid and its content is not trusted by the grader. |
| Preemption | A higher-priority thread or ISR interrupting a lower-priority one. |
| Priority inversion | A high-priority thread waiting for a lock held by a low-priority thread, while a medium-priority thread keeps the low-priority holder from running. |
| Priority inheritance | Priority inheritance is a lock-owner mechanism where the owner temporarily inherits the priority of the highest-priority thread waiting on the lock, so it can run sooner, finish and release the lock. A plain Zephyr semaphore (`k_sem`) has no priority inheritance, while a mutex (`k_mutex`) does. |
| Critical section | Code that runs while holding a lock; its length bounds how long other threads can be blocked. |
| Semaphore / mutex | Zephyr synchronisation objects. A plain semaphore (`k_sem`) has no priority inheritance; a mutex (`k_mutex`) implements priority inheritance and ownership. |
| Lock order | The fixed order in which threads take two or more locks; taking them in opposite orders can deadlock. |
| Deadlock | Two threads each holding a lock and waiting for the lock the other holds, so neither ever proceeds. |
| Snapshot | One complete meteo reading (`seq`, time, pressure, temperature, check) published for the HK task to read. |
| Torn read | Reading a snapshot while it is half updated, so fields from two different readings are mixed and `meteo_chk` no longer matches. |
| Meteo | The meteorology task: standard-atmosphere pressure and temperature every 100 ms; CAL rebuilds its calibration table with the command's correction. |
| CAL (calibration) | Rebuilding the 64-point pressure table with the command's signed Pa correction; a multi-millisecond computation; the table is all zero before the first CAL and is covered by `param_crc` after the parameter table. |
| Telemetry | The task that compresses a received science block and sends SCI_OUT. |
| Science block / SCI / SCI_OUT | One 512-sample block sent by the BC on halolink / the compressed reply the FC sends back. |
| Rice coding | Lossless compression of integer samples using per-group unary quotients and k low bits; the FC's `halo_compress`. |
| CRC-16/CCITT-FALSE | Frame and snapshot checksum, polynomial `0x1021`, initial value `0xFFFF`. |
| Parameter table / `param_crc` | 64 uint32 configuration entries set by PARAM_SET and the 64-entry calibration table / CRC-16 over the parameter table followed by the calibration table, carried in every ACK and HK. |
| `u24` | Unsigned 24-bit integer (0 to 16777215): PARAM_SET's `arg` packs the 8-bit parameter index in the top byte and the 24-bit value in the low three bytes. |
| `cdeg` | Centidegrees Celsius (hundredths of a degree): 20 cdeg = 0.20 °C, the unit of `temp_cdeg`. |
| Uplink | The FC's command path from the ground (BC) on halolink: CMD parsing, execution and ACK. |
| CMD / ACK | A command frame from the BC / the FC's one reply carrying the command id, status and current `param_crc`. |
| DUMP_LOG / logbook | A request to send the 512-entry event log / the ring of records and the code that formats and flushes it in LOG parts. |
| `meteo_chk` | CRC-16 of the meteo snapshot fields, computed when the snapshot is published and checked in every HK. |
| `tlm_backlog` | Evidence-log abbreviation for the HK's telemetry backlog field: the number of science blocks waiting for the telemetry task. |
| `pcrc` | Evidence-log abbreviation for the HK's `param_crc` field, the CRC-16 of the parameter and calibration tables; ACK evidence lines show the same CRC as `crc=` and the expected value as `want=`. |
| `mt` | Evidence-log abbreviation for the HK's `meteo_t_ms` field: the meteo snapshot timestamp in milliseconds of firmware uptime. |
| `tc` | Evidence-log abbreviation for the HK's `temp_cdeg` field: the snapshot temperature in centidegrees Celsius. |
| `cmd_count` | Number of commands executed so far, reported in HK. A refused command (status 1 or 2) counts too. |
| p99 | Nearest-rank 99th percentile: the smallest latency with at least 99 % of the samples at or below it. |
| Framing | `0xA5` sync byte, type, length, payload and CRC-16 envelope around every message. |
| Little-endian | Multi-byte integers are sent least-significant byte first. |
| `k_sleep` / `k_msleep` | Zephyr sleep calls used to wait without spinning. |