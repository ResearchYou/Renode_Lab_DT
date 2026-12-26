# sp17 accounting of the frame log

All counts below are from the measured reference runs under
`~/lab-runs/mg01/skycheck/p*/output/batch/reference@s<seed>/output/logs/n3.log` and
`driver.log`.  `check_skypatch.py:396-397` counts, for each station:

- DATA: `OVERHEAD + 5 + len = 11 + 5 + len = 16 + len` bytes per gateway `tx DATA`
  (the payload is `image_id` 1 + `offset` 4 + the 464 data bytes: `DATA_CHUNK_MAX 464u`,
  `trusted/gateway/src/main.c:71`, used at `:612-614`);
- GET: `11 + 7 = 18` bytes per gateway `rx GET`;
- RESULT: `11 + 2 = 13` bytes per gateway `rx RESULT`.

A bundle over all three stations uses a 1 s, 1,920-byte air window
(`trusted/gateway/src/main.c:58-60`), and the station retry interval is
`RETRY_US 300000u` (`reference/firmware/src/ota_agent.c:14`).

## Worst airtime row: seed 61002, station A (id 2), 39037 bytes of 52428

Draw: `a=2 b=3 c=1 cut_a_pct=57 lost_get=18 id_downgrade=180 id_minus_one=167`.

| frame kind at n3 | count | bytes each | bytes |
|---|---:|---:|---:|
| `tx DATA st=2` | 74 | 16 + len (73×464, 1 last frame 288) | 35344 |
| `rx GET st=2` | 203 | 18 | 3654 |
| `rx RESULT st=2` | 3 | 13 | 39 |
| **total** | | | **39037** |

The check's number is `sum(OVERHEAD+5+len)` 35344 + `203*18` 3654 + `3*13` 39 =
**39037** (`check_skypatch.py:393-399`).  The DATA for A's image is 34160 bytes,
of which 33232 is the image plus one cut repeat and 928 is two 464-byte repeats.

Repeats and what caused them:

- **DATA at offset 2320, sent twice at t=4009000 and t=4107000 (98 ms apart):
  a retry crossed a DATA in flight.**  The station retries the same offset after
  `RETRY_US 300000u` (`ota_agent.c:286-293`).  The gateway marks the answer sent
  only after its transmission sleep (`main.c:411-433`, `mark_data_sent` called at
  `:486`), and for a repeated GET the dedup only suppresses it while `!ans_sent`:
  `if (st->has_ans && st->ans_image == g.image_id && st->ans_offset == g.offset && !st->ans_sent) break;`
  (`main.c:688-691`).  Once the DATA has left, the repeated GET is accepted as a
  fresh request and queues a second DATA; the comment says so at `main.c:52-56`.
  The station drops the copy whose offset no longer matches:
  `if (!sess.active || image_id != sess.image_id || offset != sess.offset) return;` (`ota_agent.c:221`).
- **DATA at offset 6496, sent twice at t=10067000 and t=10170000: the same retry
  crossing** (`ota_agent.c:14,286-293`; `main.c:411-433,688-691`).
- **DATA at offset 19024, sent twice at t=28143000 (before the rebooted station
  can take it) and t=30077000 (after resume): the power cut.**  The witness cuts
  station A when the gateway receives a GET at or past `cut_a_pct`:
  `if st == C.A and image == C.V2 and not state["cut_a"] and off * 100 >= C.CUT_A_PCT * C.IMAGE_SIZE: state["cut_a"] = True; cut(st, "download")`
  (`trusted/tools/sp_witness.py:151-153`; `cut` resets the machine, `:125-128`).
  The gateway still answers the GET that triggered the cut, and the station's
  journal already holds offset 19024; after reboot the next offer resumes from
  `g_boot_state.ota_progress` (`ota_agent.c:172-176`, `:198-205`), so the gateway
  sends offset 19024 a second time.
- **GET repeats: 203 GET frames for 71 distinct offsets, 132 repeats.**  One is
  the lost GET at offset 3248 (`GW t=5106000 LOST st=2 off=3248`), caused by
  `if (image_of_wire(g.image_id) < SP_PLAN_IMAGES && ++st->gets == draw.lost_get) { ... break; }`
  (`main.c:681-685`), which gives no answer so the station retries after 300 ms.
  The other 131 repeats are the 300 ms retry while the station waits behind the
  gateway's shared air pacing (`ota_agent.c:286-293`; `main.c:58-60,65-71`).
