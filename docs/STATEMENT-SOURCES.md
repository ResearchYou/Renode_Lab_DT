# Statement sources (w237 / lk08)

Sources: `SPEC.md` is `~/Renode_Lab_DT-factory/factory/plans/meterlink/SPEC.md`; `link.py` is
`trusted/model/link.py`; `checks.py` is `trusted/tools/checks.py`; run ids are under
`~/lab-runs/lk07/` or the measured tables named in `docs/MEASUREMENTS.md`. Status is `same` or
the difference. Sentences and numbers that appear in both statements are listed once; level 2
adds the rows marked `2`.

## Rule sentences

| Rule | Statement sentence (short) | Source | Status |
|---|---|---|---|
| L1 R1 | Every frame you send is well formed ... your address | SPEC.md:145 | same; added frame fields 4..68 and 0..64 from SPEC.md:114-116 |
| L1 R2 | connect accepted with its two bytes, numbers 0, also when a connection is still open; disconnect accepted | SPEC.md:146; link.py:525-535 | same; accepted bytes from SPEC.md:129-130; reset at connect from link.py:529-534 |
| L1 R3 | without a connection, information or ready is refused | SPEC.md:147 | same |
| L1 R4 | request answered with the value read after it | SPEC.md:148 | same; short only at L1 from SPEC.md:213-218 and 32-33 |
| L1 R5 | request parts acknowledged with ready; last part may be acknowledged by the answer's R; answered when whole | SPEC.md:149; link.py:907-914,980-981 | changed at lk15: evaluate accepts the answer's R and an extra ready; model Node sends ready only when not rr_always (link.py:577-580,589-590) |
| L1 R6 | frames carry R and S, counted from 0 | SPEC.md:150 | same |
| L1 R7 | damaged, cut and foreign frames draw nothing, cost nothing | SPEC.md:151 | same |
| 2 R8 | no information field longer than announced; fields of 16 bytes or more expected, smaller not judged | SPEC.md:152 | changed at lk15 (D5); largest information field, in bytes (D3) |
| 2 R9 | never more than window frames unacknowledged | SPEC.md:153 | same |
| 2 R10 | while window open and more to send, send at once, 25 ms | SPEC.md:154 | same; measured from last byte of request or ack to last byte of burst, from link.py:862,882 |
| 2 R11 | after not ready send no information until ready | SPEC.md:155 | same |
| 2 R12 | on that ready send again at once everything from its R | SPEC.md:156 | same |
| 2 R13 | unacknowledged for 200 ms, timer restarted on send and forward ack, stopped while not ready; send all again from oldest; accepted 150 to 350 ms | SPEC.md:157 | same; accepted range from link.py:32 and 963 |
| 1/2 R14 | repeated request frame answered ready only, no new ml_reg_read | SPEC.md:158; SPEC-DELTA-lk13.md:54-58 | changed at lk13/lk15: now both levels; READ checked in link.py:883-885 and evaluate tests once |
| 1/2 R15 | good frame is right check and your address, any kind; 2 s without one ends the connection; long silence probe refused, short silence served; silent by 2.8 s | SPEC.md:159; SPEC-DELTA-lk13.md:11-13; link.py:27,33,38-39 | changed at lk13/lk15: now both levels; text of D2 (silences, good frame, 2.8 s) |

## Numbers and constants

