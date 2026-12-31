# cl07b prediction, written before the first `lab build`

Time of writing: see the file's timestamp (11:27 EET, 31 December 2026). Base kit1.8.0. Basis:
cl06 flew the references on kit1.7.1 (Renode processor s over 40 seeds: level 1 33.3 / 36.8 / 39.7,
level 2 68.0 / 87.1 / 98.1).

| Level | `cpu_seconds` over seeds 1..20, most | Budget (3x, up to 10 s) | Wall limit | Wall of one whole evaluation | Peak memory |
|---:|---:|---:|---:|---:|---:|
| 1 | 40 (36..42) | 120 | 360 | 75..100 s | about 900 MiB |
| 2 | 97 (90..100) | 300 | 900 | 130..170 s | about 1150 MiB |

Untouched starters, graded, seeds 1..20:
- level 1: fail 2/24 at every seed, stops at `host-tests` (36 of 229), 9 run checks not run.
- level 2: fail at every seed; `answers` red at 20 of 20; `double` red at most seeds (perhaps 18
  of 20, a seed whose failed write does not leave the flipped page may pass it). 28/33 at seed 1.

Never-sleeping rows (D4), seeds 1 and 2:

| Row | Level | Expected | Renode cpu s | Budget / cpu |
|---|---:|---|---:|---:|
| status | 1 | correct design, passes all | 45 | 2.7 |
| spin (`k_busy_wait(50)`) | 1 | correct design, passes all | 45 | 2.7 |
| idler | 1 | correct design, passes all | 45 | 2.7 |
| status | 2 | correct design, passes all | 110..160 | about 2 |
| spin | 2 | correct design, passes all | 110..160 | about 2 |
| idler | 2 | correct design, passes all; answer time unchanged | 105..130 | 2.3..2.9 |

No row is stopped before half of the plan; no row lands between.
