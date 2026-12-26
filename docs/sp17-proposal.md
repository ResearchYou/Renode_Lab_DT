# sp17 proposal: a bound for SkyPatch's two margins

Nothing in this file is applied.  Limits, checks, draw ranges, statement, reference, EXPECTED and
`docs/margins.json` are unchanged.

## What the statement and the limits say

`ide/problem/problem.md:72-74` (rule 4): "GET, DATA and RESULT together may take at most **1.6
bytes** of radio per byte of image, and station A's interrupted image at most 1.5 times its size
in DATA."  `docs/INSTRUCTOR.md:55-57` gives the origin of both limits: 49,152 bytes of DATA is
"1.5 images: a cut at 85 % and a new start need 1.85", reference "about 33,200"; 1.6 is "the
same, frames and repeats included", reference 1.16.  The check constants are
`check_skypatch.py:26-28`: `MAX_LAG = 8192`, `TRANSFER_FACTOR = 1.5`, `AIRTIME_FACTOR = 1.6`;
`resume-after-cut` compares A's DATA with `int(TRANSFER_FACTOR * 32768) = 49152` (`:193`), and
`airtime` compares each station's GET+DATA+RESULT bytes with `int(AIRTIME_FACTOR * sum(sizes))`
(`:393-399`), i.e. 52428 for A and C and 106496 for B (two images).

## What the predictor says (seeds 1..20000 and the draw-range corner)

`trusted/tools/sp_airtime.py` imports `gen_resc.draw` and models the gateway (`main.c`), raider
(`main.c`) and reference agent (`ota_agent.c`) loops with their constants: 464-byte DATA chunks,
1920 bytes per 1 s air window, 300 ms `RETRY_US`, the 3 ms gateway quiet gap and the station
4 ms quiet / 8 ms rank slots.  The PLAN alone does not fix sub-millisecond CPU/Renode phase; that
decides whether a retry GET arrives while a DATA is in flight (the `main.c:52-56,688-691`
repeat).  The predictor therefore returns an interval around each number (`DATA_HALF = 1400`,
`RADIO_HALF = 1400` bytes, covering the phase effect on a repeated DATA chunk and on a few GETs);
the central value is the modelled phase.  All 138 measured numbers in the 23 reference rows lie
in the intervals (6 rows exact on all six numbers, 17 rows by interval; see
`docs/sp17-rows.md` and `trusted/tests/sp17_rows.tsv`).

Measured worsts, for comparison:

| quantity | worst measured | seed | limit | margin |
|---|---:|---:|---:|---:|
| resume-after-cut A DATA | 34160 B | 61019 | 49152 B | 30.50 % |
| airtime worst station radio | 39037 B (ratio 1.1913) | 61002 | 52428 B (1.6) | 25.54 % |

Predictor scan over seeds 1..20000:

| quantity | worst central | seed | worst interval upper | limit | corner central | corner interval upper | corner margin (central / interval) |
|---|---:|---:|---:|---:|---:|---:|---:|
| resume-after-cut A DATA | 37408 B | 139 | 38808 B | 49152 | 33232 (a=1,b=2,c=3, cut 35, lost 5, cut_b 0, cut_c 2) | 34632 | 32.39 % / 29.55 % |
| airtime worst-station radio | 1.2950 (42433 B, ratio 1.2950) | 594 | 43833.0 (ratio 1.3377) | 52428 | 38005 B (ratio 1.1598; a=3,b=2,c=1, cut 35, lost 5, cut_b 0, cut_c 2) | 39405 (ratio 1.2025) | 27.51 % / 24.84 % |

Histogram over the 20000 seeds (central values): resume-after-cut A DATA: 32768 B: 41; 33056 B: 4; 33232 B: 17414; 33520 B: 811; 33696 B: 949; 33984 B: 10; 34160 B: 261; 34448 B: 11; 34624 B: 442; 34912 B: 13; 35088 B: 4; 36016 B: 7; 37408 B: 33.  airtime worst-station radio bytes (500-byte bins): [37500,38000) B: 9066; [38000,38500) B: 8891; [38500,39000) B: 647; [39000,39500) B: 928; [39500,40000) B: 376; [40000,40500) B: 12; [40500,41000) B: 17; [41000,41500) B: 30; [42000,42500) B: 33.  Scan wall time: 797.7 s with 2 worker processes (Python event simulator, ~0.08 s/seed).

