# sp18: the two rows the sp17 predictor got wrong (seeds 139 and 594)

Sources: `~/lab-runs/sp17/worst/p1/output/batch/reference@s139/...` and
`~/lab-runs/sp17/worst/p2/output/batch/reference@s594/...` (`results.json`,
`logs/n3.log`, `logs/n4.log`, `logs/driver.log`, `logs/n0.log`-`n2.log`).  Frame
sizes are the check's (`check_skypatch.py:393-399`): DATA `16 + len` (464 or the
288-byte tail), GET 18, RESULT 13; result values are the three `airtime` lines
and `resume-after-cut` lines of `results.json`.

## Predictor as written in sp17 (before this repair) against the run

| seed | station | predicted DATA frames / bytes | measured DATA frames / bytes | predicted GET / RES / radio | measured GET / RES / radio |
|---|---|---:|---:|---:|---:|
| 139 | A (id 1) | 81 / 37408 | 72 / 33232 | 196 / 3 / 42271 | 197 / 3 / 37969 |
| 139 | C (id 2) | 71 / 32768 | 73 / 33696 | 192 / 5 / 37425 | 195 / 5 / 38439 |
| 139 | B (id 3) | 144 / 66560 | 144 / 66560 | 395 / 5 / 76039 | 395 / 5 / 76039 |
| 594 | A (id 1) | 81 / 37408 | 72 / 33232 | 205 / 3 / 42433 | 202 / 3 / 38059 |
| 594 | C (id 2) | 71 / 32768 | 74 / 33984 | 203 / 5 / 37623 | 204 / 5 / 38905 |
| 594 | B (id 3) | 144 / 66560 | 144 / 66560 | 397 / 5 / 76075 | 397 / 5 / 76075 |

The sp17 predictor's extra frames on A are ten repeated 464-byte DATA frames
(the cut repeat at offset 13920/15776 plus nine more at offsets 14384..18096 /
16240..19952, `37408 = 32768 + 10*464`); the run has only the cut repeat,
`33232 = 32768 + 464`.  On C the sp17 predictor has no repeat at all, while the
run has retry-crossing repeats (`33696 = 32768 + 2*464` at 139, and
`33984 = 32768 + 2*464 + 288` at 594).  B agrees on both seeds.

## Seed 139: full account from the log

Draw: `a=1 b=3 c=2 cut_a_pct=42 cut_b_ms=148 cut_c_ms=3 lost_get=19 id_downgrade=160 id_minus_one=54`, image id 7.

| station | role | DATA frames / data bytes | DATA incl. 16 B/frame | GET frames / bytes | RESULT frames / bytes | total |
|---|---|---:|---:|---:|---:|---:|
| id 1 | A | 72 / 33232 | 34384 | 197 / 3546 | 3 / 39 | **37969** |
| id 2 | C | 73 / 33696 | 34864 | 195 / 3510 | 5 / 65 | **38439** |
| id 3 | B | 144 / 66560 | 68864 | 395 / 7110 | 5 / 65 | **76039** |

The check reads `37969 of 52428`, `38439 of 52428`, `76039 of 106496`, and
`power lost at offset 13920, resumed at 13920; 33232 of 49152 bytes of DATA`.
The three totals are the frame sums above.

- A repeats: DATA off 13920 twice, `GW t=18014000 tx DATA st=1 id=7 off=13920`
  (before the cut) and `GW t=22014000 tx DATA st=1 id=7 off=13920` (after resume).
  Exactly the cut repeat; no other DATA repeat.
- C repeats (retry crossings): DATA off 2320 twice at `GW t=4009000` and
  `GW t=4107000`; DATA off 3712 twice at `GW t=6058000` and `GW t=6209000`.
- GET repeats: 197/195/395 GETs for 71/71/144 distinct offsets; one lost GET per
  station: `GW t=5106000 LOST st=1 off=4176`, `GW t=5204000 LOST st=2 off=3712`,
  `GW t=25173000 LOST st=3 off=2320` (`main.c:681-684`); the rest are 300 ms
  retries.  RESULT: 3/5/5, all distinct (e.g. `GW t=71368000 rx RESULT st=3
  id=160 code=2`, `GW t=71530000 rx RESULT st=2 id=163 code=4`).

## Seed 594: full account from the log

Draw: `a=1 b=3 c=2 cut_a_pct=47 cut_b_ms=81 cut_c_ms=13 lost_get=19 id_downgrade=169 id_minus_one=195`, image id 61.

| station | role | DATA frames / data bytes | DATA incl. 16 B/frame | GET frames / bytes | RESULT frames / bytes | total |
|---|---|---:|---:|---:|---:|---:|
| id 1 | A | 72 / 33232 | 34384 | 202 / 3636 | 3 / 39 | **38059** |
| id 2 | C | 74 / 33984 | 35168 | 204 / 3672 | 5 / 65 | **38905** |
| id 3 | B | 144 / 66560 | 68864 | 397 / 7146 | 5 / 65 | **76075** |

The check reads `38059 of 52428`, `38905 of 52428`, `76075 of 106496`, and
`power lost at offset 15776, resumed at 15776; 33232 of 49152 bytes of DATA`.

