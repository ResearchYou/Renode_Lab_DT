# tm05 prediction (written before any variant flight with the two-run evaluation)

The tm04 finding: on one seed in four the part drew a bad PROM (`L1_PROM_BAD_P = 0.25`),
the reference printed `FAULT PROM` and stopped, so every sampling check passed on a
bad-PROM seed without judging the driver (`trusted/mutations/EXPECTED` had 21 run-only
rows with `always=- sometimes=... note=good-PROM seeds only` or `bad-PROM seeds only`).
The reviewer flew `drain_delayed_6ms` at level 2 seed 77 (a bad-PROM seed): exit 0, no
check failed.

tm05 makes an evaluation two runs of one seed's part:

- run A, "the gauge": `tm24.draw(seed)` is always the good part; 10 virtual s at level 1,
  30 s at level 2, every check reads run A;
- run B, "the rejected part": `tm24.draw_b(seed)` is the same calibration words and
  profile with one PROM CRC bit flipped (drawn from the seed), 2 s at both levels, no
  0xFF window, no brown-out; only `prom-crc` and `run-completes` read run B;
- `prom-crc` passes only if run A reads the PROM in one 25-byte frame after the CHIP_ID
  identity and before any configuration write with data lines following, and run B prints
  exactly one `FAULT PROM`, no `T=` line, and no write to CONTROL (0x02), INT_ENABLE
  (0x03) or FIFO configuration (0x04/0x05) after the PROM read;
- a void run A or a void run B makes the evaluation void (exit 3).

Predictions for the variant flight (both levels, seeds 1..40). Every run-only row has
`always=`; `sometimes=` is empty because no failure depends on a draw any more. The
failure sets are the old good-PROM failure set plus, where the variant breaks the PROM
fault path, `prom-crc` (in run B). No other check should fail in run B: a variant that
inherits the reference `_init_after_id` stops at `FAULT PROM` with no configuration write.

| Level | Row | Variant | Predicted always= (first = row's check) |
|---:|---|---|---|
| 1 | 15 | `no_soft_reset` | `reset-timing` |
| 1 | 16 | `reset_nowait` | `reset-timing, identity, prom-crc, busy-read, raw-one-frame, line-period, line-values` |
| 1 | 17 | `no_id_check` | `identity, prom-crc` (run A PROM before identity) |
| 1 | 18 | `no_wait` | `busy-read` |
| 1 | 19 | `t_at_busy_done` | `line-values` |
| 1 | 20 | `sleep_after_work` | `line-period, busy-read` |
| 1 | 21 | `two_frames` | `raw-one-frame, line-values` |
| 1 | 22 | `hardcoded_cal` | `line-values` |
| 1 | 23 | `prom_crc_unchecked` | `prom-crc` (run B) |
| 1 | 24 | `reserved_write` | `protocol` |
| 1 | 25 | `frame_oversize` | `protocol` |
| 1 | 26 | `wrong_period_110ms` | `line-period, busy-read` |
| 2 | 19 | `fifo_per_sample` | `fifo-drain` |
| 2 | 20 | `overrun_ignored` | `fifo-overrun, fifo-drain, fifo-samples, boot-retry` |
| 2 | 21 | `drain_delayed_6ms` | `fifo-drain, fifo-samples` |
| 2 | 22 | `fifo_out_of_order` | `fifo-samples` |
| 2 | 23 | `fifo_drop_one` | `fifo-samples` |
| 2 | 24 | `fifo_dup_last` | `fifo-samples` |
| 2 | 25 | `por_not_checked` | `por-recovery` |
| 2 | 26 | `por_print_always` | `por-recovery` |
| 2 | 27 | `por_resume_slow` | `por-recovery` |
| 2 | 28 | `prom_crc_unchecked` | `prom-crc` (run B) |
| 2 | 29 | `bad_prom_no_fault` | `prom-crc` (run B) |
| 2 | 30 | `no_retry` | `boot-retry, identity, prom-crc, fifo-config, fifo-drain, fifo-samples, por-recovery` |
| 2 | 31 | `start_delayed_150ms` | `boot-retry` |
| 2 | 32 | `irq_not_used` | `fifo-config, fifo-drain, fifo-samples` |
| 2 | 33 | `retry_hangs` | `run-completes` (flight evaluates only run-completes for a hang) |

Controls: `starter_l1` fails all eight level 1 checks; `starter_l2` fails `fifo-config`,
`fifo-drain`, `fifo-samples`, `por-recovery`, `boot-retry`; `accepted_wait_10ms`,
`accepted_fifo_level` and `accepted_drain_level4_poll` pass 40 of 40.

Uncertain predictions to check against the flight: `no_wait` could also fail
`line-values`/`raw-one-frame` if the early read's old sample shows in the line count;
`two_frames` could fail `busy-read` if the two frames split the wait; `no_retry` could
fail `fifo-overrun` if an empty FIFO is judged differently; `por_print_always` could
also fail `fifo-samples` after the resumed stream. Any correction goes in
`docs/tm05-mismatches.md` with the cause.