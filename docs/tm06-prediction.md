# tm06 prediction (written before the first board run)

Task tm06: the reference driver in C for levels 1 and 2, the two-run evaluation flown on
stm32f4_disco, the timed UART listener (item 2), the void audit (item 5) and ten run-only
variants plus the two starter shortcuts as C patches (item 6). This file was committed
alone before any pod ran the reference in C.

## 1. Reference in C on the board

The Python flight (tm05, `trusted/native/flight.py`) passes every check on both levels and
on seeds 1, 2, 3, 977 and 4242 at 1280 evaluations; the numbers below are its worst values
and margins on exactly the five seeds this task flies (both runs A and B, two-run
evaluation). The C reference copies the bus order and the sleep parameters of
`tm24.RefDriver` (reset 3800 us, ID retry 2000 us, single-shot wait 5500 us, STATUS poll
10 ms absolute, drain at the watermark interrupt from the work item, T from `k_uptime_get()`),
so it is predicted to pass the same checks with the same limits and margins within a tick
(500 us). The only expected systematic differences from the Python flight are:

- the board's absolute virtual time starts about 5 ms earlier than the native model
  (`BOOT_US` 5112 vs the board's first frame at 100 us), which does not enter any check
  (every timed check is a difference);
- the 200 us sleep between INT_ENABLE and the continuous CONTROL write rounds up to one
  500 us tick plus the tick margin (+800 us on the boot-retry first-data margin at most);
- T on the board is `k_uptime_get()` read in the ISR or at the raw read, which is the same
  500 us floor as the Python tick model, so T errors should stay within the measured
  -900/+300 us (L2 ISR) and +-100 us (L1 tick read).

### Level 1 (seeds 1, 2, 3, 977, 4242; Python flight worst on these seeds)

| Check | Verdict | Limit | Python worst (seed) | Python margin | Expected board margin |
|---|---|---:|---:|---:|---:|
| `reset-timing` | pass | gap >= 2800 us | 4391 us | 56.82 % | 56.82 % (same tick rounding, gap 4391 us) |
| `identity` | pass | exact 0x24 | exact | - | pass, exact |
| `prom-crc` | pass | exact | exact | - | pass, exact (run A data, run B one FAULT PROM) |
| `busy-read` | pass | wait >= 4100 us, period 100 +- 5 ms | 6000 us, period dev 1 us | 46.34 % (wait), 99.98 % (period) | 46.34 % (same 5500 us sleep -> 12 ticks = 6000 us) |
| `raw-one-frame` | pass | one 7-byte 0x90 frame per sample | exact | - | pass, exact |
| `line-period` | pass | 100000 +- 5000 us, >= 90 lines | period dev 1 us | 99.98 % | 99.98 % (absolute 100 ms on the 500 us tick) |
| `line-values` | pass | P/C exact, T +- 1500 us | 96 us | 93.60 % | ~96 us to at most 500 us, margin >= 66 % |
| `protocol` | pass | <= 97 bytes, no reserved/over/bad cmd | 25 bytes | 74.23 % | 74.23 % (largest frame 25 bytes) |
| `run-completes` | pass | both runs end | - | - | pass |

### Level 2 (same five seeds; Python flight worst on these seeds)

| Check | Verdict | Limit | Python worst (seed) | Python margin | Expected board margin |
|---|---|---:|---:|---:|---:|
| `reset-timing` | pass | gap >= 2800 us | 4391 us | 56.82 % | 56.82 % |
| `identity` | pass | exact 0x24 | exact | - | pass (ID retried after the 0xFF window) |
| `prom-crc` | pass | exact | exact | - | pass (run A data after PROM, run B one FAULT PROM) |
| `protocol` | pass | <= 97 bytes | 25 bytes | 74.23 % | 74.23 % (largest frame 25 bytes; 97-byte max possible) |
| `fifo-config` | pass | bit1, 0x12, 5800/10000, IRQ at level 4 | exact | - | pass (same writes) |
| `fifo-drain` | pass | one complete frame per IRQ, <= 5000 us | 23 us (seed 1) | 99.54 % | <= 50 us (measured board max 23 us + allowance), >= 99 % |
| `fifo-overrun` | pass | 0 overruns, max level <= 12 | 4 samples | 66.67 % | 66.67 % (level 4 drains) |
| `fifo-samples` | pass | one line per pop in order, T +- 1500 us | 697 us (seed 3) | 53.53 % | 400-1000 us (ISR floor within one tick), margin >= 33 % |
| `por-recovery` | pass | FAULT POR <= 50 ms, resume <= 100 ms | notice 9521 us (seed 1), resume 15321 us | 80.96 % / 84.68 % | notice <= 10.5 ms (margin >= 79 %), resume <= 16.3 ms |
| `boot-retry` | pass | first data <= 100 ms after 0xFF end | 38006 us (seed 4242) | 61.99 % | ~38.0-38.8 ms (+800 us from the 200 us sleep), margin >= 61 % |
| `run-completes` | pass | both runs end | - | - | pass |

A requirement below 25 % margin on the board would be a finding about the host model
(stop condition); the prediction is that none is.

### Typed lines (gate item (a) rule: new or rewritten non-blank lines, `tests/` left out)

No starter tree exists yet (build step 4), so the count below is the reference's own
non-blank lines in the files this task writes; the starter will share `tm24.h`/`tm24_regs.h`
and add its loop, so the typed count from the starter is at most these numbers.
Counting `src/main.c`, `src/tm24.c` and `include/tm24.h` (all non-blank lines, `tests/`
excluded): level 1 **175** (159 without the harness-owned header); level 2 **244** (228
without the header). Both under 250. The host suite `tests/test_tm24.c` is outside the
count.

### Wall seconds of one evaluation (prediction from SPEC section 8 / tm02)

- Level 1: build about 26 s, run A about 11.2 s (10 virtual s), run B about 5 s (2 virtual s
  plus Renode start), validator under 1 s: about 42-45 s.
- Level 2: build about 25 s, run A about 26.3 s (30 virtual s), run B about 5 s, validator
  under 1 s: about 57-60 s.
The pod measures each of these with `/usr/bin/time -v` and reports the real numbers.

## 2. Variants of item 6, verdicts at seeds 1 and 2 by the Python flight

Ten run-only variants (6 level 1, 4 level 2) plus the two starters of SPEC section 6:
`no_soft_reset`, `reset_nowait`, `no_id_check`, `two_frames`, `prom_crc_unchecked`,
`reserved_write` (L1), `drain_delayed_6ms`, `bad_prom_no_fault`, `fifo_per_sample`,
`no_retry` (L2), and
`starter_l1`, `starter_l2`. They are written as patches on the reference with
`Level:`, `Base: reference`, `Why:`. The Python flight verdicts at seeds 1 and 2 (failed
checks; no voids) are:

| Variant | Level | Seed 1 failed | Seed 2 failed | Expected board verdict |
|---|---:|---|---|---|
| `no_soft_reset` | 1 | `reset-timing` | `reset-timing` | same |
| `reset_nowait` | 1 | `busy-read`, `identity`, `line-period`, `line-values`, `prom-crc`, `raw-one-frame`, `reset-timing` | same | same |
| `no_id_check` | 1 | `identity`, `prom-crc` | `identity`, `prom-crc` | same |
| `two_frames` | 1 | `line-values`, `raw-one-frame` | `line-values`, `raw-one-frame` | same |
| `prom_crc_unchecked` | 1 | `prom-crc` | `prom-crc` | same |
| `reserved_write` | 1 | `protocol` | `protocol` | same |
| `drain_delayed_6ms` | 2 | `fifo-drain`, `fifo-samples` | `fifo-drain`, `fifo-samples` | same |
| `bad_prom_no_fault` | 2 | `prom-crc` | `prom-crc` | same |
| `fifo_per_sample` | 2 | `fifo-drain` | `fifo-drain` | same |
| `no_retry` | 2 | `boot-retry`, `fifo-config`, `fifo-drain`, `fifo-samples`, `identity`, `por-recovery`, `prom-crc` | same | same |
| `starter_l1` | 1 | all eight L1 run checks | all eight L1 run checks | same |
| `starter_l2` | 2 | `boot-retry`, `fifo-config`, `fifo-drain`, `fifo-samples`, `por-recovery` | same | same |

These are the rows of `trusted/mutations/EXPECTED` at the same names (`always=` sets).
The C patches should reproduce the same failed sets on the board; the comparison in item 6
lists any difference with both lists.

## 3. Item 5 void audit prediction

`checks.py` returns void in: global run incomplete (missing file, cut log, no END marker,
log > 100 ms shorter than UART), `prom-crc` plan draws wrong PROM, `fifo-drain` frame
number missing/unseen in the model log, `por-recovery` plan has no brown-out / log ends
before the drawn brown-out / BROWNOUT line missing after the planned time / more than one
BROWNOUT, `boot-retry` plan has no 0xFF window, and a check's own exception. The plan and
the model log plus the end marker are trusted side. The one condition a firmware run can
present as a missing fact is `por-recovery`'s missing BROWNOUT line after the log reached
the drawn time (a run directory in which the firmware did nothing): it becomes a fail.
Verdict aggregation changes so any failed check makes the verdict fail, void only when no
check failed and a trusted-side fact was not judged.