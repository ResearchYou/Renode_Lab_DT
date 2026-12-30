# Statement sources (w246 / mp09)

Sources: `SPEC.md` is `~/Renode_Lab_DT-factory/factory/plans/medpanel/SPEC.md`; `panel.py` is
`trusted/model/panel.py`; `mp_pure.h` and `medpanel.h` are under `firmware/include/`; run ids are
under `~/lab-runs/mp08/` or the measured tables named in `docs/MEASUREMENTS.md`; `grade.py` is
`trusted/tools/grade.py`. Status is `same` or the difference. Sentences in both statements are
listed once unless their wording differs; level 2 rows are marked `2`.

## Rule sentences

|Rule|Statement sentence (short)|Source|Status|
|---|---|---|---|
|L1 R1|set rate moves by decoded quarter steps times current step, bounce not counted, during alarm; 500 ms from last gross edge; `encoder`|SPEC.md:166; panel.py:37,448-450,1048-1078|same; event "last gross edge to +500 ms" from panel.py:1060|
|L1 R2|row 0 shows set rate and measured flow; 500 ms from plant S change; `status`|SPEC.md:167; panel.py:37,1084-1101|same|
|L1 R3|row 1 shows each raw condition, highest priority, `ALARM NONE`, clears; 400 ms; `alarm`, `priority`|SPEC.md:168; panel.py:38,1120-1171|same; overlap 400 ms from panel.py:1157-1162|
|L1 R4|quadrature, debounce, truth table, priority pass host suite; exact; `host-tests`|SPEC.md:169; panel.py:64-100|same|
|L1 R15|push toggles step 1/10 mL/h per quarter step, bounce not double, turn uses step; 500 ms; `step`, `encoder`|SPEC.md:180; panel.py:46,619-625,1031-1078|same|
|2 R1|as L1 R1 plus turn during alarm neither acknowledges nor silences|SPEC.md:166,161-162; panel.py:1056-1078|same|
|2 R2|as L1 R2|SPEC.md:167; panel.py:1084-1101|same|
|2 R3|row 1 shows highest-priority annunciated condition or `ALARM NONE`; 400 ms plant, 500 ms ack; `priority`|SPEC.md:168,171; panel.py:1222-1238|same; wording follows entry in checks.py:27|
|2 R4|as L1 R4|SPEC.md:169; panel.py:64-100|same|
|2 R5|active onset shown and buzzer ON; 400 ms from crossing incl. 100 ms; `onset`|SPEC.md:170; panel.py:38,1184-1219|same|
|2 R6|highest annunciated priority, next after acknowledge; 400/500 ms; `priority`|SPEC.md:171; panel.py:1222-1238|same|
|2 R7|hover no chatter; spike < 100 ms nothing; exact; `hysteresis`, `spike`|SPEC.md:172; panel.py:1244-1292|same; 1 s after spike from panel.py:1280; 500 ms hover-off from panel.py:1247-1255|
|2 R8|cleared condition stays annunciated until ack, leaves; 500 ms; `latch`|SPEC.md:173; panel.py:1296-1315|same|
|2 R9|acknowledge clears all latches, active stays until clears; 500 ms; `ack`|SPEC.md:174; panel.py:1317-1341|same|
|2 R10|silence mutes buzzer 500 ms, muted at 1.5 s, display/lamp show, restart on press; 500 ms / at 1.5 s; `silence`|SPEC.md:175,147-150; panel.py:39-40,1345-1382|same; row 1/LAMP sampled at press+1.4 s from panel.py:1366-1372|
|2 R11|re-sound after 2.0 s by 2.8 s; ON in [press+1.5 s, press+2.8 s]; `resound`|SPEC.md:176; panel.py:39-41,1373-1378|same|
|2 R12|buzzer toggles at half-period H/M/L with edges within 25 %, starts ON, off when none/silenced; 75..125 %; `buzzer`|SPEC.md:177,150-152; panel.py:42,1390-1423|same; 0.75/1.25 from panel.py:1409-1410|
|2 R13|lamp on when anything annunciated, off when none; 500 ms; `lamp`|SPEC.md:178,152-153; panel.py:1429-1446|same|
|2 R14|stamps every 100 ms, END at plan end, exit 0, marker; exact; `run-completes`|SPEC.md:179,285-289; panel.py:32,846-847; grade.py:153-174|same|
|2 R15|as L1 R15|SPEC.md:180; panel.py:46,619-625,1031-1078|same|

## Numbers and constants

