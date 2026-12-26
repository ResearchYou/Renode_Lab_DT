# tm04 prediction: expected first failure detail per run-only row

Written from SPEC.md and trusted/tools/checks.py before any variant was flown (the commit of
`trusted/mutations/EXPECTED` and this file comes before the first `flight.py --variant` run).
`<...>` stands for the numeric time/frame/value that the seed picks; the message text and the
limit are the predicted ones.  Where a row fails only on good-PROM seeds, a bad-PROM seed
stops after `FAULT PROM` and fails nothing.

## Level 1 run-only rows

| # | Variant | Check | Detail text expected (first offending line) |
|---:|---|---|---|
| 15 | `no_soft_reset` | `reset-timing` | `frame 1 FRAME_START at 5112 us tx=['0x80', '0x00'] is not the soft reset (limit: WRITE addr=0x0f value=0x5a first)` |
| 16 | `reset_nowait` | `reset-timing` | `frame 2 CS_EDGE 0 at 7112 us is 2000 us after reset frame 1 CS rise at 5112 us; limit >= 2800 us` |
| 16 | `reset_nowait` | `identity` | `CHIP_ID frame 2 at 7112 us returned rx=0xff; limit 0x24 and no frame returns 0x24` |
| 16 | `reset_nowait` | `prom-crc` | `no PROM read frame at address 0x20 in tm24.log; limit: one 25-byte PROM frame (command + 24 data bytes)` |
| 16 | `reset_nowait` | `busy-read` | `no BUSY_START line in tm24.log; limit: single-shot conversion triggered every 100 ms +- 5 ms` |
| 16 | `reset_nowait` | `raw-one-frame` | `no BUSY_DONE/LATCH sample in tm24.log; limit one 7-byte raw frame (command 0x90) per sample` |
| 16 | `reset_nowait` | `line-period` | `uart.log has 0 data lines; limit >= 90 of 100 expected lines (90 %)` |
| 16 | `reset_nowait` | `line-values` | `no data line and no LATCH line in the logs; limit one data line per latched sample` |
| 17 | `no_id_check` | `identity` | `PROM read frame 2 at 9503 us before any CHIP_ID frame returning 0x24; limit: CHIP_ID read before PROM read or configuration` |
| 18 | `no_wait` | `busy-read` | `BUSY_READ at <t> us addr=0x10 old=1; limit no raw read while STATUS.BUSY` |
| 19 | `t_at_busy_done` | `line-values` | `uart.log line 1 at <t> us T=<t_ms> ms is <~1900> us from LATCH frame <n> time <t_latch> us; limit +- 1500 us` |
| 20 | `sleep_after_work` | `line-period` | `uart.log lines 1 (<t1> us) and 2 (<t2> us): period <~106500> us; limit 100000 +- 5000 us` |
| 20 | `sleep_after_work` | `busy-read` | `BUSY_START at <t1> us to <t2> us is <~106500> us; limit 100000 +- 5000 us` |
| 21 | `two_frames` | `raw-one-frame` | `raw frame 4 FRAME_START at <t> us command=0x90 bytes=4; limit one 7-byte frame command 0x90` |
| 21 | `two_frames` | `line-values` | `LATCH frame <n> at <t> us has no UART line; 100 data lines vs 200 LATCH lines (limit one line per latch)` |
| 22 | `hardcoded_cal` | `line-values` | `uart.log line 1 at <t> us 'T=16 P=<p> C=<c>': P=<p> C=<c>, LATCH frame 4 at <t_latch> us p_raw=<pr> t_raw=<tr> expects P=<ep> C=<ec> (limit exact)` |
| 23 | `prom_crc_unchecked` | `prom-crc` | `no FAULT PROM line in uart.log; drawn PROM CRC is bad; limit exactly one FAULT PROM (PROM frame 3 at <t> us)` (bad-PROM seeds only) |
| 24 | `reserved_write` | `protocol` | `RESERVED_WRITE at 9503 us addr=0x0e value=0x00; limit no reserved write` |
| 25 | `frame_oversize` | `protocol` | `FRAME_OVER at 9503 us frame=3 bytes=120 max=97; limit <= 97 bytes` |
| 26 | `wrong_period_110ms` | `line-period` | `uart.log lines 1 (<t1> us) and 2 (<t2> us): period 110000 us; limit 100000 +- 5000 us` |
| 26 | `wrong_period_110ms` | `busy-read` | `BUSY_START at <t1> us to <t2> us is 110000 us; limit 100000 +- 5000 us` |

## Level 2 run-only rows