| Where | Number | Source | Status |
|---|---|---|---|
| both frame | flags `7E`, escape `7D`, stuffing `7D 5E` / `7D 5D` | SPEC.md:114-116; link.py:20 | same |
| both frame | 0..64 bytes information; 4..68 bytes between flags | SPEC.md:114-116; link.py:25 (BODY_MAX 68) | same |
| both CRC | polynomial `0x1021`, reflected `0x8408`, start `0xFFFF`, final XOR `0xFFFF` | SPEC.md:119-120; link.py:21 | same |
| both CRC | check of `123456789` is `906E` | SPEC.md:120-121; link.py:21,61 | same |
| both control | connect `93`, disconnect `53`, accepted `73`, refused `1F`, ready `01`, not ready `05` | SPEC.md:123-133; link.py:22-23 | same |
| both messages | read `01 02 reg_hi reg_lo`, answer `81 reg_hi reg_lo len_hi len_lo` | SPEC.md:135-137; link.py:24 | same |
| both E1 | `31..39` -> `906E` | SPEC.md:397; link.py:21,61 | same |
| both E2 | `7e 21 00 01 02 10 7d 5e af d0 7e` | SPEC.md:398; link.py:75 | same |
| both E3 | connect `...93 04 30 c8 5f...`, accepted `...73 04 30 69 56...` | SPEC.md:398; link.py:75 | same; window 4, field 48, address 21 from SPEC.md:398 |
| both E4 | request `...01 02 10 42 40 2b...`, answer `...81 10 42 00 04 de ad be ef 90 02...` | SPEC.md:397-401; link.py:75,117 | same; constructed with link.build, value `deadbeef` chosen |
| both E5 | two request frames with ready `7e 21 21 27 05 7e` between | SPEC.md:398-401; link.py:75,121 | same; constructed with link.ctrl_i/ctrl_s |
| both limits | answer 100 ms (R2, R3, R4, R5, R12) | SPEC.md:146-156; link.py:29,31 | same; R12 uses V_RESUME 100 ms, same value |
| 2 limits | window filled 25 ms (R10) | SPEC.md:154; link.py:30 | same |
| 2 limits | resend after 200 ms; accepted 150 to 350 ms (R13) | SPEC.md:157,169; link.py:26,32 | same |
| 2 limits | 2 s without a good frame; silent by 2.8 s (R15) | SPEC.md:159,169; link.py:27,33 | same |
| 1/2 plan | short silence 1.0 to 1.4 s; long silence 3.1 to 3.5 s | link.py:38-39; SPEC-DELTA-lk13.md:29 | same; short silence now in both plans |
| 1 run | simulates 13.4 to 14.7 s | SPEC-DELTA-lk13.md:47-48; docs/lk13-prediction.md:77 | new at lk15; old 8 s was on the old plan |
| 1 process | about @@CPU1@@ s waiting, about @@CPU1POLL@@ s polling | docs/MEASUREMENTS.md lk07-ref-l1-20; placeholder | must be measured on the new image (D1); old 6 s / 18 s were on the old plan |
| both registers | short 4 to 8 bytes (L2 adds long 200 to 900) | SPEC.md:185-186 | same |
| both control | R and S modulo 8 | SPEC.md:123; link.py:117-123 | same |
| L2 | 20 of 20 checks pass; 0 of 20 red checks | SPEC.md: none; run lk07-batch-l2 (docs/MEASUREMENTS.md table) | measured table, lk08 T6 |
| L2 | baseline 2 of 44, untouched starter stops at host-tests | run lk07-review-l2 (docs/MEASUREMENTS.md) | same as measurements |
| L2 | sequence red until R15; request after long silence refused | link.py:852-855,921-923; SPEC.md:159 | same |
| both points | L1 27, L2 44 | checks.py:20-36; scenario.yaml `checks`; SPEC-DELTA-lk13.md:59 | changed at lk15: L1 27 (once 2 + idle-end 3); L2 44; SPEC.md:229 says 21 / 43 because it omits trusted-inputs weight 1 |
| both process | stopped after 40 s processor time | grade.py:56 (CPU_BUDGET_S); run lk07-review-l1/l2 | difference from SPEC.md:259 ("budget is not named here"): step 4 set 40 s |
| both process | never-sleeping stopped at about a tenth of L2 plan, fails run-completes | run lk07-spin-l2 (3.1 s of 34.3 s; docs/MEASUREMENTS.md) | same |
| both free | poll up to 10 ms | SPEC.md:176-177 | same |
| 2 free | fields from 16 up to announced; time-out about 170 to 300 ms; idle timer or periodic look | SPEC.md:178-182 | same |
| both E6 (2) | step 2 read; register 1281 len 620; window 2, field 33; frames S=1..4, drop S=3, repeat after 200 ms | run ref-s1 (`~/lab-runs/lk07/review-l2/output/output/rows/ref-s1/reader.log`); tests/data/statement/l2s1-ref.reader.log.gz | same; quoted lines match the flown log in order |

## Non-rule sentences

| Statement sentence (short) | Source | Status |
|---|---|---|
| story: meter, service port, inspector reader, buffer, bad cable, walk away | SPEC.md:10-20 | same, shortened |
| statement is the standard; style of HDLC; conformance to none | SPEC.md:14-16 | same |
| what the twin cannot see | SPEC.md:59-62 | same, almost verbatim |
| checks ids, titles and weights | checks.py:20-36; scenario.yaml `checks` | same |
| red build or host-tests ends the run, rest not run | scenario.yaml baseline comment; SPEC.md:44-45; grade.py participant_steps | same |
| run instructions and reader.log line format | renode/README.md; SPEC.md:98-105; grade.py | same |
| free design choices | SPEC.md:176-182 | same |
| starter is level 1 solution with TODO(level 2) | SPEC.md:32-33; docs/REFERENCE.md | same |
| level 2 starter passes/fails lists | docs/MEASUREMENTS.md run-anyway table (lk07-batch-l2) | same |

## OPEN

- SPEC.md:229 says level 1 sums to 21 points and level 2 to 43; `checks.py` TABLE plus the
  `trusted-inputs` check weight 1 and the flown reports give 22 and 44 on the old plan and
  27 and 44 on the new plan (once 2, idle-end 3). The statements give 27 and 44; SPEC unchanged.
- The level 2 starter red list in the statement is the model's (docs/lk13-prediction.md:100-111,
  20 seeds); the reviewer replaces it with the measured sentence after the new image. Graded
  starter stays 2 of 44. The two CPU numbers are `@@CPU1@@` and `@@CPU1POLL@@` until measured.
