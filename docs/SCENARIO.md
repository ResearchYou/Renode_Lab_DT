# HALO: a real-time clinic on a balloon flight computer (design spec)

Branch: `stm32f4-multi/halo-priority-clinic`. Image tags: `stm32f4-multi-halo-priority-clinic`
(hackathon, level 2) and `...-l1` (course lab, level 1). Status: spec. Replaces roadmap row 8
("priority inversion clinic"): the evidence must come from a trusted node, so the scenario
has two machines, not one. What is already known: a Renode UART hub delivers bytes in about
4 us at quantum 100 us, does not emulate baud, and is byte-identical with
`SetGlobalSerialExecution true` (`factory/spikes/uart-bus/FINDINGS.md`). Renode's Cortex-M
runs at `PerformanceInMips` 100 by default: 1 ms of virtual CPU is about 100 000 instructions.

## 1. Story

HALO-7 is a stratospheric balloon gondola. Its flight computer (FC) runs Zephyr and talks to
the gondola's bus controller (BC), which owns the radio and the power switches. Every 10 ms
the BC sends a frame sync and expects a housekeeping packet back within 2 ms. Three missed
packets in a row and the BC power-cycles the FC: the flight is in safe mode and the science
of that pass is lost.

HALO-6 flew last month and lost three passes. The flight software team left the code, the
bus controller's logs and the FC's context-switch traces from those incidents. The software
works on the bench. It fails only when science data, a sensor calibration and a script of
ground commands arrive together, which is exactly what the flight plan of HALO-7 does in its
first ten seconds over the ground station.

The participant is the engineer who must find out why, fix it before HALO-7 launches, and
prove the fix on the integration bench (this Renode setup). The starter is not a skeleton:
it is the complete flight software, about 900 lines, with three real-time bugs a real team
could ship. Nothing in it says TODO.

Teaching goals: priority inversion and priority inheritance (and why inheritance alone does
not bound blocking when the critical section is long); bounded critical sections and
publishing a snapshot (copy under a short lock, double buffer or sequence lock); lock
ordering and deadlock; interrupt handlers that do too much and deferring work to a thread or
work queue; rate-monotonic priority assignment; reading a context-switch trace.

Time is virtual: each board counts its own uptime in Renode's virtual time. A run lasts 10.6 virtual s.

## 2. Topology

| Node | Role | Firmware | UARTs |
|---|---|---|---|
| n0 | Flight computer | participant | USART3 = `halobus`, USART1 = `halolink`, USART2 = console |
| n1 | Bus controller, ground segment and test bench | trusted | USART3 = `halobus`, USART1 = `halolink`, USART2 = evidence log |

Two hubs keep the 10 ms bus traffic apart from the large science and command frames:
`halobus` carries frame syncs and housekeeping only; `halolink` carries science blocks,
ground commands and their replies. Both on `stm32f4_discovery-kit.repl`, Zephyr 4.4.1,
`stm32f4_disco`, quantum 100 us, serial execution. USART1 needs an overlay on `stm32f4_disco`
(pins PB6/PB7, as in the VoltChain chain spike); the trusted side ships it.

```mermaid
flowchart LR
    FC["n0 flight computer (participant firmware)<br/>USART3 halobus, USART1 halolink, USART2 console"]
    BC["n1 bus controller (trusted)<br/>plan, SYNC, validator evidence<br/>USART3 halobus, USART1 halolink, USART2 evidence log"]
    BUS(("halobus hub<br/>SYNC 0x01 / HK 0x81 every 10 ms"))
    LINK(("halolink hub<br/>SCI 0x10 / SCI_OUT 0x90<br/>CMD 0x20 / ACK 0xA0<br/>LOG 0xB0 / TRACE 0xB1"))
    FC -->|"HK, SCI_OUT, ACK, LOG, TRACE"| BUS
    BC -->|"SYNC"| BUS
    BC -->|"SCI, CMD, DUMP_LOG/TRACE"| LINK
    FC -->|"HK, SCI_OUT, ACK, LOG, TRACE"| LINK
    BUS --> FC
    BUS --> BC
    LINK --> FC
    LINK --> BC
    BC --> EV["bc-evidence.log<br/>(graded)"]
    FC --> CON["fc-console.log<br/>(not graded)"]
    EV --> VAL["trusted/tools/halo_check.py<br/>-> labkit results.json + report.html"]
```

### Roles and trust boundaries

