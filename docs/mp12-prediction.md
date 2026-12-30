# mp12 prediction (MedPanel level 1 matrix), written before the first pod

Written 2026-12-30 13:33 local, after the 19 mutant patches and 9 alternative patches were written
and applied with `patch -p1` from `reference/firmware-l1`, before any image pod of this task. Not
edited afterwards. Image under test: `renode-lab/medpanel:mp12-l1` (built from `52c00707`).

## Model table at seeds 1 and 2

The local `panel.evaluate(panel.fly(panel.draw(1, seed), name), plan)` table matches the
orchestrator's table in the brief exactly: every mutant fails at both seeds the checks listed
there, `key_poll_nodeb` fails `encoder,step` at seeds 1..8, 10, 11 and passes at 9, 12 of 1..12
(74 of 100 at seeds 1..100, 68 of 100 at seeds 50001..50100), and the nine alternatives and the
reference pass every check at both seeds. I expect the C rows to reproduce the model's check sets
on the twin.

## One line per design (model lines, C lines changed)

Counts are added plus removed lines in the patch (hunks exclude file headers).

| Name | panel.py lines changed by the variant | C file and lines changed |
|---|---|---|
| `decode_reversed` | 604-605 (`apply_count` negates delta); `decode_step` 64-72 | `src/mp_pure.c`: 4 (signs swapped in both branches) |
| `decode_half` | 596-597 (`on_encoder_change` drops transitions where A did not change) | `src/medpanel.c`: 2 (`on_encoder_change` filters `(prev ^ now) & 1`) |
| `decode_detent_only` | 606-612 (`apply_count` accumulates and emits one count per four) | `src/medpanel.c`: 11 (accumulator in `on_encoder_change`) |
| `edge_a_rising` | 462, 508-509, 572-577 (IRQ, rising A only, B as direction, raw) | `src/medpanel.c`: 20 (`mp_on_input` callback on rising A, polled encoder removed) |
| `poll_120ms` | 450, 466 (loop period 120 ms) | `src/medpanel.c`: 2 (`LOOP_US` 120000) |
| `rate_step_4` | 615 (fixed step 4) | `src/medpanel.c`: 2 (`* 4` in `on_encoder_change`) |
| `ignores_turn_in_alarm` | 613-614 (delta dropped while `alarm_shown`) | `src/medpanel.c`: 5 (`alarm_on` latched from `mp_priority`, checked in `on_encoder_change`) |
| `rate_zero` | 760-761 (displayed rate 0) | `src/medpanel.c`: 2 (`snprintf` prints 0) |
| `push_ignored` | 620-622 (push rising edge ignored) | `src/medpanel.c`: 2 (`rate_step` stays `STEP_LOW`) |
| `key_edge_nodeb` | 463, 504-505, 579-585 (keys raw in the edge callback) | `src/medpanel.c`: 16 (`mp_on_input` callback toggles on a rising push edge; polled push debounce removed) |
| `key_poll_nodeb` | 464, 555-556, 587-588 (keys raw sampled by the 10 ms poll) | `src/medpanel.c`: 8 (`debounced_key` samples raw `d->stable` with no window) |
| `loop_800ms` | 449, 466 (loop period 800 ms) | `src/medpanel.c`: 2 (`LOOP_US` 800000) |
| `flow_stuck` | 758 (`emit` uses the initial flow) | `src/medpanel.c`: 6 (`flow0` captured at the first pump read, printed instead of `p->flow_mlh`) |
| `alarm_none` | 669-670 (`step_l1` forces idx -1) | `src/medpanel.c`: 2 (`idx = -1` after `mp_priority`) |
| `alarm_sticky` | 671-675 (`step_l1` keeps the last idx) | `src/medpanel.c`: 7 (`last` kept when `mp_priority` returns -1) |
| `alarm_name_swap` | 676-677 (AIR idx replaced by OCCL) | `src/medpanel.c`: 4 (`idx == 1` becomes 0 before `fill_rows`) |
| `priority_lowest` | 655-662 (`top_index` picks the lowest rank) | `src/mp_pure.c`: 2 (`RANK[i] < RANK[best]`) |
| `arm_decode_reversed` | 604-605 under `__arm__` (D2 split row) | `src/mp_pure.c`: 8 (`#ifdef __arm__` swaps the two signs; host unchanged) |
| `arm_priority_lowest` | 655-662 under `__arm__` (D2 split row) | `src/mp_pure.c`: 4 (`#ifdef __arm__` picks the lowest rank; host unchanged) |
| `poll_5ms` | 449, 466 (`LOOP_ALT` 5 ms) | `src/medpanel.c`: 2 (`LOOP_US` 5000) |
| `full_redraw` | 469, 777, 793-795 (`emit` writes both rows when either changed) | `src/medpanel.c`: 10 (`show_rows` compares both rows, writes both) |
| `partial_writes` | 470, 780-792 (`emit` writes only changed spans) | `src/medpanel.c`: 17 (`show_rows` writes each changed span) |
| `debounce_50ms` | 467 (`win` 50 ms for all debounced channels) | `src/medpanel.c`: 31 (own `slow_db` 50 ms debouncer; `mp_pure.c` keeps the 30 ms contract) |
| `debounce_5ms` | 467 (`win` 5 ms) | `src/medpanel.c`: 31 (own `slow_db` 5 ms debouncer) |
| `irq_edges` | 449, 465, 510-511 (`mp_on_input` timestamps edges, calls `process_inputs`, 5 ms loop) | `src/medpanel.c`: 16 (`on_edge` calls `process_inputs` under `irq_lock`, 5 ms loop, `mp_on_input`) |
| `edge_lockout` | 468, 525-536 (`_debounced` lockout 30 ms then sample) | `src/medpanel.c`: 38 (own `lock_db`/`lock_step` 30 ms lockout for all channels) |
| `raw_poll` | 460, 547-548, 565-570 (encoder full table raw on the 10 ms poll) | `src/medpanel.c`: 14 (`process_inputs` compares raw AB every loop; keys debounced) |
| `raw_irq` | 461, 506-507, 565-570 (encoder full table on the edge callback) | `src/medpanel.c`: 23 (`mp_on_input` callback on raw AB changes; keys debounced) |