- SPEC.md:259 says the processor budget "is not named here"; the statements name 40 s because
  `grade.py` CPU_BUDGET_S is 40 at both levels and the brief requires the sentence. SPEC unchanged.
- The words "marks" for the 13 + 2 `TODO(level 2)` comments are from docs/MEASUREMENTS.md; the
  statement does not give the counts.

## Added at the review

| Sentence | Source | Same? |
|---|---|---|
| a level 1 run needs about 6 s of processor time, about 18 s with firmware that never sleeps | docs/MEASUREMENTS.md: `lk07-ref-l1-20` 6.03..6.18 s; never-sleeping 17.55..19.24 s over six runs | same |
| at level 2 never-sleeping firmware is stopped and fails `run-completes` | `lk07-review-l2` `spin-s1`, `spin-s2` | same |
| a run simulates about 8 s (level 1), 31 to 37 s (level 2) | SPEC.md section 8; flown: 7.7..7.9 s and 32.9..34.3 s on seeds 1 to 20 | same |
| address, registers, values, faults and times are drawn again in every run | `grade.py:210` (`secrets.randbelow`), `link.draw` | same |
| `READ <reg> <serial> <len>` | `ReaderPeer.cs:14` and `:137` | the worker's draft had `<n>` |
| damaged, cut, foreign frame (Terms) | SPEC.md section 3, "A frame"; `link.NOISE` = badfcs, foreign, cut | same |
| E6 marks the lines it leaves out | `tests/data/statement/l2s1-ref.reader.log.gz` | the draft quoted five lines of a 37-byte frame as if it were whole |

Removed at the review: "the IDE panel shows `report.html` from there" (no source in the tree), and
level 1's sentence that never-sleeping firmware is stopped at a tenth of level 2's plan (true of level 2
only; level 1 now gives its own two numbers).

## Added at lk12 (D1 function contracts)

| Statement sentence (short) | Source | Same? |
|---|---|---|
| both pure-function tables: `ml_fcs(p, n)` the check over n bytes; `ml_build(out, ...)` whole frame, both flags, length; `ml_rx_byte(rx, byte, out)` true on the byte that completes a good frame, any address, check address in `ml_run` | `firmware/include/meterlink.h:28-33`; `trusted/model/link.py:52-114`; `firmware/src/ml_frame.c` head comment | new at lk12 (D1); same in both statements and the head comment of the two given `ml_frame.c` |
| level 2 table rows: `ml_may_send(vs, va, window)` fewer than window unacknowledged, vs next send and va oldest unacknowledged, both 0 to 7; `ml_acked(nr, va, vs)` newly acknowledged, 0 for a number never sent | `firmware/include/meterlink.h:32-33`; `trusted/model/link.py:138-145`; `levels/2/firmware/src/ml_frame.c` head comment | new at lk12 (D1); same in the level 2 statement and head comment |
| level 1 "Your pure functions, tested on the host: ..." | level 2 statement sentence, same wording | changed at lk12 only to give the D1 table the same sentence in both statements |

## Added at lk15 (statements, hints, documents)

| Statement sentence (short) | Source | Same? |
|---|---|---|
| HDLC expanded to High-Level Data Link Control (HDLC); check is the frame check sequence (FCS) | D3 of the lk15 brief; link.py:20-21; both statements | new at lk15 |
| N(S), N(R) in the control bits; ready (RR), not ready (RNR) labelled in the control table | D3; link.py:117-123; both statements | new at lk15 |
| R2 resets both numbers at a connect also when a connection is still open | link.py:525-535,859-861; D3 | new at lk15 |
| R15 good frame definition; long-quiet probe refused; short silence served; nothing after 2.8 s | D2; link.py:27,33,38-39,793-797,852-858,973-974 | new at lk15; replaced the old unclear check text |
| R8 fields of 16 bytes or more expected, smaller not judged; largest information field in bytes | D5; D3; link.py:991-994 | changed at lk15 |
| level 2 answer can be longer than 255 bytes; offset needs more than 8 bits | D5; link.py:209,591 | new at lk15 |
| level 2 starter model red/green sentence (20 seeds) | D5; docs/lk13-prediction.md:100-111 | model predicted, to replace by measured sentence |
| hints symptom-first; level 1 drops check-value and half-request hints, adds R14/R15 | D7; docs/lk13-prediction.md rows; docs/HINT-ROWS.md flown rows | new at lk15 |
| scenario run length level 1 13.4..14.7 s; three connections, ten short reads, two probes, one dup, short and long silence | D8; docs/SPEC-DELTA-lk13.md:20-48; docs/lk13-prediction.md:77 | new at lk15; measured range from the model on seeds 1..1000 and 50001..51000 |
| why R14/R15 moved to level 1: first round six of six on the first judged run, without a hint | D8 | new at lk15 |
