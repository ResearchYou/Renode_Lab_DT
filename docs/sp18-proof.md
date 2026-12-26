# sp18 proof row: the eight unseen seeds flown on sp16-l1

## Items before the rows started

- Prediction commit: `40704f73e37fda847d6101416378e86583386ae3`
  `2026-12-26 22:29:42 +0200` (`docs/sp18-prediction.md`, committed alone).
- Pack: `~/lab-reports/20261226/mg01-packs/skypatch`.  Its
  `base/src/ota_agent.c` is byte-equal to `85ac721:reference/firmware/src/ota_agent.c`,
  the commit the `sp16-l1` image was built from (`GATE.md`: sp16-l1 digest
  `ac1971f73316`; metrics of these pods report image_id
  `...@sha256:ac1971f73316...`).  The pack `base/` also carries an empty
  `CMakeLists.txt` that is not in the reference tree; the reference source is
  equal.
- ROWS file: `~/lab-runs/sp18/ROWS.tsv` (8 lines, `base`, `SP_SEED=<seed>`).
- Batch: `lab batch --image renode-lab/skypatch:sp16-l1 --rows
  ~/lab-runs/sp18/ROWS.tsv --pack ~/lab-reports/20261226/mg01-packs/skypatch
  --id sp18-proof --out ~/lab-runs/sp18/proof --parallel 2 --cpu 1
  --mem 1536Mi --row-timeout 1700 --timeout 21600 --full-output`.
  Started 22:29:57 EET; quota wait 2938.2 s; first row started
  **2026-12-26 23:18:57 EET** (`container_started 1798319937.0`), after the
  prediction commit.  Batch rc **0** (`~/lab-runs/sp18/batch.rc`), pods
  `sp18-proof-p1` and `sp18-proof-p2`; all eight rows verdict `pass`, exit 0
  (`~/lab-runs/sp18/proof/table.tsv`, 284-306 s, 1150-1218 MiB each).

## Item 5: verdict table (predicted central and interval vs measured)

`inside` means the measured number lies inside the committed prediction's
closed interval; the predictor is proven only if all eight rows are inside for
every number.

| seed | quantity | predicted central (interval) | measured | verdict |
|---:|---|---:|---:|---|
| 2419 | A interrupted DATA | 36016 (34616, 37416) | 33696 | **OUTSIDE** |
| 2419 | A radio (id 1) | 41065 (39665, 42465) | 38467 | **OUTSIDE** |
| 2419 | C radio (id 3) | 38175 (36775, 39575) | 38031 | inside |
| 2419 | B radio (id 2) | 77017 (75617, 78417) | 75877 | inside |
| 4156 | A interrupted DATA | 36016 (34616, 37416) | 33696 | **OUTSIDE** |
| 4156 | A radio (id 1) | 41065 (39665, 42465) | 38467 | **OUTSIDE** |
| 4156 | C radio (id 3) | 38175 (36775, 39575) | 38031 | inside |
| 4156 | B radio (id 2) | 77017 (75617, 78417) | 75877 | inside |
| 7069 | A interrupted DATA | 36016 (34616, 37416) | 33696 | **OUTSIDE** |
| 7069 | A radio (id 1) | 41065 (39665, 42465) | 38467 | **OUTSIDE** |
| 7069 | C radio (id 3) | 38175 (36775, 39575) | 38031 | inside |
| 7069 | B radio (id 2) | 77017 (75617, 78417) | 75877 | inside |
| 7100 | A interrupted DATA | 36016 (34616, 37416) | 33696 | **OUTSIDE** |
| 7100 | A radio (id 1) | 41065 (39665, 42465) | 38467 | **OUTSIDE** |
| 7100 | C radio (id 3) | 38175 (36775, 39575) | 38031 | inside |
| 7100 | B radio (id 2) | 76999 (75599, 78399) | 75877 | inside |
| 72969 | A interrupted DATA | 33520 (32120, 34920) | 34160 | inside |
| 72969 | A radio (id 3) | 38291 (36891, 39691) | 39055 | inside |
| 72969 | C radio (id 2) | 37569 (36169, 38969) | 37641 | inside |
| 72969 | B radio (id 1) | 75913 (74513, 77313) | 79417 | **OUTSIDE** |
| 72012 | A interrupted DATA | 33232 (31832, 34632) | 33232 | inside |
| 72012 | A radio (id 3) | 37933 (36533, 39333) | 37987 | inside |
| 72012 | C radio (id 1) | 37407 (36007, 38807) | 37461 | inside |
| 72012 | B radio (id 2) | 75949 (74549, 77349) | 76447 | inside |
| 77353 | A interrupted DATA | 33232 (31832, 34632) | 33696 | inside |
| 77353 | A radio (id 2) | 37879 (36479, 39279) | 38323 | inside |
| 77353 | C radio (id 1) | 37461 (36061, 38861) | 37353 | inside |
| 77353 | B radio (id 3) | 75980 (74580, 77380) | 76375 | inside |
| 75481 | A interrupted DATA | 33232 (31832, 34632) | 33696 | inside |
| 75481 | A radio (id 2) | 37951 (36551, 39351) | 38449 | inside |
| 75481 | C radio (id 1) | 37747 (36347, 39147) | 37747 | inside |
| 75481 | B radio (id 3) | 75949 (74549, 77349) | 76057 | inside |

**23 of 32 numbers inside; 9 outside.**  Three rows (72012, 77353, 75481)
are inside for every number; rows 2419, 4156, 7069, 7100 fail both A's DATA
(measured 33696 vs interval lower 34616; 2320 B below) and A's radio (measured
38467 vs lower 39665; 1198 B below), and row 72969 fails B's radio (measured
79417 vs upper 77313; 2104 B above).  The predictor is **not proven**; item 6
is therefore not reached (no repair and re-fly in this task).

What the failing rows show: the four worst-draw rows all predict A DATA 36016
and A radio 41065 while the image measured 33696/38467 -- the predictor's
central model adds 5 extra 464-byte DATA chunks (or their radio equivalent)
that the run does not make, a larger repeat-phase offset than the 1400 B
half-width; the reverse happens on B at seed 72969 (predictor misses 3504 B
of B radio, extra GET/repeat traffic).  The row logs are in
`~/lab-runs/sp18/proof/p{1,2}/output/batch/reference@s<seed>/output/`.