# mp13 prediction (MedPanel level 2 mutants and alternatives), written before any pod

Written at 13:38 local on 30 December, after the 35 mutant patches and 10 alternative patches
were written, applied and compiled with the host `cc` (`-std=c11 -O0 -Wall -Wextra`: no
warning), and after the host suite was run on every patched `src/mp_pure.c`; before any build
pod, calibration pod or matrix row. Not edited afterwards. The model is
`trusted/model/panel.py` at the commit of this tree; the reference is
`reference/firmware-l2/src/`.

## Model at seeds 1 and 2

Our table from `panel.evaluate(panel.fly(panel.draw(2, seed), name), plan)` at seeds 1 and 2
agrees with the orchestrator's table in the brief. Every mutant except `key_poll_nodeb` fails
the same set at both seeds; `key_poll_nodeb` passes both (it fails at seeds 3, 5, 6, 9, 10,
11, 12 and passes at 1, 2, 4, 7, 8 of 1..12). The model catches `key_poll_nodeb` at 72 of
seeds 1..100 (700 of 1..1000) and 66 of 50001..50100 (675 of 50001..51000). All ten
alternatives and the reference pass every check.

## One line per design

Model lines are in `trusted/model/panel.py`; C lines are in `reference/firmware-l2/src/`
(`M` = `medpanel.c`, `P` = `mp_pure.c`; ranges are the patched side of the hunks, with the
number of changed patch lines in parentheses).

- `decode_reversed`: model 32-47 / 604-605; P37-47 (4) — swaps the +1 and -1 returns.
- `decode_half`: model 590-598 (`on_encoder_change`); M48-56 (3) — ignores a delta unless A changed.
- `decode_detent_only`: model 606-612 (`apply_count`); M22-28, M49-60 (7) — accumulator emits one count per four quarter steps.
- `edge_a_rising`: model 462-465, 509-510, 572-577; M24-30, M86-91, M194-209, M215-221 (18) — `mp_on_input` callback counts rising A with B as direction; no encoder debounce.
- `poll_120ms`: model 449-450, 466; M10-16 (2) — `LOOP_US` 120 ms.
- `rate_step_4`: model 615-616; M48-54 (2) — every quarter step is 4 mL/h.
- `ignores_turn_in_alarm`: model 613-614; M48-56 (3) — drops the turn when `active_mask|latch_mask` is set.
- `rate_zero`: model 760-761; M140-146 (2) — row 0 rate field is always 0, internal rate still moves.
- `push_ignored`: model 620-622; M60-65 (1) — push branch does nothing.
- `key_edge_nodeb`: model 463-465, 504-505, 579-585; M24-30, M74-84, M89-94, M205-211 (16) — keys raw on every input edge in an `mp_on_input` callback, no key debounce; encoder still debounced.
- `key_poll_nodeb`: model 464, 555-556, 587-588; M24-30, M74-79, M82-90 (17) — keys raw sampled in the 10 ms loop; encoder still debounced.
- `flow_stuck`: model 758-759; M139-152 (10) — flow field latched at the first read.
- `alarm_none`: model 723-724; M184-190 (2) — row 1 always `ALARM NONE`; buzzer and lamp still follow the annunciated set.
- `no_hysteresis`: model 692-693; M15-20, M104-110 (3) — `safe = !bad`; unused `CLEAR` array removed.
- `threshold_at_clear`: model 686-688; M14-19, M103-109 (3) — `bad` uses `CLEAR`; unused `TRIP` array removed.
- `no_min_duration`: model 683; M11-17 (2) — `MIN_DUR` 0.
- `min_duration_20`: model 683; M11-17 (2) — `MIN_DUR` 20000.
- `no_latch`: model 717-718; M130-136 (1) — condition clear also clears its latch bit.
- `latch_never_cleared`: model 630-631; M68-74 (2) — on acknowledge clears `active_mask` instead of `latch_mask`, so latch survives (a different C mistake from ignoring the key).
- `ack_ignored`: model 628-631; M92-97 (1) — the acknowledge key is not debounced/read at all.
- `ack_drops_active`: model 637-639, 694-697; M25-31, M68-75, M109-121 (11) — acknowledge moves active bits to `suppress_mask`, clears latch; suppressed until `bad` is false.
- `priority_lowest`: model 655-661; M162-168 (2) — picks L, then M, then OCCL before AIR.
- `silence_ignored`: model 623-627; M91-96 (1) — silence key not debounced/read.
- `silence_never_resounds`: model 626-627; M64-70 (2) — `mute_until = now + 2000000000`.
- `silence_short`: model 493-494; M12-18 (2) — `SILENCE` 500000.
- `silence_hides_alarm`: model 727-728; M184-190 (2) — row 1 `ALARM NONE` while `now < mute_until`; buzzer and lamp logic unchanged.
- `silence_when_quiet`: model 625; M63-69 (2) — silence press sets `mute_until` without the annunciated test.
- `ack_ends_silence`: model 633-634; M69-75 (1) — acknowledge press sets `mute_until = -1`.
- `ack_mutes`: model 632, 705, 752-753; M25-31, M69-75, M119-125, M184-190 (6) — acknowledge sets `ack_quiet`, onset clears it, emitted buzzer forced 0 while set, internal pattern state kept.
- `buzzer_never`: model 752-753; M182-188 (1) — `buzzer_on = 0` before emit every step.
- `buzzer_steady`: model 747-748; M175-181 (2) — expiry keeps `buzzer_on = 1`.
- `buzzer_same_period`: model 741; M168-174 (2) — `half = 100000` for every priority.
- `lamp_never`: model 764-765; M183-189 (2) — `*lamp = 0`.
- `lamp_follows_buzzer`: model 766-767; M183-189 (2) — `*lamp = buzzer_on`.
- `loop_800ms`: model 449-450, 466; M10-16 (2) — `LOOP_US` 800 ms.