| # | Variant | Check | Detail text expected (first offending line) |
|---:|---|---|---|
| 19 | `fifo_per_sample` | `fifo-drain` | `FIFO_READ_FRAME frame <n> at <t> us reads 1 samples; FIFO level was 4; limit every sample present` |
| 20 | `overrun_ignored` | `fifo-overrun` | `FIFO_OVERRUN at <t> us dropped=1 level=15; limit 0 overruns in a 30 s run` |
| 20 | `overrun_ignored` | `fifo-drain` | `FRAME_START frame <n> at <t> us is <~165000> us after IRQ 1 rise at <t_irq> us; limit <= 5000 us` |
| 20 | `overrun_ignored` | `fifo-samples` | `uart.log line 1 at <t> us T=<t_ms> ms is <~4-5 ms> us from FIFO_POP sample=1 push t_us=<...> us; limit +- 1500 us` |
| 21 | `drain_delayed_6ms` | `fifo-drain` | `FRAME_START frame <n> at <t> us is <6000..6500> us after IRQ 1 rise at <t_irq> us; limit <= 5000 us` |
| 21 | `drain_delayed_6ms` | `fifo-samples` | `uart.log line 1 at <t> us T=<t_ms> ms is <~6000> us from FIFO_POP sample=1 push t_us=<...> us; limit +- 1500 us` |
| 22 | `fifo_out_of_order` | `fifo-samples` | `uart.log line 1 at <t> us 'T=<newest_t> P=<newest_p> C=<newest_c>': P=<...> C=<...>, FIFO_POP sample=<oldest> at <t> us p_raw=<...> t_raw=<...> expects P=<oldest_p> C=<oldest_c> (limit exact)` |
| 23 | `fifo_drop_one` | `fifo-samples` | `uart.log line <k> at <t> us 'T=<...> P=<...> C=<...>': P=<...> C=<...>, FIFO_POP sample=<n> at <t> us p_raw=<...> t_raw=<...> expects P=<...> C=<...> (limit exact)` (or the +-1500 us T detail if P/C coincide) |
| 24 | `fifo_dup_last` | `fifo-samples` | `uart.log line <k> at <t> us 'T=<dup_t> P=<dup_p> C=<dup_c>': P=<...> C=<...>, FIFO_POP sample=<next> at <t> us p_raw=<...> t_raw=<...> expects P=<...> C=<...> (limit exact)` (the duplicate line against the next drain's first sample; T is 10 ms off too) |
| 25 | `por_not_checked` | `por-recovery` | `no FAULT POR line in uart.log; BROWNOUT at <t> us; limit exactly one FAULT POR within 50000 us` |
| 26 | `por_print_always` | `por-recovery` | `uart.log line <n> at <t2> us is FAULT POR #2 after BROWNOUT at <t> us; limit exactly one FAULT POR` |
| 27 | `por_resume_slow` | `por-recovery` | `first FIFO_PUSH at <t> us is <~206000> us after BROWNOUT at <t_bo> us; limit <= 100000 us` |
| 28 | `prom_crc_unchecked` | `prom-crc` | `no FAULT PROM line in uart.log; drawn PROM CRC is bad; limit exactly one FAULT PROM (PROM frame <n> at <t> us)` (bad-PROM seeds only) |
| 29 | `bad_prom_no_fault` | `prom-crc` | `no FAULT PROM line in uart.log; drawn PROM CRC is bad; limit exactly one FAULT PROM (PROM frame <n> at <t> us)` (bad-PROM seeds only) |
| 30 | `no_retry` | `boot-retry` | `no CHIP_ID read returning rx=0x24 after the 0xFF window ended at <ff_end> us (last bad CHIP_ID frame 2 at 9503 us rx=0xff); limit valid rx=0x24 after the window` |
| 30 | `no_retry` | `identity` | `CHIP_ID frame 2 at 9503 us returned rx=0xff; limit 0x24 and no frame returns 0x24` |
| 30 | `no_retry` | `prom-crc` | `no PROM read frame at address 0x20 in tm24.log; limit: one 25-byte PROM frame (command + 24 data bytes)` |
| 30 | `no_retry` | `fifo-config` | `no CONT_START line in tm24.log; limit: continuous mode at 100 Hz, oversampling 16 (conv_us=5800 period_us=10000)` |
| 30 | `no_retry` | `fifo-drain` | `no FIFO_READ_FRAME line in tm24.log; limit one FIFO_DATA drain per watermark interrupt` |
| 30 | `no_retry` | `fifo-samples` | `no FIFO_POP line and no data line; limit one UART line per FIFO_POP` |
| 30 | `no_retry` | `por-recovery` | `no FAULT POR line in uart.log; BROWNOUT at <t> us; limit exactly one FAULT POR within 50000 us` |
| 31 | `start_delayed_150ms` | `boot-retry` | `uart.log line 1 at <t> us is <~186000> us after 0xFF window end at <ff_end> us; limit <= 100000 us` |
| 32 | `irq_not_used` | `fifo-config` | `WRITE addr=0x03 value=0x00 at <t> us; limit watermark interrupt enabled (bit 1 set, 0x02)` |
| 32 | `irq_not_used` | `fifo-drain` | `FIFO_READ_FRAME frame <n> at <t> us not paired with IRQ 1 (INT low); limit one frame per watermark interrupt` |
| 32 | `irq_not_used` | `fifo-samples` | `uart.log line <k> at <t> us T=<t_ms> ms is <...> us from FIFO_POP sample=<n> push t_us=<...> us; limit +- 1500 us` |
| 33 | `retry_hangs` | `run-completes` | `the run did not reach its end: firmware hang, model log stops at 9503 us of 30000000 us (no end marker)` |

## Controls (not mutant rows)

- `starter_l1`: every L1 run check fails (no frame/data line); e.g. `reset-timing`: `no frame in tm24.log; limit: first frame is the soft reset`.
- `starter_l2` (good-PROM seeds): `fifo-config` `no CONT_START line in tm24.log; ...`; `fifo-drain` `no FIFO_READ_FRAME line ...`; `fifo-samples` `uart.log line 1 at <t> us '<T=...>' has no FIFO_POP; <n> data lines vs 0 FIFO_POP lines (limit one line per FIFO_POP)`; `por-recovery` `no FAULT POR line ...`; `boot-retry` first data line `<~106000> us` after window end > 100000 us.
- Accepted `accepted_wait_10ms`, `accepted_fifo_level`, `accepted_drain_level4_poll`: all checks pass, exit 0.
