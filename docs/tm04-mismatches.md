# tm04: prediction vs flight mismatches

EXPECTED and docs/tm04-prediction.md were committed at 674f77e4 (17:16:17) before any variant
was flown; the first reference flight was at 17:16:22 and the first variant flight at 17:17.
The full sweep (variants at seeds 1..20 of their level) is recorded in tests/test_proof.py and
the table in docs/tm04.md.

| Row | Level | Predicted | Flown | Cause | What was changed |
|---|---:|---|---|---|---|
| `overrun_ignored` | 2 | `sometimes=fifo-overrun,fifo-drain,fifo-samples` | plus `boot-retry` fails on every good-PROM seed | prediction wrong: the 200 ms FIFO poll makes the first data line ~201.5 ms after the 0xFF window end (limit 100 ms), which the prediction missed | added `boot-retry` to `sometimes=` in `trusted/mutations/EXPECTED` with the reason; no check was loosened |