| Role | Machine | Firmware / files | Trust boundary |
|---|---|---|---|
| Flight computer (FC) | `n0` | Participant `firmware/`; fixed contract is `include/halo.h` | Participant controls priorities, locks, threads, work queues and the coder; every graded fact comes from the BC log, never from the FC console or its trace ring |
| Bus controller (BC) | `n1` | Trusted `trusted/bc/`, `trusted/common/` | Harness-owned; sends the fixed per-level plan, measures HK latency, decodes SCI_OUT, validates ACKs, DUMP_LOG and TRACE, and writes the evidence log |
| Harness | host/container | `trusted/harness/run_eval.sh`, `lab_results.py`, `trusted/tools/gen_resc.py`, `halo_check.py` | Trusted, outside `/workspace/firmware`; builds the BC first, builds the FC as uid 65534, runs Renode serially, writes `/workspace/output/results.json` and `report.html` |
| Reference | not in participant image | `reference/firmware/` (same as `firmware/` with B1-B3 fixed) | Used for grading evidence, mutation matrix and measurements; never shipped in the participant image |
| Renode bench | two machines | `stm32f4_discovery-kit.repl`, `gen_resc.py` generated `halo.resc` | Quantum 100 us, `SetGlobalSerialExecution true`, fixed 2 kHz Zephyr tick (`CONFIG_TICKLESS_KERNEL=n`, `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000`), `sysbus.nvic Frequency 168000000` |

