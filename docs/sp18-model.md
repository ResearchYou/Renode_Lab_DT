# sp18: the repaired sp_airtime model and the 25-row fixture

**The predictor is not evidence.** It was refuted on unseen rows twice:
`docs/sp18-two-rows.md` (seeds 139 and 594, wrong where it claimed its worst)
and `docs/sp18-proof.md` (5 of 8 unseen rows outside its interval, 9 of 32
numbers outside). No margin and no EXPECTED line may be taken from it; its
tests stay as regression tests of the 25 fixture rows only.

Files: `trusted/tools/sp_airtime.py`, `trusted/tests/sp18_rows.tsv`,
`trusted/tests/test_sp_airtime.py`, `trusted/tools/sp18_scan.py`.

## What was modelled wrongly (mechanism, not a fitted constant)

1. **Slot erase delay was 12 ms; the run takes about 4 ms.**
   `reference/firmware/src/ota_agent.c:178-205` erases the target slot and
   writes the journal record before the first GET.  The witness log shows the
   flash controller write `STRT` 4.04 ms after the OFFER starts:
   `GW t=1000000 tx OFFER st=1 ...` and `DRV t=1004040 ERASE st=1 sector=6`
   (also `1003000 -> 1007040` for st 2, `1006000 -> 1010040` for st 3; after
   the forged reject `21075000 -> 21078540`).  The predictor used
   `ERASE_DELAY = 12`, which shifted every station's first GET and the 300 ms
   retry grid by ~8 ms.  On seeds 139/594 that phase put a retry GET just
   after a DATA frame for the same offset had been sent, so the gateway's
   `ans_sent` path (`main.c:413-432,486,688-690`) accepted the stale GET and
   queued nine extra 464-byte DATA frames on station A.  The real logs have
   only the cut repeat on A (see `docs/sp18-two-rows.md`).
2. **Frame air time was one tick short.**
   `trusted/gateway/src/main.c:478-483` and
   `trusted/station/app/src/radio.c:169-177` sleep
   `K_TICKS((len*100 + 499)/500)` at 2 kHz.  Zephyr's relative `k_sleep`
   arms `ticks + 1` ticks, so a 480-byte DATA frame occupies 97 ticks =
   48.5 ms, logged as 49 ms (seed 139 `tx DATA st=2 ... t=2154000`, next
   `t=3008000`/pairs `1015->1064->1113` are 49 ms apart).  `dur_ms_for_len`
   now returns `(ticks + 2)//2` (ceil of `(ticks+1)/2` ms) instead of
   `(ticks+1)//2`.
   `DATA_DELAY = 4` stays: station progress is logged 4 ms after the gateway
   DATA start (`driver.log` BOOT st=2 `t=194000` plus station log
   `TS t=832000 PROGRESS st=2 off=464` = virtual `1026000` = gateway
   `1022000 + 4 ms`).

No limit, check, draw range, statement, reference, EXPECTED or
`docs/margins.json` was changed.

## Interval and the named timing fact

The remaining non-exactness is one named timing fact: a sub-millisecond
Zephyr tick phase between a station's 300 ms retry (`RETRY_US`,
`ota_agent.c:14,286-293`) and the beginning of a gateway DATA frame.  The
model uses integer milliseconds; when a retry crosses a DATA start, one
repeated 464-byte chunk (or the 288-byte tail) appears and the GET/RESULT
count changes slightly; when it misses, it does not.  Over the 25 measured
rows the largest departure from the central model is 1392 B of DATA and
1354 B of radio (both well inside three 464-byte chunks plus the small
18/13-byte frames).  The interval is therefore the central value +/- 1400 B
for both DATA and radio: full width **2800 B**, half-width **1400 B**
(`DATA_HALF = RADIO_HALF = 1400`, stated at `sp_airtime.py:43-54`).

## The 25-row fixture

`trusted/tests/sp18_rows.tsv` is the 23 sp17 rows plus seeds 139 and 594
(two rows each with measured DATA/radio for all three stations, taken from
the sp17 worst logs).  Result with the repaired predictor:

- 25/25 rows have every measured number inside the interval; 150/150 numbers.
- **6 rows exact** on all six measured numbers (61001, 61007, 61008, 61010,
  61012, 61013) and **19 rows by interval**.
- Per quantity: DATA exact on 10/25 rows, radio exact on 6/25 rows.
- Widest interval: **2800 B** (`hi - lo`), half-width 1400 B.
- Pytest: `~/lab-sessions/venv/bin/python -m pytest -q -p no:cacheprovider
  --basetemp ~/lab-scratch/sp18/pytest trusted/tests/test_sp_airtime.py` ->
  **52 passed**.