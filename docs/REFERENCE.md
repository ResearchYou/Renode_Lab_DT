# RailLock references and starters (build step 3)

| Tree | What it is |
|---|---|
| [reference/firmware-l1/src](../reference/firmware-l1/src) | level 1 reference |
| [reference/firmware-l2/src](../reference/firmware-l2/src) | level 2 reference: level 1's pure files byte for byte; `raillock.c` adds cancel, the 1 s free rule and release section by section |
| [firmware/src](../firmware/src) | level 1 starter: the stubs, with comments that name what is missing |
| [levels/2/firmware/src](../levels/2/firmware/src) | level 2 starter: the level 1 reference with only `TODO(level 2)` lines added |

## Design

- One look every `k_msleep(10)` (10.5 ms on the board). The desk is read first, then the time, six circuits and four
  detection bits, once; everything in the look is decided from that picture.
- Order of a look: desk request, routes, point drives, signals, panel.
- One array of routes (idle, wanting its point, proved, passed; level 2: cancelled). A route holds a mask of sections:
  the panel and the refusal of a conflicting request are the union of these masks.
- A drive is on only while a route waits for its point and the point's section reads free.
- Green needs `rl_aspect` and a proved route: the function alone would turn green again behind the train.
- Level 2 aims at the middle of each window: `failed` 6.05 s, cancel lock 8.25 s, free after 1.25 s. A request and a
  release count a section as free by the same mask; the aspect, the drive and the approach read the circuit as it is.

## Numbers

Typed lines ([typed_lines.py](../trusted/tools/typed_lines.py)), limit 250: level 1 208 (`rl_pure.c` 32,
`raillock.c` 176); level 2 69 (`raillock.c`).

Runs (kit 1.13.0): `rl07-a` (seed 1, references and starters), `rl07-b`, `-d` (level 1, seeds 1..40) and `rl07-c`, `-e`
(level 2, seeds 1..40): 40 of 40 pass at each level. `rl07-f`, graded at seed 1: references 24/24 and 30/30; level 1
starter 2/24 (host suite), level 2 starter 20/30, with the judge repaired since 10/30
([SPEC-DELTA-rl07.md](SPEC-DELTA-rl07.md)). `rl07-a` was flown
before one unused `BIT` definition was removed from the level 1 `raillock.c`.

| A level (40 runs) | wall s | processor s | peak MiB |
|---|---|---|---|
| 1: least, middle, most | 46.7, 53.8, 59.8 | 46.7, 53.7, 59.7 | 897, 924, 980 |
| 2: least, middle, most | 53.0, 59.9, 65.3 | 53.0, 59.9, 65.1 | 931, 961, 1019 |

Margins at the worst of the 40 runs of a level ([flown_margins.py](../trusted/tools/flown_margins.py)); for a window,
the nearer end as a share of its width:

| Quantity | Limit | L1 | L2 |
|---|---:|---:|---:|
| answer | 100 ms | 89.5 % | 89.5 % |
| `failed` after the drive | 6.0..6.1 s | 41.6 % | 41.6 % |
| green off on occupancy or point loss | 100 ms | 89.6 % | 89.5 % |
| signal red on cancel | 100 ms | - | 89.6 % |
| drive off after detection | 100 ms | 89.5 % | 89.5 % |
| green after proof | 1 s | 99.0 % | 99.0 % |
| green after the request | 7 s | 57.1 % | 57.1 % |
| cancel, nobody in the approach | 100 ms | - | 96.0 % |
| cancel lock | 8.0..8.5 s | - | 48.6 % |
| release after free | 1.0..1.5 s | - | 48.0 % |
| end of the run | 120 s | 43.9 % | 36.2 % |

[`tests/test_reference.py`](../tests/test_reference.py) holds the clean sources, the level 2 starter against the level 1
reference, the line limit and the pure files (sample suite and 20 draws of the grader's suite).