Platform facts checked in the base image (halo-facts, halo-facts2): Zephyr 4.4.1 has
`CONFIG_TRACING_USER` with `sys_trace_thread_switched_in_user`/`_out_user`,
`sys_trace_isr_enter_user`/`_exit_user` and `sys_trace_idle_user`
(`subsys/tracing/user/tracing_user.h`); the Renode platform has `usart1` at 0x40011000; its
CPU is `cpuType: "cortex-m4"` with no `PerformanceInMips` set (Renode's default) and the
SysTick runs at 72 MHz while Zephyr's `stm32f4_disco` assumes 168 MHz. hc-01 measures how
firmware time maps to virtual time and whether `CONFIG_FPU=y` works on this CPU model (soft
float otherwise); the CPU budgets in sections 4 and 8 are in firmware time and get scaled.

## 3. Protocol (the participant's datasheet, `include/halo.h`)

Every frame: `0xA5 | type | len_lo | len_hi | payload (len bytes) | crc16_hi | crc16_lo`,
CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over type..payload. Multi-byte payload fields
are little-endian. A receiver resynchronises on `0xA5` after a bad CRC or length.

halobus:

| Type | Dir | Payload | Notes |
|---|---|---|---|
| 0x01 SYNC | BC -> FC | `frame u16` | every 10 ms from t = 0.1 s, frame 1 first |
| 0x81 HK | FC -> BC | `frame u16, meteo_seq u16, meteo_t_ms u32, pressure_pa u32, temp_cdeg i16, meteo_chk u16, tlm_backlog u8, cmd_count u16, param_crc u16` | 21 bytes; answers the latest SYNC |

halolink:

| Type | Dir | Payload | Notes |
|---|---|---|---|
| 0x10 SCI | BC -> FC | `block u16, n u16, samples i16[n]` | n = 512 (1 KB of samples) |
| 0x90 SCI_OUT | FC -> BC | `block u16, n u16, nbits u32, coded bytes` | output of `halo_compress()` (section 3a) |
| 0x20 CMD | BC -> FC | `id u16, op u8, arg u32` | ops below |
| 0xA0 ACK | FC -> BC | `id u16, status u8, param_crc u16` | status 0 ok, 1 bad op, 2 bad arg |
| 0xB0 LOG | FC -> BC | `part u16, last u8, text...` | DUMP_LOG reply, parts of <= 200 bytes |
| 0xB1 TRACE | FC -> BC | `count u8, events (8 bytes each)` | TRACE reply |

Ops: `0 NOP`; `1 PARAM_SET` (arg = `index u8 << 24 | value u24`, index < 64; the FC stores the
value in its 64-entry parameter table and recomputes the CRC-16, which every ACK and HK
carries); `2 CAL` (arg = signed `int32` ground-pressure correction `c` in Pa; rebuild the
64-point calibration table `cal[i] = floor(5474.889 (216.65 / T)^34.1632 + 0.5) + c`,
`T = 216.65 + 0.001 (250 i)` K, for `i = 0..63`); `3 DUMP_LOG` (send the logbook);
`4 TRACE` (send the last 64 trace events). `param_crc` is the CRC-16/CCITT-FALSE over the
256 bytes of the parameter table followed by the 256 bytes of the calibration table (the 64
`uint32` entries of each table in order, each little-endian); the parameter table and the
calibration table are all zero at boot.

Meteo snapshot: `meteo_chk` is the CRC-16 of `meteo_seq, meteo_t_ms, pressure_pa, temp_cdeg`
(12 bytes, the HK layout) computed by the meteo task when it publishes; `meteo_t_ms` is the
firmware uptime at which the values were computed. The starter updates the published snapshot
in place, one field at a time, under `info_lock`; a housekeeping packet whose snapshot is read
while meteo is updating it (with the lock deleted) fails the check: the BC sees torn reads.

Trace event (8 bytes): `t_us u32, kind u8, thread u8, arg u16`; kinds 1 switch-in, 2
switch-out, 3 ISR enter, 4 ISR exit, 5 lock wait, 6 lock take, 7 lock give, 8 mark; thread ids
are the table in `include/halo.h`.

## 3a. Exact algorithms (`trusted/common`, C and a bit-identical Python mirror)

The BC regenerates, decodes and checks with these; the starter's `src/compress.c` and
`src/atmosphere.c` implement the same definitions (participants may rewrite them as long as the
output is identical, for the coder, or within tolerance, for the model). All integer arithmetic
is modulo 2^32 on `uint32_t` unless an `int32_t` is named.

Science samples, block `b` (0-based, as sent), `j` = 0..511:
- `tri(p)`: `q = p & 0xFFFF`; `q < 0x8000 ? 2q - 0x8000 : 0x17FFE - 2q` (int32, range -32768..32766).
- `state = 0x9E3779B9 ^ (b * 0x85EBCA6B)`, then `state = 1` if it is 0. Per sample, first
  `state ^= state << 13; state ^= state >> 17; state ^= state << 5` (xorshift32), then
  `noise = (int32)(state >> 27) - 16` (-16..15).
- `p1 = b * 1237 + j * (40 + 4 * (b % 7))`, `p2 = b * 4111 + j * (90 + 4 * (b % 5))`.
- `x[j] = (tri(p1) >> 3) + (tri(p2) >> 4) + noise` (arithmetic shifts; int16 range). The
  coder below brings a block to 39.8-43.3 % of raw (blocks 0..399, mean 41.3 %, run
  cz-hc-rv5).

Rice coder (`halo_compress`, the SCI_OUT payload after `block, n, nbits`):
- `d = x[j] - x[j-1]` (int32, `x[-1] = 0`), zigzag `u = (d << 1) ^ (d >> 31)` (u32, < 2^17).
- 8 groups of 64 samples. For each group choose `k` in 0..15 with the fewest bits, ties to
  the smaller `k`; cost of one `u` is `q + 1 + k` with `q = u >> k` when `q < 24`, else 41.
- Emit `k` in 4 bits, then per sample: if `q < 24`, `q` one bits, a zero bit, the low `k`
  bits of `u`; else 24 one bits and `u` in 17 bits. Bits MSB first into bytes, the last
  byte padded with zero bits; `nbits` counts the bits before padding.
- The BC accepts any `nbits`/bytes that decode to the original samples (a different `k`
  choice still decodes), so the bound that matters is the size check.

Flight profile and model (meteo; float in the FC, double in the BC):
- Altitude `h = 21000 + 6 t` m, `t` = firmware uptime in s. Layer 20-32 km of the standard
  atmosphere: `T = 216.65 + 0.001 (h - 20000)` K, `p = 5474.889 (216.65 / T)^34.1632` Pa.
- `pressure_pa = round(p)`, `temp_cdeg = round((T - 273.15) * 100)`. The BC checks
  `|pressure_pa - p(meteo_t_ms)| <= 2` Pa and `|temp_cdeg - T| <= 2` cdeg.
- CAL rebuilds the 64-point table `cal[i] = floor(p_i + 0.5) + c` with the correction `c`
  (signed Pa), `p_i = 5474.889 (216.65 / T_i)^34.1632` at `T_i = 216.65 + 0.001 (250 i)` K
  (`h = 20000 + 250 i` m; the formula is also in `include/halo.h`). The starter builds the
  table in a staging buffer and installs it by swapping the active buffer under `info_lock`,
  so an ACK read in the link ISR never sees a half-written table; the reference builds it
  outside the lock and installs it in a short critical section. The table is all zero before
  the first CAL and `param_crc` covers it after the 256 parameter bytes. The BC accepts either
  the old or the new table on a CAL's ACK and for 250 ms after it; every HK more than 250 ms
  after a CAL's ACK must carry the table with the new correction.

Parameters: 64 `uint32` entries, all zero at boot; PARAM_SET sets entry `index` to `value24`.
`param_crc` is the CRC-16 over the 256-byte parameter table followed by the 256-byte
calibration table (little-endian entries). The starter computes `param_crc()` on demand on
every ACK (in the link ISR) and every HK (B3). It also has a 4 KB configuration image and
`params_persist()` (body unchanged since e99d821), but the CRC-32 result is stored in a
variable nothing reads and is dead in the build; nothing graded depends on it.

## 4. The flight software (starter, `firmware/`)

| Thread | Prio | Period / trigger | Work |
|---|---|---|---|
| `bus_sched` | 2 | SYNC (halobus RX) | take `info_lock`, copy the meteo snapshot, read counters, give, send HK |
| `uplink` (ISR in the starter) | ISR | halolink RX | parse CMD, execute it, send ACK |
| `telemetry` | 8 | SCI | `halo_compress()` the block (about 8-12 ms of CPU), send SCI_OUT |
| `meteo` | 10 | every 100 ms; CAL | standard-atmosphere model from the flight profile (float), publish the snapshot under `info_lock`; CAL rebuilds the 64-point calibration table with the command's ground-pressure correction (about 13 ms of CPU: the table is built from the double reference model and verified by recomputing every point and cross-checking the flight-profile model) and installs it for `param_crc` |
| `logbook` | 12 | DUMP_LOG | format and send the last 512 log entries (about 120 ms) |

Files: `src/main.c` (thread table, priorities), `src/bus_sched.c`, `src/uplink.c`,
`src/telemetry.c`, `src/compress.c` (adaptive Rice coder, visible and editable: the BC checks
its output by decoding it), `src/meteo.c`, `src/atmosphere.c`, `src/infobus.c` (snapshot and
`info_lock`), `src/logbook.c` (`log_lock`, `logbook_add`, `logbook_flush`), `src/params.c`,
`src/trace.c` (Zephyr `CONFIG_TRACING_USER` hooks into a 1024-event RAM ring, plus
`trace_mark()`), `src/frame.c` (framing, CRC-16), `include/halo.h`.

The three bugs (all in participant code, none commented):

- B1, priority inversion with a long critical section. `info_lock` is a `k_sem` (no priority
  inheritance) and `meteo` holds it for the whole calibration (CAL: about 13 ms of CPU, 22-31 ms while telemetry runs) and while it
  updates the published snapshot in place, field by field, with the calibration and the model
  computation in between. When a science block makes `telemetry` (prio 8) ready while `meteo`
  (prio 10) holds the lock, `telemetry` runs for up to 12 ms and `bus_sched` (prio 2) waits
  for all of it. Replacing the semaphore
  with a `k_mutex` is not enough: `meteo` then inherits prio 2 and still holds the lock for
  the calibration, so the HK of that frame is late. The fix is inheritance (or no shared lock at all)
  plus a short critical section: compute outside, publish a copy under the lock, or double
  buffer with a sequence counter.
- B2, lock-order deadlock. `logbook_flush()` takes `log_lock` and, per entry, calls
  `infobus_seq()`, which takes `info_lock`. `meteo` takes `info_lock` and calls
  `logbook_add()` (takes `log_lock`) before giving it back. A DUMP_LOG flush lasts about 120 ms,
  longer than the 100 ms meteo period, so every DUMP_LOG deadlocks the two threads, and then
  `bus_sched` blocks on `info_lock` forever: three missed HK, safe mode.
- B3, an interrupt handler that does the work. The halolink RX ISR parses and executes
  commands: `execute_cmd()` runs in the ISR (TRACE builds and queues a 64-event reply there),
  and every ACK calls `params_crc()`, which recomputes the 512-byte CRC-16 over the parameter
  and calibration tables on demand in the ISR. `params_persist()`'s 4 KB image CRC-32 is dead
  (its result is never read). Calling a mutex from the ISR is also not legal in stock Zephyr:
  Zephyr 4.4.1 `kernel/mutex.c` asserts `__ASSERT(!arch_is_in_isr(), "mutexes cannot be used
  inside ISRs");` in `z_impl_k_mutex_lock()`/`z_impl_k_mutex_unlock()`, and
  `doc/kernel/services/synchronization/mutexes.rst` says "Mutex objects are *not* designed for
  use by ISRs." The starter's `execute_cmd()` calls `logbook_add_cmd()` -> `logbook_put()` ->
  `k_mutex_lock(&log_lock, K_FOREVER)` inside `halolink_isr()`, which works here only by
  accident (uncontended lock); it belongs to B3 and is fixed by moving command execution to
  the uplink thread. With the mutex/short-section fix alone, the command script at
  6.5 s (blocks of 16 commands) makes HK late at every phase (model:
  `trusted/tests/test_b3_model.c`). Fix: the ISR queues the
  bytes or frames (`k_msgq`, ring buffer) and an `uplink` thread below `bus_sched` executes
  them; ACKs may take up to 50 ms.

Level 1 (course lab) has B1 and B3 in the plan: three CAL and the command script; the starter
fails `hk-deadline` and `hk-latency` (`hc12-starter-l1`). Level 2 (hackathon) adds DUMP_LOG
(B2), a fourth CAL, six TRACE requests over the 7.5 s frame and three single commands, two of
which must be refused (`hc12-starter-l2`).

## 5. The flight plan (trusted, BC schedule, `trusted/bc/src/plan.c`)

| Window | Event |
|---|---|
| 0.0 s | FC boots; BC sends SYNC from 0.1 s |
| 0.5-2.0 s | nominal: SYNC, meteo, 1 SCI every 200 ms |
| 2.0-6.0 s | science pass: 1 SCI every 20 ms (200 blocks, telemetry at 40-60 % CPU) |
| 3.0, 3.5, 4.0 s | CAL (B1 window) |
| 6.5-6.59 s | command script, ids 1-160: 10 blocks of 16 back-to-back NOP, one block every 9.0 ms (last block at 6.581 s) |
| 7.0 s | DUMP_LOG (level 2 only) |
| 7.5 s | ids 161-166: six TRACE requests, one every 1.4 ms from 7.4995 s (level 2 only) |
| 7.80, 7.85, 7.90 s | id 167 PARAM_SET index 63 (status 0); id 168 PARAM_SET index 64 (status 2, bad argument); id 169 op 5 (status 1, bad op) (level 2 only) |
| 8.0-9.0 s | science pass 2 with a CAL at 8.5 s and a DUMP_LOG at 8.6 s (level 2) |
| 9.5 s | TRACE |
| 10.0 s | end |

The command script stands for a ground station that uploads a list of commands: it sends a
block of 16 back to back, without waiting for ACKs, and the next block 9.0 ms later. The bench
fills it with NOPs so that nothing but the command path is loaded. The step of 9.0 ms against
the SYNC period of 10 ms puts the 10 blocks at 10 different places in the period, so at every
phase some block arrives within 1 ms before a SYNC. A firmware that defers commands to a thread
needs a queue of 16 and finishes each block in under 8 ms, whether or not it caches the
parameter CRC (`trusted/tests/test_b3_model.c` computes both sides).

The plan is fixed per level; only the phase below changes from run to run. The science samples
come from the generator of section 3a (two triangle waves plus noise, about 41 % of raw after
the shipped coder).

### Timing requirements and clocks

| Quantity | Value | Source / note |
|---|---|---|
| Virtual run length | 10.6 s | `run_eval.sh` `VIRT_S=10.6`; script line `00:00:10.600000`; the plan ends at 10.01 s of the BC's clock |
| Pace marks and reset | 10 slices; instructions of n0; macro `reset` | `gen_resc.py`, for `run_eval.sh` and `run_bc.sh`; labkit 1.16.0. No busy limit: the reference is awake half of the time in the science pass (INSTRUCTOR.md section 5) |
| Renode global quantum | 100 us (`0.0001` s) | `gen_resc.py --quantum 0.0001`; serial execution |
| Firmware clock | fixed 2 kHz tick, `CONFIG_TICKLESS_KERNEL=n`, `CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000` | both FC and BC `prj.conf`; avoids cross-machine drift in Renode (sleeps round to 500 us) |
| SYNC period | every 10 ms from t = 0.1 s, frame 1 first | `trusted/bc/src/plan.c`; BC sends SYNC on `halobus` |
| HK answer | each SYNC gets one HK; measured deadline 2.0 ms | check `hk-deadline`, frames 50-990 |
| HK latency limits | p99 <= 1.4 ms, max <= 1.8 ms | check `hk-latency` |
| Meteo period | every 100 ms; CAL requested at 3.0, 3.5, 4.0 s and (level 2) 8.5 s | `firmware/src/meteo.c`, plan |
| Science block | one SCI at 2.0-6.0 s every 20 ms (200 blocks), one every 200 ms during nominal, pass 2 from 8.0 s; default `HALO_SCI_N=512` samples | `trusted/bc/src/sci_n.h`, `plan.c` |
| Science reply | coded payload <= 62 % of raw, within 300 ms of its SCI | check `science` |
| Commands | 164 at level 1 (script 160, CAL 3, TRACE 1); 176 at level 2 (script 160, CAL 4, DUMP_LOG 2, TRACE 7, PARAM_SET 2, unknown op 1) | `trusted/bc/src/plan.c` |
| ACK limit | once per CMD, in order, within 50 ms | check `uplink` |
| DUMP_LOG | level 2 at 7.0 s and 8.6 s; all parts with `last` flag within 1.0 s | check `dump-log` |
| TRACE | request at 9.5 s; reply 64 recent events, monotonic, known kinds/thread ids, paired ISR | check `trace` |
| Boot | first HK by 0.5 s | check `boot` |
| Safe mode | BC never sees 3 missed HK in a row | check `no-safe-mode` |

Every graded deadline is measured on the BC's clock alone (`HALO_EV` lines on `n1` USART2).
The two clocks are not the same: on the runs on disk the FC's uptime falls up to about 110 ms
behind the BC's over a run, more under load, and in one run it was 50 ms ahead. Only
`meteo-fresh` and `trace` compare the two, with 100 ms of allowance. The Renode bench sets the NVIC to
168 MHz to match Zephyr's `stm32f4_disco` assumption (the stock platform runs SysTick at
72 MHz).