Alternatives (each `pass` in EXPECTED):

- `poll_5ms`: model 449; M10-16 (2) — `LOOP_US` 5000.
- `full_redraw`: model 469, 770-795; M189-202 (14) — writes both 24-character rows whenever either changes.
- `partial_writes`: model 470, 780-794; M193-216 (18) — writes only the changed column spans.
- `debounce_50ms`: model 467, 474-477; M73-100, M104-110 (20) — `slow_step` in `medpanel.c` with a 50 ms window for encoder and keys; `mp_pure.c`'s 30 ms contract is unchanged.
- `debounce_5ms`: model 467; M73-100, M104-110 (20) — same helper with a 5 ms window.
- `irq_edges`: model 449, 465, 501-505; M10-16, M98-108, M215-221 (8) — `mp_on_input` callback calls `process_inputs` at the edge timestamp; 5 ms loop.
- `edge_lockout`: model 468, 525-537; M73-107, M111-117 (27) — `lockout_step` in `medpanel.c`: first difference locks 30 ms, then accepts the current raw value if changed; 30 ms window.
- `raw_poll`: model 460, 547-548, 565-570; M24-30, M86-98 (11) — encoder sampled raw each 10 ms through `mp_decode_step`; keys debounced.
- `raw_irq`: model 461-462, 465, 506-507, 565-570; M24-30, M86-91, M93-110, M217-223 (20) — encoder raw on every input edge in a callback; keys debounced.
- `silence_1800ms`: model 493-494; M12-18 (2) — `SILENCE` 1800000.

## Rows that may differ on the twin, and why

- `decode_reversed`: the host suite compiles the patched `mp_pure.c` and fails 5 of 21 cases
  (`decode_cw_0_2`, `decode_cw_2_3`, `decode_cw_3_1`, `decode_cw_1_0`, `decode_ccw_2_0`), so
  EXPECTED adds `host-tests` to `always=`. With `MP_RUN_ANYWAY=1` the run checks still fly and
  should fail `encoder` as in the model. The other 34 mutants and all 10 alternatives leave
  `mp_pure.c` at the reference (21/21 pass).
