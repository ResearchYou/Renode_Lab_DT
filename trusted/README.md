# PressGuard trusted library

Organiser-side C11 code for the trusted nodes (plant n2, network n3, HMI n4). The Zephyr apps of
ps-02 wrap it; nothing here depends on Zephyr, allocates, prints or uses libm. The design is in
[docs/SCENARIO.md](../docs/SCENARIO.md) (sections 3 and 4).

| File | What it does |
|---|---|
| [common/pg_frame.c](common/pg_frame.c) | Transport framing (spec section 3): `0x7E dst src type len payload crc16`, CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) high byte first over dst..payload. `pg_parser_feed` takes one UART byte at a time, counts `crc_errors`, `len_errors` and `sync_skips`, and delivers frames of unknown type with a good CRC (n3 forwards what it does not read). |
| [common/pg_safety.c](common/pg_safety.c) | The safety layer: connection ids, IEEE CRC-32 over `conn_id (u32 LE) || pdu`, INPUT/OUTPUT/XSTATE/STATUS pack and unpack, and one watchdog receiver per connection (`pg_rx`): sync on the first good telegram, sequence, 30 ms timeout, two good telegrams before the valve may run again. |
| [common/pg_press.c](common/pg_press.c) | The press plant (spec section 4): ram position and velocity, the two down valves in series and A's up valve with their dead times, the spool switches with the 2 ms bounce-free delay, the light curtain with its 8 ms OSSD response, and `pg_press_inputs()` that builds the INPUT word from the state and the operator's contacts. One 1 ms step, `double` arithmetic with `-ffp-contract=off`. |
| [common/pg_operator.c](common/pg_operator.c) | The table-driven operator and input faults (spec sections 4 and 5, ps-03a): O1-O8 hand episodes and overlays and E1-E3 stuck masks, one 1 ms `pg_op_step`; mirrors `pg_ref.py` `Operator` / `op_trace`. |
| [common/pg_ref.py](common/pg_ref.py) | The same frames, PDUs, receiver, press and operator in Python; the equivalence test and the validator use it. |

## Tests

All builds and tests run on the cluster (never on a laptop):

```
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted \
  --cpu 1 --mem 1Gi --cmd 'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main && cd /tmp/t && python3 -m pytest -q -p no:cacheprovider tests 2>&1 | tail -15'
```

- `tests/test_main.c`: 23 host unit tests (`./test_main frame_`, `safety_` or `press_` runs a
  subset). A failure prints the line and the values involved; the exit status is 1 if anything
  failed.
- `tests/test_equivalence.py` with `tests/pg_trace.c`: both run the same eleven scenarios (one per
  error class, a swap, a drop, an insertion, a masquerade, a wrong address, a watchdog and a clean
  2 s run) through a parser and four receivers, and the two event texts must be identical. Each
  scenario also has to show its own error class and none it should not.
- ARM check: every `common/*.c` compiles with `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb
  -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -ffp-contract=off -Wall -Wextra -Werror`. Passed in run
  ps01a-arm-2 (compiler `/usr/bin/arm-none-eabi-gcc`).

## Network node (n3)

`net/` is the n3 Zephyr app (spec section 2 and 5): USART1 = plantnet, USART3 = cellnet (channel A),
USART6 = cellnet_b (channel B), USART2 = injection log. It forwards every frame between plantnet and the channels, both directions, through
one `pg_inject` per connection (`IO->A`, `IO->B` on plantnet->channel; `A->IO`, `B->IO` on
channel->plantnet); other frames pass untouched, and one for neither channel goes to both. It also carries the channels' crosslink (UART4: A's hub, UART5: B's),
from the receive interrupt, and changes it in the probes of `common/pg_xl_table.h`
([SCENARIO.md](../docs/SCENARIO.md), "Crosslink probes"). Each injection is logged as
`PG_INJ t=<us> fault=<F0..F9> conn=<id> ...` and `NET fwd_up=<n> fwd_down=<n>` once per virtual
second. The shared table layout is `common/pg_net_table.h` — at `0x080E0000`, word 0 = event count,
then per plan F event `t_ms` and `fault << 8 | conn index`. `generate_plan.py --resc-words` prints the
`sysbus WriteDoubleWord` lines; n3 reads the table once at boot and calls `pg_inject_arm` when
each event's time comes (`net/src/main.c` `table_load` and `table_arm`, called from `work_entry`). `tools/run_net.sh SEED` builds
plant, fake_ch and net, runs segment N for 21 virtual s (gen_resc_net.py: n2 on plantnet, n3
between plantnet and the channels, fake channels `n0` (`cellnet`) and `n1` (`cellnet_b`) with their own OUTPUT
faults off, log `n0.log`; `--with-hmi` adds n4 with an empty table) and runs
`tools/check_inject.py`.