Trusted phase knob: the run environment variable `HALO_PHASE_US` (0..9999, default 0)
shifts every uplink command of the BC plan (CAL, the command script, DUMP_LOG and TRACE) that
many microseconds later relative to the SYNC grid; it is stimulus only, never read by a
check. `docker/scripts/entrypoint.sh` draws a run seed `HALO_SEED` when unset and, unless
`HALO_PHASE_US` is set by hand, sets `HALO_PHASE_US = HALO_SEED % 10000`; it prints the first
log line `HALO_SEED=<seed> HALO_PHASE_US=<us> (phase from <source>; replay with
HALO_SEED=<seed> or HALO_PHASE_US=<us>)` and exports both. The image holds the bus controller ready
built; `trusted/tools/set_phase.py` writes the phase into a word in flash of the run's copy. A hand-set `HALO_PHASE_US` (or
`HALO_SEED`) overrides the draw. The values are stored in `results.json` under
`run.halo_seed` and `run.halo_phase_us`; 0 is the unchanged timeline. Replay a run with the
same `HALO_SEED=<seed>` (same drawn phase) or directly with its `HALO_PHASE_US=<us>`; the
validator (`python3 trusted/tools/halo_check.py --level <n>`) and `python3 -m labkit.report`
reproduce the same result from the same seed/phase.

