# sp18 out-of-sample prediction (committed before any row starts)

Predictor: `trusted/tools/sp_airtime.py` at this commit (repaired erase/tick
model, 25-row fixture passing).  Scan: `trusted/tools/sp18_scan.py 1 20000`
output `~/lab-scratch/sp18/scan2.jsonl` (20000 seeds, 2 workers, 2026-12-26
22:08-22:21 EET).  Each number below is the central value with the predictor's
interval `(central-1400, central+1400)` for the named retry/phase timing fact
in `docs/sp18-model.md`.

Choice of eight seeds nobody has flown (previously flown: 11, 47, 139, 594 the
sp17/worst rows, 61000-61019 the mg01 rows):

- DATA after the cut worst: maximum predicted A DATA is 36016 B (interval
  upper 37416 B) at seeds 2419, 4156, 7069, 7100, 14190, 17485, 17590.  Took
  the two lowest: **2419, 4156**.
- Airtime ratio worst: maximum predicted radio ratio is 1.25320 (A, radio
  41065 B, interval upper 42465 B ratio 1.29593) at the same seven seeds.  Took
  the next two tied-worst seeds **7069, 7100** so all eight rows are distinct.
- Four random seeds `random.Random(18).sample(range(70000, 80000), 4)`:
  **72969, 72012, 77353, 75481**.

## Predictions

Station order is printed as id (role).  "A DATA" is the interrupted station's
`resume-after-cut` DATA bytes; the radio columns are GET+DATA+RESULT bytes
(`airtime`).  All intervals are closed `[lo, hi]`.

| seed | why | A DATA predicted (interval) | station 1 radio (interval) | station 2 radio (interval) | station 3 radio (interval) |
|---:|---|---:|---:|---:|---:|
| 2419 | worst DATA (tied) | 36016 (34616, 37416) | id1 A 41065 (39665, 42465) | id2 B 77017 (75617, 78417) | id3 C 38175 (36775, 39575) |
| 4156 | worst DATA (tied) | 36016 (34616, 37416) | id1 A 41065 (39665, 42465) | id2 B 77017 (75617, 78417) | id3 C 38175 (36775, 39575) |
| 7069 | worst ratio (tied) | 36016 (34616, 37416) | id1 A 41065 (39665, 42465) | id2 B 77017 (75617, 78417) | id3 C 38175 (36775, 39575) |
| 7100 | worst ratio (tied) | 36016 (34616, 37416) | id1 A 41065 (39665, 42465) | id2 B 76999 (75599, 78399) | id3 C 38175 (36775, 39575) |
| 72969 | random18 | 33520 (32120, 34920) | id1 B 75913 (74513, 77313) | id2 C 37569 (36169, 38969) | id3 A 38291 (36891, 39691) |
| 72012 | random18 | 33232 (31832, 34632) | id1 C 37407 (36007, 38807) | id2 B 75949 (74549, 77349) | id3 A 37933 (36533, 39333) |
| 77353 | random18 | 33232 (31832, 34632) | id1 C 37461 (36061, 38861) | id2 A 37879 (36479, 39279) | id3 B 75980 (74580, 77380) |
| 75481 | random18 | 33232 (31832, 34632) | id1 C 37747 (36347, 39147) | id2 A 37951 (36551, 39351) | id3 B 75949 (74549, 77349) |

For completeness the interrupted station's predicted DATA interval is the same
+/- 1400 around its central value; the role ids are a=1/b=2/c=3 for 2419-7100,
a=3/b=1/c=2 for 72969, a=3/b=2/c=1 for 72012, a=2/b=3/c=1 for 77353/75481.
Limits: A DATA 49152 B; radio 52428 B for stations A/C and 106496 B for B.