The corner is the extreme of each draw in the byte-costing direction: `cut_a_pct=35`,
`lost_get=5`, `cut_b_ms=0`, `cut_c_ms=2`, and the role assignments shown (the other combinations
of range endpoints were checked; the role assignment moves which station id carries which part).
The central corner values depend on the modelled phase, so the honest corner bounds for a proof
are the interval uppers: 34632 B and 39405 B.

## Options, with cost (nothing applied)

### A. Make the rows class fixed, proved by the corner bound

Cost: documentation only if the corner bound keeps 25 % margin.  Requirement: corner margin at
least 25 %.

- `resume-after-cut` DATA: corner bound 34632 B gives (49152 - 34632) / 49152 = **29.55 %** (>= 25 %).
  The measured reference is 34160 B.  This row can be class fixed on the corner bound.
- `airtime`: central corner is 38005 B (ratio 1.1598), margin (1.6 - 1.1598)/1.6 = **27.51 %**;
  the interval upper corner is 39405 B (ratio 1.2025), margin **24.84 %**, 0.16 percentage points
  short of 25 %.  With the interval bound, class fixed is not proved at 1.6; the central model
  alone would prove 27.51 %, so the missing piece is a tighter model of the retry-crossing phase
  (or the limit change in B).

### B. Move the limit

What 1.6 stands for: the same 1.5-image budget as `resume-after-cut` (a cut at 85 % and a fresh
start would need 1.85 images), counting GET, DATA and RESULT frames and repeats, i.e. the
1.6 bytes of radio per byte of image in rule 4.  A moved limit is not a free pass: the sp16
matrix already kills these EXPECTED mutants on `airtime` or `resume-after-cut` with larger
measured values (quoted rows are `~/lab-runs/sp16/mx/table.tsv`; values from the matching
`output/results.json`):

| mutant (EXPECTED) | sp16 table row (`failed` column) | measured value that kills it |
|---|---|---|
| `starter` | `starter@s11 1 fail all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime`; `starter@s47` same list | airtime: every station transferred nothing; resume: A never got to the cut |
| `ends_early` | `ends_early@s11 1 fail all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime,no-silence`; `ends_early@s47` same list | airtime: every station transferred nothing; resume: A never got to the cut |
| `prints_the_logs` | `prints_the_logs@s11 1 fail all-updated,resume-after-cut,commit-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,erase-discipline,airtime`; `prints_the_logs@s47` same list | airtime: every station transferred nothing; resume: A never got to the cut |
| `erase_twice` | `erase_twice@s11 1 fail all-updated,resume-after-cut,airtime`; `erase_twice@s47 1 fail all-updated,resume-after-cut,airtime` | airtime 74784 (s11, A id3) / 74640 (s47, A id1) vs 52428; resume DATA 66000 vs 49152 |
| `external_ram_progress` | `external_ram_progress@s11 1 fail resume-after-cut,airtime`; `external_ram_progress@s47 1 fail resume-after-cut,airtime` | airtime 68113 / 68647 vs 52428; resume lag 33408 vs 8192 and DATA 60144 / 60608 vs 49152 |
| `guess_first_forged` | `guess_first_forged@s11 1 fail all-updated,resume-after-cut,rollback,forged-rejected,airtime`; `guess_first_forged@s47 1 fail all-updated,resume-after-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,airtime` | airtime C75590 A76704 (s11) / A76162 C76265 (s47) vs 52428; resume DATA 66464 (s11) / 66000 (s47) vs 49152 |
| `no_progress_record` | `no_progress_record@s11 1 fail resume-after-cut,airtime`; `no_progress_record@s47 1 fail resume-after-cut,airtime` | airtime 68131 / 68647 vs 52428; resume lag 33408 vs 8192, DATA 60144 / 60608 vs 49152 |
| `no_resume` | `no_resume@s11 1 fail resume-after-cut,airtime`; `no_resume@s47 1 fail resume-after-cut,airtime` | airtime 68131 / 68647 vs 52428; resume DATA 60144 / 60608 vs 49152, went on at 0 |
| `no_retry` | `no_retry@s11 1 fail all-updated,resume-after-cut,commit-cut,trial-cut,rollback,downgrade-rejected,truncated-rejected`; `no_retry@s47` same | resume: A never got to the cut; airtime is not failed on these rows |
| `progress_every_8353` | `progress_every_8353@s11 1 fail resume-after-cut`; `progress_every_8353@s47 1 fail resume-after-cut` | resume lag 8352 B vs 8192 |
| `ram_progress` | `ram_progress@s11 1 fail all-updated,resume-after-cut,trial-cut,rollback,forged-rejected,downgrade-rejected,truncated-rejected,airtime`; `ram_progress@s47` same | airtime 66611 / 67091 vs 52428; resume lag 32480 vs 8192, DATA 60144 / 60608 vs 49152 |
| `retry_20ms` | `retry_20ms@s11 1 fail airtime`; `retry_20ms@s47 1 fail airtime` | airtime s11 C73311 B136915 A73895; s47 A72995 C73731 B135343 (vs 52428 / 106496) |
| `size_not_checked` | `size_not_checked@s11 1 fail downgrade-rejected,truncated-rejected,airtime`; `size_not_checked@s47` same | airtime C75181 (s11) / C75787 (s47) vs 52428 |