- A repeats: DATA off 15776 twice, `GW t=20015000 tx DATA st=1 id=61 off=15776`
  and `GW t=22016000 tx DATA st=1 id=61 off=15776`; no other A DATA repeat.
  The following A DATA frames are each sent once: 16240 at `t=22217000`, 16704
  at `t=23126000`, 17168 at `t=24078000`, 17632 at `t=25018000`, 18096 at
  `t=26018000`, 18560 at `t=27018000`, 19024 at `t=27180000`, 19488 at
  `t=28128000`, 19952 at `t=29079000`.
- C repeats (retry crossings): DATA off 2320 twice (`t=4009000`, `t=4107000`),
  off 3712 twice (`t=6058000`, `t=6209000`), off 32480 twice (`len=288`,
  `t=49136000`, `t=50087000`).
- GET repeats: 202/204/397 GETs for 71/74/144 distinct offsets; lost GETs:
  `GW t=5106000 LOST st=1 off=4176`, `GW t=5204000 LOST st=2 off=3712`,
  `GW t=25176000 LOST st=3 off=2320`.

## Where the predictor parts from the run, and the code that decides it

The sp17 error is the nine extra A DATA repeats after the power cut on both
seeds.  They are not a different protocol path: they come from the predictor's
retry phase, which it took from a 12 ms slot-erase delay instead of the 4 ms
the run shows.  In sp17 `ERASE_DELAY=12` delayed every station's first GET and
shifted the 300 ms retry grid by a few ms; on seeds 139/594 the phase made a
retry GET for offset `off` fire just before the DATA for `off` started.

The real run does not make that retry:

- The station sends a retry only when `sess.active && !radio_tx_pending() &&
  now_us >= sess.last_tx_us + RETRY_US` with `RETRY_US 300000u`
  (`reference/firmware/src/ota_agent.c:14,286-293`).  On every DATA it accepts,
  `handle_data` advances `sess.offset = new_off` and resets the timer with
  `sess.last_tx_us = radio_now_us(); send_get(sess.offset);`
  (`ota_agent.c:233,258-259`).
- Seed 139 log: `GW t=22014000 tx DATA st=1 id=7 off=13920`, then
  `GW t=22062000 rx GET st=1 id=7 off=14384`, then
  `GW t=22215000 tx DATA st=1 id=7 off=14384`, then
  `GW t=22263000 rx GET st=1 id=7 off=14848`.  The next DATA starts 201 ms
  after the previous one, inside `RETRY_US` (300 ms).  There is no retry GET
  for 14384 or 14848 at all; the station had already queued the new offset.
  Seed 594 shows the same sequence: `GW t=22016000 tx DATA st=1 id=61
  off=15776`, `GW t=22064000 rx GET st=1 id=61 off=16240`,
  `GW t=22217000 tx DATA st=1 id=61 off=16240`, `GW t=22265000 rx GET st=1
  id=61 off=16704`; the next DATA off 16240 starts 201 ms after the previous
  one, and offset 16240 is never retried; offset 16704 is retried at
  `t=22520000` and `t=22820000`, both before its DATA leaves at `t=23126000`,
  so the gateway dedups them (`!ans_sent`, `main.c:688-690`) and sends it once.
- If a retry GET *is* already queued, `radio_queue_frame` refuses the new GET
  while a GET is pending (`trusted/station/app/src/radio.c:125-130`); the stale
  GET then leaves the radio.  The gateway accepts a repeated GET for the same
  `(id, off)` only while `!st->ans_sent` (`main.c:688-690`); `ans_sent` is set
  by `mark_data_sent` after the DATA frame has been sent (`main.c:413-432,
  486`), so a stale GET that arrives after the DATA leaves is answered with a
  second DATA.  The station drops that copy because its offset has moved:
  `if (!sess.active || image_id != sess.image_id || offset != sess.offset)
  return;` (`ota_agent.c:221-222`).
- When the stale GET and the new GET both reach the gateway before it answers,
  the second overwrites `st->get / st->got_get` (`main.c:692-699`) and only one
  DATA is sent.  The run shows that at seed 139: `GW t=23173000 rx GET st=1
  id=7 off=14848` and `GW t=23173000 rx GET st=1 id=7 off=15312`, with
  `GW t=24076000 tx DATA st=1 id=7 off=15312` (no second DATA for 14848).
- The missing C repeats in sp17 are the reverse side of the same phase: the run
  has C's retry crossing at offsets 2320/3712 (and 32480 at seed 594), visible
  as two `tx DATA st=2` lines for each offset with the same length; sp17's
  phase made those retries arrive before the preceding DATA left the gateway.
  The predictor now follows the measured 4 ms erase delay (log `t=1000000`
  OFFER and `DRV t=1004040 ERASE`; `ERASE_DELAY=4`) and the Zephyr `k_sleep`
  `ticks+1` tick duration (`dur_ms_for_len` = `(ticks+2)//2`, 49 ms for a
  480-byte DATA frame, matching `t=1015000 -> 1064000 -> 1113000`), so the
  A repeat cascade is gone on both seeds.