### Fault schedule (starter bugs and where they show)

| Fault | Where in starter | Plan window where it shows | Level 2 / level 1 check impact |
|---|---|---|---|
| B1 priority inversion with long critical section | `firmware/src/meteo.c` `meteo_update()` takes `info_lock` (a plain `k_sem`, no priority inheritance) and holds it through `meteo_calibrate()` and the field-by-field snapshot publish; `telemetry` (prio 8) preempts `meteo` (prio 10) while `bus_sched` (prio 2) waits | CAL at 3.0, 3.5, 4.0 s and the surrounding science pass; late HK 10-23 ms | `hk-deadline`, `hk-latency` |
| B2 lock-order deadlock | `logbook_flush()` holds `log_lock` and calls `infobus_publish_seq()` (takes `info_lock`); `meteo` holds `info_lock` and calls `logbook_add_*()` (takes `log_lock`); a flush takes about 120 ms vs 100 ms meteo period | DUMP_LOG at 7.0 s (and 8.6 s, level 2); HK stops from frame 697 | level 2 only: `dump-log`, `no-safe-mode`, and `uplink` (the CAL at 8.5 s is never installed, so the ACK at 9.5 s carries an old `param_crc`) |
| B3 work in the halolink RX ISR | `halolink_isr()` parses and executes commands; `uplink_send_ack()` calls `params_crc()`, which recomputes the 512-byte CRC-16 on demand in the ISR, and TRACE builds and queues its 64-event reply in the ISR | the 6.5 s command script; the model gives at least 2 late HK frames and a worst HK of 3.4 ms or more at every phase from 0 to 9999 us | `hk-deadline`, `hk-latency` on both levels |

