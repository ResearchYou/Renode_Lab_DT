# tm04: prediction vs flight mismatches

EXPECTED and docs/tm04-prediction.md were committed at 674f77e4 (17:16:17) before any variant
was flown; the first reference flight was at 17:16:22 and the first variant flight at 17:17.
The full sweep (variants at seeds 1..20 of their level) is recorded in tests/test_proof.py and
the table in docs/tm04.md.

| Row | Level | Predicted | Flown | Cause | What was changed |
|---|---:|---|---|---|---|
| `overrun_ignored` | 2 | `sometimes=fifo-overrun,fifo-drain,fifo-samples` | plus `boot-retry` fails on every good-PROM seed | prediction wrong: the 200 ms FIFO poll makes the first data line ~201.5 ms after the 0xFF window end (limit 100 ms), which the prediction missed | added `boot-retry` to `sometimes=` in `trusted/mutations/EXPECTED` with the reason; no check was loosened |
| `reset_nowait` | 1 | reset-timing detail: the 2000 us gap against 2800 us | `IGNORED_FRAME n=2 at 7112 us reason=reset remaining_us=800` (check reports the ignored frame first; the gap is 2000 us too) | prediction wrong (the variant's frame is ignored, which the check reports first) | none; same failed set, check unchanged |
| `frame_oversize` | 1 | protocol detail: `FRAME_OVER at 9503 us frame=3 bytes=120 max=97` | `frame 3 at 9503 us FRAME_END bytes=120; limit <= 97 bytes` | prediction wrong (the check reports the frame whose CS line precedes the FRAME_OVER event) | none; same failed set, check unchanged |
| `irq_not_used` | 2 | fifo-config detail: `WRITE addr=0x03 value=0x00 at <t> us` | `no IRQ 1 edge in tm24.log; limit: watermark interrupt rises at FIFO level 4` | prediction wrong: the inherited brown-out handler writes INT_ENABLE 0x02 after the brown-out, so the first missing configuration fact is the absent IRQ 1 edge | none; same failed set, check unchanged |
| `por_resume_slow` | 2 | por-recovery detail: first FIFO_PUSH `~206000 us` after brown-out | `212565 us` after brown-out (tick-rounded 200 ms sleep + 6.267 ms notice + 5.8 ms conversion) | prediction wrong (approximate arithmetic) | none; same failed set, check unchanged |
| `t_at_busy_done`, `sleep_after_work`, `wrong_period_110ms` | 1/2 | detail numerics marked `~` in tm04-prediction.md | 2003 us T error; 106499 us period; 109999 us period (tick rounding) | prediction approximation only | none; same failed sets, checks unchanged |

Cause counts: prediction wrong 6 rows (1 check-set correction + 5 detail-only), check wrong 0,
variant wrong 0, model wrong 0. Survivors: 0.
