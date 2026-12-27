# UndaVerde level 1: measurements

Pods: 2 CPU, 3 GiB limit, images `uv09c-l1` and `uv09d-l1` (they differ in one overlay comment).

## Image
The level 1 image adds under 1 MiB to the base `zephyr4.4.1-renode1.16.1-kit1.6.1`: `du` of the
filesystem reads 9269 MiB for both (runs `uv09-list`, `uv09-basesize`, image `uv09-l1`). The
first build took 36 s; a cached rebuild 10 s.

## Evaluation (one run is 60 virtual seconds, four controllers)

| case | total s | firmware build s | Renode s per seed | Renode CPU s | peak MiB |
|---|---|---|---|---|---|
| reference, 1 seed (`uv09d-ref-s1`) | 105 | 16 | 87 | 93 | 979 (pod) |
| reference, 1 seed (`uv09c-ref-s1`) | 106 | 16 | 89 | 94 | 983 (pod) |
| reference, graded, 2 seeds (`uv09d-rows`) | 203 | 17 | 98, 87 | 104, 92 | 881 (row) |
| starter, graded (`uv09d-rows`) | 18 | 17 | not run | - | 626..631 (row) |
| starter, run anyway (`uv09d-rows`) | 59 | 17 | 41 | 45 | 862..872 (row) |

Virtual time runs at 0.62 to 0.69 of real time.

## Why two seeds
The budget is 300 s wall for one evaluation. Two seeds took 203 and 208 s (`uv09d-rows`, `uv09c-rows`). A third seed would add about
95 s and leave no headroom. CPU budget per Renode run: 300 s; wall limit: 450 s.

## Repeatability
The reference at seed 1, flown in two different pods of one image, wrote the same bytes in all
18 evidence files (bus, console, io, lamp and plan files): `uv09d-ref-s1` against the
`reference@s1-again` row of `uv09d-rows`, and the same pair on `uv09c-l1`. Only `renode.log`,
which is not evidence, differs.