|Where|Number|Source|Status|
|---|---|---|---|
|both conditions|trip 450/400 mmHg, 70/40 uL, 30/45 mL, 15/25 %|SPEC.md:130-135; panel.py:23-24|same; inclusive >=/<= from panel.py:92 and panel.py:685-689|
|both conditions|priority H,H,M,L; tie order OCCLUSION, AIR, RESERVOIR, BATTERY|SPEC.md:130-135,140; panel.py:25-28,95-103|same|
|both conditions|condition indexes 0..3; four conditions|SPEC.md:447; panel.py:20|same|
|both display|24 columns; 3/3/2 digits, 22 + 2 spaces; 24 rows start spaces|SPEC.md:153-157; panel.py:47,105-111|same|
|both display|row 0 columns 0-23; row 1 columns 0-23; names OCCLUSION/AIR/RESERVOIR/BATTERY|SPEC.md:104-108,153-157; panel.py:27-28,48-49,105-111|same|
|both inputs|PC0..PC4: A bit 0, B bit 1, silence bit 2, ack bit 3, push bit 4|SPEC.md:83-85,431; medpanel.h:17; TRUSTED.md pins table|same|
|both pure|30 ms / 30000 us stable window; accepted at 30000 us; 5 to 20 ms bounce; 1 to 4 key closures|mp_pure.h:10-15; panel.py:34-35; SPEC.md:110-122|same|
|both pure|states 0,2,3,1,0; +1/-1/0; both lines at once 0; -1 none active|mp_pure.h:17-24; panel.py:60-73,95-103|same|
|both pure|trip at value true: 450/449, 30/31, 70, 15|mp_pure.h:21-23; panel.py:90-92; SPEC.md:452-454|same|
|both rate|start 60 mL/h; 10 to 250 mL/h clamped; step 1 or 10 mL/h; 16 quarter steps, 4 detents|SPEC.md:158-161,457; panel.py:44-46,66-72|same; units added (SPEC.md:158 gives no unit for range)|
|both host|21 host cases|firmware/tests/test_pure.c; docs/TRUSTED.md:95-100|same|
|both points|L1 17 points (9 checks), L2 36 points (17 checks)|checks.py:19-43; scenario.yaml `checks`; MEASUREMENTS.md reference rows 17/17 and 36/36|difference from SPEC.md:265-266 (16/35): SPEC omits trusted-inputs weight 1|
|both reading|order build, host-tests, ...|SPEC.md:267-269|difference: SPEC order omits `alarm` (L1) and `trusted-inputs`; statements list those where the table places them|
|both loop|10 to 20 ms well inside; 5, 10 or 20 ms polling; 5 ms/50 ms windows; 1.8 to 2.3 s silence|SPEC.md:192-193,196-205|same; 20 ms and 1.8-2.3 s are free-choice bounds, not model limits|
|both process|80 s processor time; never-sleeping stopped before half plan; fails `run-completes`|grade.py:54; MEASUREMENTS.md budgets and never-sleeping rows (mp08-spin-l1/l2)|difference from SPEC.md:285-289 ("budget ... step 4 measures it"): step 4 set 80 s|
|both time|500 us tick; 100 ms STAMP; 20.7 s plan|TICK panel.py:31; STAMP panel.py:32; MEASUREMENTS.md section 4; SPEC.md:209|same; 20.7 s from section 4 and run panel logs|
|both timer|400 ms alarm limit; 500 ms display/keys limit|panel.py:37-38; SPEC.md:164-180|same|
|2 min dur|100 ms both edges|SPEC.md:140-143; panel.py:33,681|same|
|2 silence|2.0 s named; muted at 1.5 s; re-sound by 2.8 s|SPEC.md:147-150,175-176; panel.py:39-41|same|
|2 buzzer|half-period H 100 ms, M 250 ms, L 500 ms; 25 %, 75..125 %|SPEC.md:150-152,177; panel.py:42,1409-1410|same|
|2 buzzer|2 edges per priority; 4 priority stretches; 8 hovers; 4 spikes; 4 onsets; 4 ack; 1 silence; 1 resound; 3 lamp instants|SPEC.md:248-263; panel.py:1219,1238,1277,1292,1341,1382,1384,1428,1446|same|
|2 starter|0 of 20 on the nine red checks; all 20 on the eight green checks|MEASUREMENTS.md MP_RUN_ANYWAY table (run mp08-anyway-l2)|same|
|2 examples|E5/E6 log lines|tests/data/statement/l2s1-ref.panel.log.gz (mp08/final-l2 row d-l2-s1)|same; copied lines in file order|

## Other statement sentences

|Sentence|Source|Status|
|---|---|---|
|statement is the standard; lab's rules; claims conformance to no medical-device standard; unsaid not graded|SPEC.md:14-16; SCENARIO_CONTRACT.md section 2|same|
|alarm row raw condition, no memory, no sound, no lamp (L1)|SPEC.md:35-39,574-576; panel.py CHECKS1|same|
|level 2 starter working L1 with `TODO(level 2)` marks (L2)|levels/2/firmware/src/medpanel.c; SPEC.md:39-41|same|
|free design choices incl. `mp_debounce_step` 30 ms contract and other debounce in `medpanel.c`|SPEC.md:196-205; mp_pure.h:10-15|same|
|what the twin cannot see|SPEC.md:68-72,525-527|same|
|panel.log line kinds and tags|TRUSTED.md log table; renode/README.md|same|
|report.html, panel.log, results.json under /workspace/output|renode/README.md:47-50; docker/scripts/entrypoint.sh|same|
|never-sleeping row fails run-completes|SPEC.md:74-75,285-289; MEASUREMENTS.md never-sleeping rows|same|

## OPEN

- `SPEC.md:456` display example `"ALARM H OCCLUSION        "` has 25 columns (8 trailing
  spaces); `panel.row1(0)` and `panel.py:105-111` give 24 columns (7 spaces). Statements use 24.
- `SPEC.md:265-266` says level 1 sums to 16 and level 2 to 35; the report counts
  `trusted-inputs` at weight 1 (17/36, `MEASUREMENTS.md` reference rows). Statements use 17/36.
- `SPEC.md:267-269` reading order omits `alarm` (level 1 only) and `trusted-inputs`; statements
  place them with the checks table order and keep the rest of SPEC's order.
- `SPEC.md:158` gives the set-rate range as `10..250` without a unit; statements write
  `10 mL/h to 250 mL/h` from `panel.py:45` and the display unit.