The three incident extracts in `ide/problem/incidents/` are the BC evidence windows from
the level 2 starter run `hc02c-starter-l2`: `b1-cal.txt` (first late HK at frame 302 in
the CAL at 3.0 s), `b2-dump.txt` (DUMP_LOG request at 7.0 s and the missed HKs from frame
697) and `b3-uplink.txt` (late HKs from frame 600). They were recorded with an earlier plan
whose command script started at 6.0 s; the statement says so.

## 6. What the participant builds

They fix the flight software so the plan passes, without weakening what the BC checks. They
may change anything under `firmware/`: priorities, locks, threads, work queues, the coder.
They read `ide/problem/incidents/` first: three incident reports from HALO-6, each with the
BC's latency log around the failure and the FC's trace excerpt (generated by running the
starter, see section 10). The report of every run includes the same views for their own
firmware, so they can see the bug move or disappear.

Recommended (ungraded): `firmware/RCA.md`, one paragraph per incident. The persona rounds
ask for it and score it in the feedback analysis.

## 7. Checks (labkit ids; evidence from the BC log only)

| Id | Weight | Pass condition | Threshold and why |
|---|---|---|---|
| build | gate | the firmware compiles | Any build failure blocks every other check (labkit gate); report.html still shows the compiler errors |
| run-completes | 1 | Renode reaches the end of its script and the BC logs its `end` line, within 290 s of processor time, 1100 MiB of memory and 64 MiB of log | a log that stops early contains nothing bad, so no other check is judged on it; who ended the run is decided by `labkit.completion` ([run_end.py](../trusted/tools/run_end.py)), budget in INSTRUCTOR.md section 5 |
| boot | 2 | first HK by 0.5 s | 0.5 s = FC boot and first SYNC at 0.1 s with margin; catches a firmware that never starts or never answers the bus |
| hk-deadline | 25 | every SYNC from frame 50 to the last (990) gets exactly one HK, within 2.0 ms; no HK for a frame not sent | 2.0 ms is the mission's hard housekeeping deadline; frames before 50 cover boot; three misses trigger safe mode |
| hk-latency | 10 | p99 HK latency <= 1.4 ms, max <= 1.8 ms | p99 is 70 % of the 2.0 ms deadline: a correct design that computes `param_crc` on demand has a p99 of up to 1.01 ms, and the old limit of 1.0 ms failed it; max 1.8 ms catches a rare long stall (lock hold, ISR work) before it becomes a miss |
| hk-consistent | 10 | `meteo_chk` valid in every HK | CRC-16 over the snapshot fields; the starter updates the published snapshot in place, so an HK read while that update is in progress (no lock) mixes fields from two cycles and fails this check |
| meteo-fresh | 8 | `meteo_t_ms` from 350 ms before to 100 ms after the SYNC, values within 2 Pa and 2 cdeg of the BC's model at that time | 2.5 meteo periods plus 100 ms for the offset between the two clocks; the values need 0.5 Pa and 0.5 cdeg of rounding, and 2 Pa is half a second of flight (the old 0.5 % was 5 s) |
| science | 15 | all blocks returned once, decode to the original samples, coded size <= 62 % of raw, each within 300 ms of its SCI | 62 % bound rejects raw forwarding (raw is 100 %; Rice coder gives about 41 %); 300 ms is the pass science budget; decoding verifies the coder output without trusting the FC |
| uplink | 10 | every CMD acked once, in order, within 50 ms; every ACK's and HK's `param_crc` matches the BC's parameter and calibration tables after the commands acked so far (old or new calibration table for 250 ms after a CAL's ACK, the new one after that); status 1 for op 5 and 2 for index 64; HK `cmd_count` between the commands acked before the SYNC and those sent before the HK arrived | 50 ms allows deferred execution below bus_sched; param_crc on both ACK and HK makes ACKing before executing or publishing a new table order observable, and the 250 ms CAL grace covers the next 100 ms meteo tick plus in-between HKs; failure names the frame and CAL correction |
| dump-log | 8 | each DUMP_LOG returns all parts, last flag set, within 1.0 s, with the record of every command acked 50 ms before it, in order, and HK continues (level 2) | 1.0 s is the ground-station retry timeout for the 5-part log reply; "HK continues" catches a deadlock while the flush sleeps |
| no-safe-mode | 10 | the BC never saw 3 missed HK in a row | three consecutive missed HKs power-cycle the FC in the story; this is the flight-level safety consequence, distinct from per-frame deadline |
| trace | 2 | each TRACE reply has 64 events, monotonic timestamps, the newest at most 250 ms old, known kinds and thread ids, ISR enter/exit paired | the fixed-size trace ring must be readable and well-formed; low weight because it is a diagnostic aid, not a flight-control function |