- **RESULT: 3 frames**, one each for v2 code 0 (`id=214`, t=52328000), v0
  downgrade code 2 (`id=180`, t=73358000), v1-minus-one code 2 (`id=167`,
  t=73554000); none repeated.  Each is sent by `send_result` (`ota_agent.c:59-67`).

## Worst DATA row: seed 61019, station A (id 3), 34160 bytes of DATA (limit 49152)

Draw: `a=3 b=1 c=2 cut_a_pct=72 lost_get=11 id_downgrade=45 id_minus_one=129`.

| frame kind at n3 | count | bytes each | bytes |
|---|---:|---:|---:|
| `tx DATA st=3` | 74 | 16 + len (73×464, 1 last frame 288) | 35344 (data 34160) |
| `rx GET st=3` | 197 | 18 | 3546 |
| `rx RESULT st=3` | 3 | 13 | 39 |
| **total** | | | **38929** |

The `resume-after-cut` number is the DATA bytes alone, **34160**
(`check_skypatch.py:173-174,193`): 32768 bytes of image + 3×464 = 1392 bytes of
repeats.  The repeat DATA frames are:

- offset 7888, twice at t=10368000 and t=11121000: a retry crossed the DATA in
  flight (`ota_agent.c:14,286-293`; `main.c:411-433,688-691`);
- offset 10672, twice at t=14371000 and t=15065000: the same retry crossing;
- offset 23664, twice at t=35011000 and t=38139000: the power cut
  (`sp_witness.py:151-153`; `ota_agent.c:172-176,198-205`).

GET: 197 frames for 71 distinct offsets, 126 repeats; one lost GET at offset
2320 (`GW t=3153000 LOST st=3 off=2320`, `main.c:681-685`), the rest the 300 ms
retry `ota_agent.c:14,286-293` waiting on the paced gateway.  RESULT: 3 frames
(`id=28 code 0`, `id=45 code 2`, `id=129 code 2`).  The full airtime account is
35344 + 3546 + 39 = **38929**.

## Ordinary row: seed 61000 (all three stations)

Draw: `a=3 b=1 c=2 cut_a_pct=59 lost_get=16`.

| station | role | DATA frames / data bytes | DATA bytes incl. 16 | GET frames / bytes | RESULT frames / bytes | total |
|---|---|---:|---:|---:|---:|---:|
| id 1 | B | 144 / 66560 | 68864 | 390 / 7020 | 5 / 65 | **75949** |
| id 2 | C | 71 / 32768 | 33904 | 197 / 3546 | 5 / 65 | **37515** |
| id 3 | A | 72 / 33232 | 34384 | 196 / 3528 | 3 / 39 | **37951** |

Checks read `75949 of 106496`, `37515 of 52428`, `37951 of 52428`; each total
is the three frame sums.  Repeats:

- A (id 3): DATA offset 19488 twice at t=27014000 and t=30063000, the cut repeat
  (`sp_witness.py:151-153`); 196 GET for 71 distinct offsets (125 repeats), one
  lost GET at offset 3248 (`GW t=4417000 LOST st=3 off=3248`,
  `main.c:681-685`).  3 RESULT frames.
- B (id 1): 144 DATA frames for two images (v2-bad 73 frames, genuine v2 71),
  no DATA repeats; 390 GET for 144 distinct offsets (246 repeats), lost GET at
  offset 1856 (`GW t=24432000 LOST st=1 off=1856`); 5 RESULT frames (forged code
  1, v2 code 0, v0 code 2, minus-one code 2, v2-bad code 0).
- C (id 2): 71 DATA frames, no DATA repeats; 197 GET, 74 distinct offsets (71 v2
  plus the 3 truncated-image GETs), 123 repeats, lost GET at offset 3712
  (`GW t=4202000 LOST st=2 off=3712`); 5 RESULT frames (wrong-slot code 3, v2
  code 0, v0 code 2, truncated code 4, minus-one code 2).

No retry crossing occurred in row 61000; its only DATA repeat is the cut.