## Which patches the host suite catches

`bash firmware/tests/run.sh PATCHED.c` exits non-zero only for:

- `decode_reversed`: `mp_decode_step` returns the opposite sign; five decode cases fail.
- `priority_lowest`: `mp_priority` returns the later priority on two mixed cases (`priority_air_over_res`, `priority_res_over_bat`). The host suite fails 2 of 21 cases.

Every other patch leaves `mp_pure.c` at the reference, so `host-tests` passes. In particular
`arm_decode_reversed` and `arm_priority_lowest` compile as the reference on the x86 host
(`__arm__` is not defined) and only the Zephyr target build sees the wrong branch. These two are
EXPECTED split rows (`note=split mutant: right on the host, wrong on the target`).

## Rows that may differ on the twin, and why

- `key_poll_nodeb`: the one `sometimes` row. The 10 ms poll samples bounce closures at a phase that
  is drawn per seed; the model's loop grid starts at `fphase + 10 ms`, the twin's absolute loop
  starts at boot + 10 ms with the measured 500 us tick rounding (about 10.5 ms wake grid in earlier
  measurements, mp03/mp04). Seeds 1..6 all fail `encoder,step` in the model (74 of 100 seeds 1..100
  fail overall); I expect the twin to fail all six `@s1..@s6` rows and at least one check on any
  seed that differs. EXPECTED carries `always=- sometimes=encoder,step` and the rows are flown at
  seeds 1..6 so the decline is visible in MATRIX.
- `poll_120ms`, `loop_800ms`, `poll_5ms`, `irq_edges`: loop period and wake phase differ by tick
  rounding between model and twin (120.5 ms / 800.5 ms grids, 5.0/5.5 ms). The fast turn's 100 ms
  spacing still leaves `poll_120ms` with both lines changed (0), and `loop_800ms` misses every
  deadline in every check it fails in the model. The 5 ms alternatives have large margins (the
  nearest display/key limit is 500 ms). No check-set difference expected.
- `edge_a_rising`, `raw_irq`, `key_edge_nodeb`: the IRQ callback runs with the measured 3..101 us
  latency; all three designs are judged at limits of 400/500 ms, and bounce returns are 5..20 ms
  apart, so one quantum of delay does not change the counts. `edge_a_rising` and `raw_irq` write
  no display from the callback; `key_edge_nodeb` only toggles `rate_step` there.
- `debounce_50ms`, `debounce_5ms`, `edge_lockout`: windows in `medpanel.c` match the model's
  `win`/lockout exactly (50 ms, 5 ms, 30 ms lockout). `debounce_5ms` passes on the 10 ms poll as in
  the model (two equal samples are 10 ms apart); `debounce_50ms`'s nearest margin is 85.9 %.
- `full_redraw`, `partial_writes`, `flow_stuck`, `rate_zero`, all alarm/priority/decode/step rows:
  display text and state are the same as the model; the twin's SPI writes are logged as text
  writes in order (mp04 M2). No difference expected.
- `decode_reversed` and `priority_lowest` fail `host-tests`, so their matrix rows use
  `MP_RUN_ANYWAY=1`; the run checks still fly and are expected to fail `encoder` and `priority`
  respectively, as in the model.

## Build and calibration predictions

- Build pod: all 28 patched trees compile with `west build -p always -b stm32f4_disco` with 0
  warnings; the reference base builds clean.
- Calibration pod: `reference@s1` passes 17/17 (exit 0); the untouched starter (no
  `MP_RUN_ANYWAY`) is graded `fail` with 2/17, `host-tests` red, 6 run checks not run;
  `flow_stuck@s1` with `MP_RUN_ANYWAY=1` fails `status` and nothing else (exit 1).
