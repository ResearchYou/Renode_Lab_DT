# lk10 prediction (MeterLink level 1 matrix), written before the first pod

Written at 09:37 local, after the 19 patches were written and apply with `patch -p1` from
`reference/firmware-l1`, before any pod or image run of this task. Not edited afterwards.

## Host model at seeds 1 and 2

The local `link.evaluate(link.fly(link.draw(1, seed), name), plan)` table matches the orchestrator's
table in the brief: every mutant fails at both seeds the checks listed there (with `fcs_unchecked`
failing `sequence` only at seed 2, so `sometimes=sequence`), and the four accepted alternatives and
the reference pass every check at both seeds. I expect the C rows to reproduce it on the twin.

## Rows I expect to differ on the twin, and why

- `crc_init_zero`, `fcs_high_first`, `no_unstuff`, `no_stuff`, `fcs_unchecked`, `flag_not_reused`:
  these also fail `host-tests`, so EXPECTED carries `host-tests` in `always=`. With `ML_RUN_ANYWAY=1`
  the run checks still fly. I expect the same run-check failures as the model; the extra host-suite
  failure is the known difference between the graded suite and the host model.
- `poll_10ms` and `slow_15ms` add a delay per frame (up to 10 ms or 15 ms) that the model applies on
  its tick; on the twin the sleep is rounded up to the 500 us tick. The nearest level 1 limit is the
  100 ms answer/first-part acknowledgement, so I expect them to pass both seeds; if a row differs I
  expect it to be a timing margin, not a protocol difference.
- `rr_always` sends a `ready` before each answer; the reader sees an extra control frame with a
  valid `R`. I expect it to pass; if the twin complains it would be `sequence` or `connect`.
- `extra_flags` puts two extra flags before each sent frame; a parser that does not ignore empty flag
  runs on the twin could show as `framing` or `connect`. I expect it to pass.
- `cached_value` uses a four-entry cache keyed by register, matching the plan's at most four
  registers read at level 1, so it should fail `reads`/`split`/`ignores` at both seeds as the model
  does.
- `no_stuff` and `fcs_unchecked` depend on drawn bytes and noise frames; the twin uses the same
  draws, so I expect the same failing sets at seeds 1 and 2.

I expect no row to differ from the model's check set apart from the `host-tests` entries above. If a
row differs, the first suspects are the tick rounding of `poll_10ms`/`slow_15ms` and the C reader
loop's handling of extra flag runs in `extra_flags`.

## Host suite on the patched codecs

Only patches on `src/ml_frame.c` change what the graded host suite compiles. I expect `host-tests` to
fail for: `crc_init_zero` (`ml_fcs`), `fcs_high_first` (`ml_build`/`ml_rx_byte` byte order),
`no_unstuff` (stuffed vector), `no_stuff` (`ml_build` vector with `7E`), `fcs_unchecked` (bit-flip
vector is accepted), `flag_not_reused` (prefix followed by a whole frame). The other nine mutants and
the four alternatives change `src/meterlink.c` only and should pass the host suite.

## Calibration and build pod

Calibration: `reference@s1` passes 22/22; the untouched starter fails `host-tests` with 2/22;
`ns_zero@s1` with `ML_RUN_ANYWAY=1` fails `sequence` and nothing else. Build pod: all 19 patched
trees compile with no warnings (the reference already builds clean in the image).