Each check's details list failures by plan window ("science pass, CAL at 3.0 s: frames
301-303 late by 4.1, 2.2, 0.3 ms"). Report extras (no weight): HK latency over time with the
plan windows shaded; per-window p50/p99/max; telemetry latency; the FC's own trace (marked as
reported by the participant firmware, not trusted) as a per-thread timeline around the
first late frame.

## 8. Expected numbers (to be confirmed by the reference task)

Starter, level 2: the first CAL is late by 22.7 ms and the missed wake-up shifts every later
HK by 10.6 ms (`hc12-starter-l2`; `hk-latency` p99 14.8 ms, max 24.7 ms) until the DUMP_LOG at
7.0 s stops HK; safe mode at 7.0 s. Starter level 1: first late frame 302 by 22.7 ms,
`hk-latency` p99 13.1 ms, max 24.7 ms (`hc12-starter-l1`). `k_mutex` only: one
late frame per CAL, the rest unchanged. Reference: HK p99 0.6 ms, max 0.9 ms, zero misses,
both levels (`hc12-ref-l1`, `hc12-ref-l2`). Wall time under 60 s for 10 virtual s (two machines, the BC sleeps between
events, the FC idles in WFI). The BC must never spin (see the contract: a spinning STM32F4
costs about 25 wall s per virtual s). The starter's CPU work (Rice coder, calibration, CRC)
is plain computation, which Renode runs fast; problem.md tells participants that
`k_busy_wait` slows the bench down and that the simulation has a processor budget.

## 9. Trust and anti-cheat