- `key_poll_nodeb`: the only `sometimes` row. Model fails at seeds 3, 5, 6, 9, 10, 11, 12 and
  passes at 1, 2, 4, 7, 8 of 1..12; rows are flown at `@s1`..`@s6` (it fails model at s3, s5,
  s6 and passes s1, s2, s4). On the twin the 10 ms poll phase against the drawn bounce can
  sample a different closure count; I expect the same three failing seeds or at most one
  adjacent seed to move, and any failure to be exactly `encoder,step`. Compare has no
  sometimes class: `always=- sometimes=encoder,step` is the format's expression; where the
  mix of pass and fail makes `compare` call the row `survives`, that is the row's expected
  state, not a grader defect (reported as D4).
- `latch_never_cleared` and `ack_ignored`: same model row (acknowledge has no effect); in C
  `ack_ignored` removes the ack key read while `latch_never_cleared` clears active instead of
  latch. I expect both to fail the model's seven checks at both seeds; if the 100 ms
  re-qualification after an ack shows up as a new failing check on the twin, that is a D6
  correction for `latch_never_cleared`.
- `edge_a_rising`, `key_edge_nodeb`, `raw_irq`, `irq_edges`: the callback runs in IRQ context
  at the pin edge (measured 3..11 us latency in SPEC section 9); edges are at least 100 us
  apart, so the edge order and count should match the model. `irq_edges` also calls
  `process_inputs` from the main loop as the model's `step` does; the only expected difference
  could be timing phase, well inside the 500 ms limits.
- `debounce_50ms` and `debounce_5ms`: the 5 ms window on the 10 ms poll relies on two equal
  samples being 10 ms apart; with the twin's 500 us tick rounding this stays true. The 50 ms
  window moves the nearest margin to 70.4 ms against 500 ms, still inside.
- `poll_5ms`, `loop_800ms`, `poll_120ms`: the reference's absolute grid and the model's
  periodic tick differ by at most a tick (500 us); `poll_120ms` and `loop_800ms` are meant to
  fail wide margins, `poll_5ms` to pass wide margins.
- `flow_stuck`: freezes flow at the first read (~10 ms) instead of the plan's `init` value;
  the first drawn flow change is at 0.4 s, so both are equal.
- `no_hysteresis` and `threshold_at_clear`: removing the now-unused const array changes no
  behaviour; the thresholds used are the model's.
- `alarm_none`, `silence_hides_alarm`: only row 1 is changed; buzzer and lamp logic and
  `idx` stay as the reference, as the model's `idx_disp` does.
- `ack_mutes`: the internal buzzer pattern keeps advancing while quiet, as the model's
  `bz_on`/`bz_next` do; the emitted buzzer is 0 until the next onset.
- The remaining mutant rows have margins of seconds or a whole omitted behaviour; I expect no
  difference from the model at seeds 1 and 2.

## Host suite on the patched `mp_pure.c`

Run locally with `TMPDIR=~/lab-scratch/mp13/tmp bash firmware/tests/run.sh PATCHED/src/mp_pure.c`:
the reference and every patch except `decode_reversed` pass 21/21 (exit 0); `decode_reversed`
fails 5 decode cases, 16/21 (exit 1). So `host-tests` is in `always=` only for
`decode_reversed`.

## Calibration prediction

`reference@s1` passes 36/36 with exit 0; the graded untouched level 2 starter fails the nine
checks `onset,hysteresis,spike,latch,ack,silence,resound,buzzer,lamp` (14/36, exit 1, passing
build, host-tests, trusted-inputs, run-completes, encoder, step, status, priority); `no_latch@s1`
with `MP_RUN_ANYWAY=1` fails `latch` and nothing else (exit 1).