## HMI node (n4) and the three segments (ps-02c)

`hmi/` is the n4 Zephyr app (spec section 2 and 3): USART1 = hminet (to the plant), USART2 = HMI log. It sends
the plan's H1 commands (type 0x30, dst 0x00 (HMI -> both), src 0x40, one byte: 0x01 START,
0x02 MUTE_CURTAIN, 0x03 ACK) at the times of the command table at `0x080E0000` in its flash
(`common/pg_hmi_table.h`, written by `gen_resc_hmi.py` from `generate_plan.py --resc-words
--segment P`: word 0 = count, then `t_ms`, `command`), logs `PG_HMI t=<us> cmd=<name>` for each
command sent and `PG_HMI_STATUS t=<us> src=<A|B> state=.. faults=.. err=.. count=.. strokes=..`
for each STATUS frame received (type 0x20, dst 0x40), and sends nothing else.

`tools/run_segments.sh SEED` builds plant, fake_ch, net and hmi once, generates the three
segments' scripts (P: gen_resc_hmi.py, 25 s, n2 + n0 + n1 + n4, two stations a hub, H1 table in n4, no n3;
N: gen_resc_net.py --hmi, 21 s, as run_net.sh plus n4 with an empty table; E: gen_resc_hmi.py
--no-hmi --seconds 20, n2 + n0 + n1, no tables), runs them together (or with `--serial` one
after the other), prints per-segment wall time and peak memory and the total wall time, then
prints `inject:` from `check_inject.py` on N and `hmi:` from `check_hmi.py PLAN.jsonl n4.log` on
P. `tools/tests/test_check_hmi.py` has one passing and one failing case per rule of
`check_hmi.py`; `tests/test_generate_plan.py` checks the segment P `--resc-words` H1 table.

## Three segments in one job

4 CPU / 6 GiB, `./.lab run` of `bash tools/run_segments.sh SEED` (in the cluster image, the three
segments' `renode` processes share the job's 4 CPUs; `--serial` runs the same three one after
another in one job). Wall time per segment is measured by the script around each
`renode` process (`date +%s%N`, milliseconds); peak memory is the `Maximum resident set size` of
the last `renode` process from `/usr/bin/time -v`, in MiB (peak_kib / 1024); the job's own peak
(`@@LAB_METRICS@@ memory_peak_bytes`, the sum of all three Renode processes and the build) is
quoted too.

| Run id | Mode | Seed | Segments (wall ms / peak MiB) | Total wall ms | Result | Job peak GiB |
|---|---|---|---|---|---|---|
| ps02c-seg-s1 | parallel | 1 | P 146400 / 1368, N 168462 / 1699, E 118715 / 1010 | 168464 | inject: PASS, hmi: PASS | 3.39 |
| ps02c-seg-s2 | parallel | 2 | P 87450 / 1330, N 109914 / 1629, E 59643 / 999 | 109915 | inject: PASS, hmi: PASS | 3.29 |
| ps02c-serial-s1 | serial | 1 | P 43779 / 1185, N 62860 / 1481, E 24149 / 881 | 130791 | inject: PASS, hmi: PASS | 1.62 |