- Only n0 runs participant code. Every graded fact comes from the BC's USART2 log.
- Deleting the lock from the starter fails `hk-consistent` (meteo writes the published
  snapshot in place, field by field). Sending a cached HK without waiting for SYNC fails
  because HK must echo the SYNC frame number.
- Sending raw samples fails the 62 % size bound; skipping blocks fails `science`.
- ACKing before executing fails `uplink`: the ACK carries the parameter CRC after execution.
- Raising `meteo` above `bus_sched` fails `hk-deadline` (the calibration at top priority); making
  `telemetry` cooperative fails it too (12 ms without preemption).
- The trace check asks for a well-formed, recent reply; it cannot trust the content.
- What each check can and cannot prove, and who can write its evidence, is in
  `docs/INSTRUCTOR.md`.

Instructor note: deleting the six `info_lock` take/give lines from the starter fails
`hk-consistent` (torn snapshot) at level 2 and, with the starter's on-demand `param_crc`, also
`hk-deadline` and `hk-latency` (`hc12-matrix` row `starter_no_lock`: `hk-deadline hk-latency
hk-consistent`). The mutant `no_lock` (the reference with the lock taken out around
its publish) passes (`hc12-matrix` row `no_lock`: none). The struct copy compiles to one
load-multiple and one store-multiple instruction (`hc08-objdump2`, `hc08-objdump3`), and Renode
takes interrupts only between instructions, so on this bench no run can tell it from the
reference. A real Cortex-M4 can take an interrupt inside such an instruction, and a different
compiler or struct can split the copy, so the lock is needed on the flight hardware. A human
grader should ask for it.

The calibration table has an observable effect: CAL carries a ground-pressure correction, the
table is part of `param_crc`, and deleting the calibration call no longer passes. Measured in
`hc12-matrix` (the three reference calibration rows unchanged from hc11; `starter_no_cal`
gains `hk-latency` from the restored ISR work): `starter_no_cal` (starter with only the
`meteo_calibrate` call removed) fails `hk-deadline hk-latency uplink dump-log no-safe-mode`,
`cal_no_correction` (reference building the table without the correction) fails
`uplink`, `cal_not_in_crc` (reference with the CRC over the parameters only) fails `uplink`,
and `cal_late` (reference calibration deferred by five meteo periods; two since 2026-12-25) fails `uplink` on the
250 ms rule. `hc12-nocal-l1` fails `hk-deadline hk-latency uplink`: its `uplink` detail names
`HK 317: param_crc 0x1634, expected 0xD6F2 after CAL id 13 (correction -39 Pa)` and
`hk-deadline` has frame 941 late by 2.0 ms; `hc12-nocal-l2` fails `hk-deadline hk-latency
uplink dump-log no-safe-mode`, with the detail naming `expected 0x7506 after CAL id 129
(correction -145 Pa)` and missing HK from frame 697. In `hc12-pmin-l2` the starter with the
mutex/short-section fix (`persona_min.patch`) fails `hk-deadline hk-latency` (`late frames 741
by 6.8 ms, 941 by 2.0 ms`; `hk-latency: FAIL n=990 p99=1.0 ms max=6.8 ms`) because the
on-demand 512-byte `param_crc()` and TRACE still run in the link ISR. The starter now fails
`hk-deadline` and `hk-latency` at both levels plus `uplink`, `dump-log` and `no-safe-mode` at level 2
(`hc12-starter-l1`, `hc12-starter-l2`); `raw_science` failed `hk-deadline science uplink`
in `hc12-matrix`. The present predictions are in `trusted/mutations/EXPECTED`.

## 10. Implementation tasks (DeepSeek)

| Task | Content | Acceptance |
|---|---|---|
| hc-01 | Trusted side: `trusted/common` (frame, CRC-16, Rice decoder in C and a bit-identical Python mirror, atmosphere model in C and Python), the BC firmware (plan, SYNC timer, evidence log format), `gen_resc.py`, the validator (labkit checks of section 7 from the BC log), report extras; a scripted fake FC for the BC's own tests | native C tests, pytest, BC + fake FC run on the cluster: every check computed, deterministic over two runs |
| hc-02 | Starter flight software with B1-B3 (levels via a Kconfig option set by the image build arg), the reference fix (kept out of the image), mutation matrix (starter, k_mutex only, no lock, ISR fixed only, deadlock fixed only, meteo above bus_sched, raw science, ACK first), incident extraction script (runs the starter and cuts the three windows into `ide/problem/incidents/`) | each mutation fails the expected checks and only those; reference passes at both levels |
| hc-03 | problem.md, hints ladder (8), Dockerfile (both tags), measurements (wall time, CPU, memory, latency distributions) | contract section 5 evidence |
| hc-04 | Persona round | results + ledger |