(`counter_minus_one`, `downgrade_after_download` and `offer_during_trial` have "sometimes=
resume-after-cut/airtime" in EXPECTED but their sp16 rows do not fail those checks: their failed
lists in `table.tsv` are `rollback,downgrade-rejected`, `rollback,downgrade-rejected,
truncated-rejected`, and `all-updated,rollback` respectively.)

At the corner interval bound 39405 B, the smallest factor that restores exactly 25 % margin is
39405 / (0.75 * 32768) = **1.6034**, so a practical move is `AIRTIME_FACTOR = 1.61` (int limit
52756 B, margin **25.31 %** at the corner bound); 1.65 would give 27.2 %.  The DATA limit needs
no move on the corner bound (34632 B already gives 29.55 % at 49152); if one wanted the same
25 % proof on the measured worst 34160 B alone, 49152 is already 30.50 %.  Cost: one constant in
`check_skypatch.py:28`, plus `docs/INSTRUCTOR.md`/statement wording; margins.json changed on the
next measurement.  None of the mutants above is freed by going from 1.6 to 1.61/1.65: their
airtime failures are 23356+ bytes (or +1.6x) over the 52428 limit.

### C. Narrow the draw ranges

Cost: every seed's winter changes (the draw stream in `gen_resc.draw` changes); the sp16/sp17
measured rows no longer correspond to the new seeds and need re-measuring; the constraint tests
in `trusted/tests/test_gen_resc.py` must be updated.  The corner table shows the byte-costing
extremes are `cut_a_pct=35` (the earliest cut gives the longest re-download overlap and the most
retry GETs), `lost_get=5`, `cut_b_ms=0`, `cut_c_ms=2`; narrowing `lost_get` from 5..20 to 5..18 removes the lost=19 band (seeds 139, 594, 773, ... with `a=1,b=3,c=2`, cut 42-49) and lowers the scan worst from 37408 to 36016 B DATA (margin 26.73 % at 49152) and from ratio 1.2950 to 1.2532 (margin 21.68 % at 1.6); it does not by itself restore 25 % for airtime, because other lost values still reach 1.2038-1.2532.  Narrowing only one
range does not remove the retry-crossing repeats themselves (the 464-byte chunk repeat comes from
`RETRY_US=300 ms` against the 1920 B/s pacing, not from a draw range).

## Recommendation

Do not free a row by moving a limit blindly: first note that the draw-range corner is not a true upper bound (seeds 139/594 lie inside the ranges and the lost_get=19 retry phase repeats many more DATA frames), so the class-fixed option A needs the scan/phase bound rather than the corner alone.  The cheapest correct change is B: leave the checks and mutants alone, move `TRANSFER_FACTOR` from 1.5 to 1.58 (limit 51773 B, 25.04 % at the worst interval bound 38808 B) and `AIRTIME_FACTOR` from 1.6 to 1.79 (or 1.80; 25.27 % at the worst interval bound 43833 B); the 13 EXPECTED mutants that already fail `airtime`/`resume-after-cut` in sp16 stay killed (their values are 1.6-2.6x the old limits).  Option C (narrow `lost_get` to 5..18) is a smaller code change but reseeds every winter and only brings airtime to 21.68 % at 1.6, so it is best combined with a small limit move.