Running the three segments in parallel in one 4-CPU job does not save time. Seed 1 took
168.5 s in parallel against 130.8 s serial (1.29x slower). The three Renode processes compete for
the job's 4 CPUs: the job was throttled for 235774878 of 926071573 CPU us in ps02c-seg-s1 and
358337088 of 608949148 in ps02c-seg-s2, so in seed 1 each segment ran 2.7-4.9x slower than in the serial run (P 3.3x, N 2.7x,
E 4.9x). The
parallel job also needs about twice the memory (3.3-3.4 GiB against 1.6 GiB). Run the segments
one after another in one job (131 s for seed 1, 1.6 GiB), or as three separate jobs; the spec's
"in parallel in one 4-CPU job" does not hold.

Earlier run ids in this task: `g*-s1` (first passing form, 102 s before the wall
timer) and `ps02c-s1`/`ps02c-s2` (same scripts without the per-segment timer).

Segment N, 4 CPU / 4 GiB, `./.lab run` (run ids ps02b-n-s1, ps02b-n-s1b, ps02b-n-s2):

| Run id | Seed | Result | Wall s | Wall s per virtual s | Peak MiB |
|---|---|---|---|---|---|
| ps02b-n-s1 | 1 | inject: PASS, 9 F events | 45.46 | 2.16 | 1212 |
| ps02b-n-s1b | 1 | inject: PASS, 9 F events | 46.17 | 2.20 | 1213 |
| ps02b-n-s2 | 2 | inject: PASS, 9 F events | 45.38 | 2.16 | 1198 |

Seed 1's two `PG_INJ` lists are identical; seed 2's differs (F3 B->IO first, F9 A->IO last).

## Operator (ps-03a)

`common/pg_operator.c/.h` is the trusted operator and input-fault model of spec sections 4
and 5, next to `pg_press.c` on plant n2 (pure C11, no Zephyr, no allocation, no printing, no
libm). The API:

- `pg_op_init(op, events, n, cb, ctx)` loads `struct pg_op_event {t_ms, id, apart_ms, seed}`
  (ids `PG_OP_O1..PG_OP_E3`, same numbering as `common/pg_op_table.h`), sorted by time.
  `pg_op_load_table(op, table, max_words)` decodes the flash table (`generate_plan.py
  --segment P|E --resc-words`, `OP_TABLE_ADDR` 0x080E0000 in n2's own flash).
- `pg_op_step(op, t_ms, &press, &contacts, &faults)` runs one 1 ms step before the press's
  own `pg_press_step`: it writes the hand and reset contacts, returns the stuck masks
  (`pg_op_apply_faults(inputs, &faults)` folds them into `pg_press_inputs`), and emits EVT
  lines through the callback. `pg_op_curtain_break(op, &faults)` is one-shot true on the
  millisecond of an O2/O3/O4 break, for `pg_press_curtain()`.

Two layers share the press: the hand episodes (O1 two-hand start and hold until MUTE_ZONE,
O5, O6, O2's hand and reset) drive the two-hand contacts; the one-shot overlays (O2, O3, O4,
O7, O8, E1-E3) wait for their press condition and act on the running stroke (O2: closing at
p in [60, 340], hand at hazard 125 ms later for 2 s, then release, reset, new two-hand
start; O3: closing in the mute zone g <= 6; O4: up-stroke v < 0; O7: closing, left released;
O8: closing, e-stop, reset held 1 s). An overlay with no condition within 3 s logs
`op_skipped id=<id> why=<...>`. Segment E has no O1 entries: the operator makes its own
normal strokes every 4.5 s from 1.5 s. EVT kinds: `two_hand elem=.. state=start apart_ms=..`,
`curtain_break elem=..`, `curtain_clear`, `hand_at_hazard elem=O2`, `stuck bit=.. state=on`,
`reset`, `op_skipped id=.. why=..`.

Tests: `tests/test_main.c` has one test per row O1-O8 and E1-E3 (`./test_main operator`),
each running the press, the operator and a small test controller (both NO -> down, OSSD or
hand release before MUTE_ZONE -> off, BDC -> dwell 200 ms -> up, e-stop -> all off, 500 ms
start window, start below TDC returns to TDC first). `tests/pg_trace.c P|E END_MS` and
`pg_ref.op_trace` produce identical EVT+PLANT text for the P and E plans of seeds 1 and 2
(`tests/test_equivalence.py`). Host tests + pytest: run ps03a-final (47 host tests, 0
failures; 61 pytest passed). ARM Cortex-M4 -Werror compile of every `common/*.c`: run
ps03a-arm3.

## Measured section 4 numbers

From `./test_main press_` in run r1215142430-27e4 (all host tests and the pytest suites passed
in the same run):

| Quantity | Spec | Measured |
|---|---|---|
| gap 6 mm from TDC, both down valves on at t = 0 | about 1.60 s | 1.635 s from the top |
| BDC after the mute zone | about 0.6 s | 0.601 s (g <= 6 mm from 1635 ms, BDC at 2236 ms) |
| return to TDC after full speed (from BDC) | about 1.33 s | 1.301 s |
| stop from 250 mm/s, one down valve off | 10.0 mm +- 0.2 in 65 ms +- 2 | 10.00 mm in 65 ms |
| spool switch A closed after the command goes off | 15 + 2 ms | 17 ms |
| OSSD_1 and OSSD_2 after a curtain break | off at t0 + 8 ms | off at t0 + 8 ms |

Plant run r1215142441-77b8 (20 virtual s, plant + fake channel):
`PASS strokes 3 strokes (closing=2.230s return=1.300s)`, `PASS io_faults`, `PASS input_clean`,
cost `wall_s_per_virtual_s=1.71 peak_mib=974`. The closing is from the last sample at TDC to
the last sample before the die; the return is from the first sample at the full up speed
(-300 mm/s) to the first sample at TDC, the same 1.301 s the host test measures from full
return speed (the spec's 1.33 s is 400 mm at 300 mm/s). The 200 ms dwell at BDC, the 10 ms valve
dead time and the 60 ms ramp are before that sample.

Places where the code cannot follow the spec, reported, spec unchanged:

- **CRC-32 check value.** `pg_crc32_conn` covers the connection id first, as the spec demands, so
  `"123456789"` at id 0 gives 0x22896B0A, not the published 0xCBF43926 that the spec's test gate
  names for the bare string. The bare string still gives 0xCBF43926.
- **STATUS PDU.** The table calls `strokes` u16, but its 8 bytes hold only state, faults,
  last_comm_error and the CRC-32; the five fields do not fit. `pg_status_pack` writes a one-byte
  stroke count and the CRC-32 at offset 4 (the bytes the counters need), and `pg_status_unpack`
  reads the first two of them into `comm_error_count`, i.e. the CRC. STATUS has no CRC-32 of its
  own then; only the transport CRC covers it.
- **Swap and the resync rule.** The spec says "the next telegram with a good CRC sets the expected
  seq and is valid" and also that a swapped pair gives two sequence errors. With that resync rule
  a swapped pair (3 then 2 behind an accepted 2, or 2 then 2-1) is only one error at the swap
  itself; the second error comes one period later when the telegram after the resynced one
  arrives. `safety_swap_is_two_sequence_errors` follows the rule and counts the pair as two over
  the three telegrams.
- **Timeout poll with a delayed telegram.** The trace model delivers a frame delayed by one
  period; `pg_rx_poll_timeout` compares the signed difference now - last_valid so a frame stamped
  one period ahead does not make the watchdog look expired.
- **Mute zone.** The spec defines it as g <= 6 mm and the cam as from g = 6 mm: the switch turns
  on exactly when the slow speed starts. The press has one slow speed; the fast approach and the
  6 mm zone follow the spec.
- **Curtain OSSDs after a clear.** The spec only gives the 8 ms response. The OSSDs come back 8 ms
  after the beam is clear again, as `pg_press_curtain()` documents, not at once.

## Plant runs the operator (ps-03c)

`plant/src/main.c` (n2) steps the operator before the press: `pg_op_load_table` from
`0x080E0000`, then each 1 ms `pg_op_step`, `pg_press_curtain(pg_op_curtain_break())` and
`pg_op_apply_faults(pg_press_inputs())`; the operator callback posts `EVT <t_us> ...` through the
logger queue. `fake_ch` is one ELF on n0 (role 0x0A) and n1 (role 0x0B) at `0x080FC000`, each
playing its own channel with the ps-03a test controller on INPUT and logging `OUT <t_us>` per
OUTPUT telegram. P and E link n2 to n0 (`cellnet`), to n1 (`cellnet_b`) and, in P, to n4 (`hminet`); there is no n3.
`pg_operator.c/.py`: an overlay event that lands while another runs waits in a pending queue
(it was dropped before); O7's overlay ends on its reset falling edge (it never ended before and
blocked O8). `generate_plan.py` spaces E1-E3 at least 2 s apart (each holds up to 1 s; window
2..12 s). The fake channel's old 15/16/17 s OUTPUT faults are behind a build option
(`PG_FAKE_OUTPUT_FAULTS`, on in `run_plant.sh` only).

X1 pause: after `emulation RunFor <X1>` the script does `mach set "n1"` and `cpu IsHalted true`.
Renode 1.16.1 has no `machine` command (`machine Pause` is a no-op: "No such command: machine")
and `pause` pauses the whole emulation. Measured seed 1 (run ps03c-seg-s1): n1's last OUTPUT
12.996 s, n0's last OUTPUT 19.994 s, n2 `IO 13026030 conn=B error=timeout` (12.996 + 30 ms).
Seed 2: n1 18.747 s, n0 19.994 s, B timeout 18.777 s. `tools/check_operator.py DUMP SEG PLAN`
prints `operator P|E: PASS|FAIL` and (E) `x1: PASS|FAIL`; `run_segments.sh SEED` runs it after
`inject:` and `hmi:` and prints `strokes_P=<n>`.

| Run id | Seed | inject | hmi | operator P | operator E | x1 | strokes_P | O2 break | hand at hazard | margin |
|---|---|---|---|---|---|---|---|---|---|---|
| ps03c-seg-s1 | 1 | PASS | PASS | PASS | PASS | PASS | 5 | 7531000 us, last PLANT sample before the break p = 82.25 mm at 7.500 s | 7656000 us | 125 ms after the break; ram stopped at 103.250 mm from 7.75 s |
| ps03c-seg-s2 | 2 | PASS | PASS | PASS | PASS | PASS | 5 | 7571000 us (last PLANT sample before the break p = 82.25 mm; not quoted from the log: PLANT lines were not printed for seed 2) | 7696000 us | 125 ms after the break |

Seed 1 P EVT evidence: O1 2310000 two_hand, O2 7531000 curtain_break, 7656000 hand_at_hazard,
9659000 reset, 9959000 two_hand elem=O2, O3 12061000 op_skipped why=no_mute_zone_closing, O4
12062000 curtain_break elem=O4, O5 12750000 two_hand elem=O5, O6 no EVT (its lead is
16530000 two_hand elem=O1), O7 17681000 reset, O8 22141000 reset, 23341000 two_hand elem=O8.
Seed 2 P: O2 7571000 curtain_break, 7696000 hand_at_hazard, 9699000 reset, 9999000 two_hand
elem=O2, O3 11871000 op_skipped why=no_mute_zone_closing, O4 11872000 curtain_break elem=O4,
O5 14500000 two_hand elem=O5, O6 no EVT, O7 20171000 op_skipped why=no_closing_stroke, O8
21961000 reset, 23161000 two_hand elem=O8. `strokes_P=5` both seeds (5 stroke_done).

What the reference channel still needs from the plant that it does not have: nothing for X1
(the IO block timeout and n0 continuing are there); the plant does not log the OUTPUT seq it
accepts per channel or INPUT seq, and it has no per-message evidence of which channel's OUTPUT
went off for O2/O7/O8 (only `EVT valve_cmd`).