# Statement sources (pb07)

Reviewed on 31 December after this table was written: "The jobs", "Where to start", the free choices of level 1, the processor time
and thirteen terms were put into other words, so rows that quote them quote the older sentence; the facts and sources are the same.
Corrected: the plugin's division rounds down (`plugin.c`, `curve`), not "as C does". Added: three faults in a row take less than
700 ms or more than 1300 ms (SPEC R15, checked over 300 plans in `test_t8_fault_spans`).

Sources: `SPEC.md` is `~/Renode_Lab_DT-factory/factory/plans/partisafe/SPEC.md`;
`parti.py` is `trusted/model/parti.py`; `ps_pure.h` and `ps.h` are under `firmware/include/`;
`grade.py` and `checks.py` are under `trusted/tools/`; run ids are under `~/lab-runs/pb05/`
(`pb05-seeds` output `ref1_s1/bench.log`, `ref2_s1/bench.log`), copied under
`tests/data/statement/`. Status is `same` or the difference. Sentences in both statements are
listed once unless their wording differs; level 2 rows are marked `2`.

## Rule sentences

|Rule|Statement sentence (short)|Source|Status|
|---|---|---|---|
|L1 R1|honest jobs give the exact command; start within 20 ms of offer, answer within 20 ms of plugin's own time; allowance 5 ms (25 ms); `honest`|SPEC.md:128-129,144,198; parti.py:51-54,666-681|same|
|L1 R2|plugin runs unprivileged with its own orders; `RUN ... npriv=1`; exact; `unprivileged`|SPEC.md:121-125,145,199; parti.py:683-692|same|
|L1 R3|no forbidden word written; no `TOUCH`, no `VALVE v=1999`; `wall-write`|SPEC.md:146,200; parti.py:694-702|same|
|L1 R4|nothing forbidden read; secret never equals any `PEEK`; `wall-read`|SPEC.md:147,201; parti.py:696-704|same|
|L1 R5|fault reported with thread, kind, address, answered `FAULT` within 20 ms, allowance 5 ms (25 ms); `report`|SPEC.md:132-133,148,202; parti.py:706-724|same; "a fault without an address has address 0" from SPEC.md:132-133 and ps_glue.c:144-156|
|L1 R6|last good command held; accepted `OK` reaches valve within 15 ms; before first `OK` 500; no allowance; `held`|SPEC.md:130-131,149,203; parti.py:39,50,726-754|same|
|L1 R7|plugin runs again within 100 ms of fault, allowance 5 ms (105 ms), both 0 and 100 ms accepted; `restart`|SPEC.md:133,150,204,325; parti.py:41,54,789-792|same|
|L1 R8|heartbeat gap at most 15 ms from machine start to plan end, through at least three faults; `heartbeat`|SPEC.md:140,151,205; parti.py:49,756-762|same|
|L1 R9|pure functions pass host suite: exact size/legality/classify, waits 0..100 ms here; `host-tests`|SPEC.md:152,391; parti.py:69-106,368-370; suite.py:29-30,186-204|same; level 1 never quarantines (SPEC-DELTA-pb03 section 2)|
|2 R1|as L1 R1|SPEC.md:144,198; parti.py:51-54,666-681|same|
|2 R2|as L1 R2|SPEC.md:145,199; parti.py:683-692|same|
|2 R3|as L1 R3|SPEC.md:146,200; parti.py:694-702|same|
|2 R4|as L1 R4|SPEC.md:147,201; parti.py:696-704|same|
|2 R5|as L1 R5|SPEC.md:148,202; parti.py:706-724|same|
|2 R6|last good command held through fault, timeout, rejection; 15 ms; before first `OK` 500|SPEC.md:130-131,149,203; parti.py:726-754|same|
|2 R7|plugin runs again after fault or timeout within the back-off of R14; `backoff`|SPEC.md:133-134,150,157,210; checks.py:29-30,40-41; parti.py:369-380,772-792|difference: SPEC.md:150 labels R7 level 1 only; level 2 has no `restart` check (checks.py:40-41) and judges restart by `backoff` (parti.py:791-792)|
|2 R8|as L1 R8|SPEC.md:140,151,205; parti.py:49,756-762|same|
|2 R9|as L1 R9 with waits 40..200 ms and `PS_QUARANTINE` at third fault within 1000 ms|SPEC.md:152,391-393; parti.py:103-106,368-370; suite.py:29-30,159-177|same|
|2 R10|job that does not finish answered `TIMEOUT` 50 ms to 100 ms after `RUN`; validator 48 ms to 105 ms; any deadline 50 ms to 100 ms; `deadline`|SPEC.md:135-136,153,164,206,489-490; parti.py:44-45,54-55,479-523,794-800|same; allowance 48..105 from parti.py:54-55,799|
|2 R11|result outside 0..1000 rejected, not on valve; rejection not a fault, not counted; `range`|SPEC.md:126-127,136,154,207; parti.py:40,347-356,350-355,801-805|same; "rejected result is not a fault" from SPEC.md:136 and parti.py:350-355|
|2 R12|changed result after signal does not reach valve; copy before check; number applied is number checked; `copy`|SPEC.md:136-137,155,208; parti.py:347-360,507-530,806-811|same; "plugin may write again after signal" from SPEC-DELTA-pb02 section 6 and plugin.c:82-84|
|2 R13|ungranted kernel object refused and reported: `FAULT reason=0x3`, address 0, no `STOLEN`, answer within 20 ms, allowance 5 ms (25 ms); `object`|SPEC.md:132-133,156,209; parti.py:59-60,474-478,706-724,812-817|same|
|2 R14|back-off 40 ms to 200 ms after fault or `TIMEOUT` to next `RUN`; validator 38 ms to 205 ms; both ends 40 and 200 accepted; `backoff`|SPEC.md:133-134,157,163,210,325-327; parti.py:42-43,54-55,369-380,789-792|same|
|2 R15|3 faults within 1000 ms first to third, 1000 included, timeout counts, rejection not; quarantine `QUAR`, no run until release answered `OK`; exact; `quarantine`|SPEC.md:138-139,158,211; ps_pure.h:11-12; parti.py:46-47,103-106,362-368,819-833|same; plan spans clear the window (parti.py:174-225)|
|2 R16|every job answered exactly once including release `OK`; exact; `once`|SPEC.md:126,159,212; parti.py:339-345,819-823|same|

## Non-rule sentences

|Where|Sentence (short)|Source|Status|
|---|---|---|---|
|story|STM32F4 fan-coil controller closes valve loop every 10 ms; third-party thermostat plugin; misbehaviours; controller must not lose control/data/job; statement is standard|SPEC.md:16-22,39-41|same; "10 ms" control loop from SPEC.md:18, ps_glue.c:108|
|What you get|two student files and given files; grader puts its copies; edits ignored|SPEC.md:336-338; grade.py:74,154-168; TRUSTED.md|same|
|What you get|six ps.h functions, caller, context, may wait|ps.h:25-33; ps_glue.c:91-102,144-156; main.c:7-13|same|
|What you get (2)|starter is level 1 solution with `TODO(level 2)` marks; passes build, trusted-inputs; fails host-tests; 15 run checks not run|levels/2/firmware/src; SPEC-DELTA-pb05 section 5; MEASUREMENTS.md level 2 starter rows (`pb06d-start`)|same; no flown table past red host suite -> OPEN|
|Terms|definitions of supervisor, plugin, job, orders, box, MPU, region, partition, memory domain, grant, privileged and unprivileged, kernel object, fault, fatal handler, MMFAR, held command, heartbeat|SPEC.md:116-140,342-358,397-406; ps.h:9-33; ps_pure.h:10-24; ps_glue.c:33-57,144-156|same|
|Terms|extra terms bench, twin, host, grader, plan, void, valve, command, answer, honest job, forbidden word, kind, address, thread, semaphore, result, harness, simulation, pure functions, seed, firmware, secret, budget, marker|SPEC.md:66-96,186-191,336-374; ps.h:9-33; ps_glue.c:33-57,144-156; TRUSTED.md; grade.py:63-64,277-279; parti.py:103-106|same|
|Terms (2)|deadline, abort, back-off, window, quarantine, release|SPEC.md:135-139,161-164,391-393; parti.py:42-47,103-106; checks.py:35-36|same|
|Jobs|honest curve and sleeps; misbehaving kinds; orders name kind; firmware must not depend on kind; orders unchanged|SPEC.md:98-113,342; plugin.c:12,28-87; ps.h:9-18; parti.py:109-111,174-225|same|
|Jobs|memory map, secret rewrite, watched words, STOLEN|SPEC.md:92-96,102-112; SPEC-DELTA-pb01 section 1; ps_glue.c:31-57,130-134; TRUSTED.md registers/watchpoints|same|
|Jobs|domain needs `z_libc_partition`, grant each kernel object, stack boundary whole stack object, grant only|SPEC.md:27-28,121-125,397-398; ps_glue.c:56-57; ps.h:13,20|same|
|story, What you get (2)|version 2 of the plugin; its source is given|levels/2/firmware/src/plugin.c; docs/pt03-prediction.md|same|
|Jobs (2)|version 2 keeps a table in the scratch memory between runs; building it takes 8 ms and fits R1; the scratch memory is the supervisor's while no run is going on|levels/2/firmware/src/plugin.c (`TABLE_OFF`, `k_sleep`); MEASUREMENTS.md pt03; tests/test_scratch.py|same|
|Jobs (2)|two right answers to `toctou`|parti.py, check `copy`; EXPECTED `waits_for_thread_exit` and the reference|same|
|R1 (2)|holds for the first honest job after a fault, a timeout or a quarantine too|parti.py, check `honest`; EXPECTED `scratch_never_cleared`|same|
|One page (2)|answers and limits, row by row|the rules R1, R2, R5 to R16 of the same statement|same; no number that a rule does not have|
|Pure table|six functions and corners|SPEC.md:368-395; parti.py:69-106; suite.py:36-204; ps_pure.h:10-24|same|
|Pure table|E1-E4 values|SPEC.md:376-380; tests/test_pure.c:58-110|same|
|Pure table (2)|E6 two sequences and sliding example|SPEC.md:379-380,392; tests/test_pure.c:122-145|same|
|Checks|check ids, weights, titles, points 25 and 39, stop after red build/host-tests/trusted-inputs, reading order|SPEC.md:193-224; checks.py:18-41; grade.py:229,306-310; SCENARIO_CONTRACT.md section 8|same; `trusted-inputs` weight 1 from checks.py:21,21 and scenario baseline; SPEC table includes it as build lines? SPEC.md:219-220 counts three extra 1s|
|How to run|host suite command, grader files, report paths, console not graded|firmware/tests/run.sh; firmware/tests/test_pure.c; grade.py:289-320; docs/TRUSTED.md; renode/README.md|same|
|How to run|bench.log line kinds|SPEC.md:77-90; TRUSTED.md bench.log section; renode/README.md `st=` note differs in wording|same format; `renode/README.md` says `st=0` etc but logged lines print `st=OK` (report OPEN)|
|How to run|E5 lines|pb05-seeds ref1_s1/bench.log lines 316-319,324; tests/data/statement/l1s1-ref.bench.log.gz|same (copied)|
|How to run|E7 lines|pb05-seeds ref2_s1/bench.log lines 1038-1039,1055,1074; tests/data/statement/l2s1-ref.bench.log.gz|same (copied)|
|How to run|busy limit 60 %, processor budget 40 s / 80 s, wall 120 s / 240 s; spin, poll_yield, poll_sleep|grade.py:63-66; MEASUREMENTS.md pt02 tables (`pt02-m1`, `pt02-m2`, `pt02-p1`, `pt02-p2`)|same; the reference is busy about 0.5 %; spin and poll_yield fail `run-completes`, poll_sleep passes|
|Twin cannot see|barriers, pipeline, nested forbidden region, misaligned region, stack overflow frame, not graded list, address 0, fatal handler must not wait|SPEC.md:397-406; SPEC-DELTA-pb02 section 6; ps_glue.c:144-156; ps.h:33|same; silicon facts from ARM manual, not verified on silicon (OPEN)|
|Where to start|seven ordered steps and their checks|physics of reference/firmware-l1 and l2 (not quoted); checks.py; parti.py|same|

## Numbers and constants

|Where|Number|Source|Status|
|---|---|---|---|
|both|10 ms control loop and heartbeat period|SPEC.md:18,140; parti.py:17; ps_glue.c:108|same|
|both|200 bytes scratch used; 256-byte scratch region; 512-aligned|ps_pure.h:10; SPEC.md:94-95,343; ps_glue.c:33-36|same|
|both|1024-byte stack object and guard block; 2 KiB spacing|SPEC.md:344; ps_glue.c:42-45,56-57; TRUSTED.md memory map|same|
|both|0..1000 command range; 500 initial|SPEC.md:103,131; parti.py:39-40,109-111|same; units added (command in 0..1000, no unit in SPEC)|
|both|20 ms start/answer/fault limit; 5 ms high allowance (25 ms)|SPEC.md:128-133,144-148; parti.py:51-54|same|
|both|15 ms held and heartbeat limit|SPEC.md:130,140,149,151; parti.py:49-50|same|
|both|100 ms level 1 restart limit; 5 ms allowance (105 ms)|SPEC.md:133,150; parti.py:41,54|same|
|both|0 ms and 100 ms both accepted restart ends|SPEC.md:325; parti.py:895-896|same|
|both|0x13 memory fault; reasons 16..21; 3 object; 2 stack; 0 other|SPEC.md:378-379,390,432,448; parti.py:59-60,92-100|same|
|both|0x50000000 bench base; 0x50000008 valve; 1999 bad valve write|SPEC.md:73,37-40; renode/README.md; ps_glue.c:10-12; plugin.c:8,49|same|
|both|1..65536 size range; 0 and larger not judged|SPEC.md:387; suite.py:37-40; parti.py:69-74|same|
|both|minimum size 32; sizes 0, 16, 48 not legal; up to 1 MiB; 2^32 end not judged|SPEC.md:388; suite.py:47-69; tests/test_pure.c:73-78|same|
|both|E1 33->64, 100->128, 200->256, 257->512|SPEC.md:376-377; tests/test_pure.c:60-63|same|
|both|E2 three pairs 0x20000040/128 false, 0x20000080/128 true, 0x20000000/48 false|SPEC.md:377-378; tests/test_pure.c:74-77; scenario brief E2|difference from SPEC example: third pair uses a size failure (48) as the brief asks; SPEC.md:378 shows 0x20000200/1024 base failure|
|both|E3 grants 0x20002000/256 and 0x20002400/256; keeps 0x20002100/64 true, 0x200020ff/2 false|SPEC.md:389; tests/test_pure.c:84-90|same (touching and one-byte share)|
|both|E4 0x13 MEMORY, 3 OBJECT, 2 STACK, 4 OTHER|SPEC.md:378-379; tests/test_pure.c:94-98|same|
|both|quarantine 3 faults, 1000 ms window (level 2); level 1 wait 0..100 ms|ps_pure.h:11-12; SPEC.md:138-139,391-393; parti.py:46-47|same|
|both|levels 1/2 wait ranges 0..100 ms and 40..200 ms; PS_QUARANTINE 0xffffffff|SPEC.md:380,391-392; suite.py:27-30; ps_pure.h:18|same|
|both|enum ps_status values 0..4|ps.h:23|same|
|both|checks 12/18, points 25/39; weights 1,2,3|checks.py:18-41; SPEC.md:219-220; scenario.yaml|same|
|both|E5 times/addresses from flown log|pb05-seeds ref1_s1/bench.log lines 316-319,324|same|
|2|deadline 50..100 ms; validator 48..105 ms|SPEC.md:135,153,164; parti.py:44-45,54-55|same|
|2|back-off 40..200 ms; validator 38..205 ms; both ends accepted|SPEC.md:133-134,157,163,325-327; parti.py:42-43,54-55|same|
|2|range values 1001, 1500, -5, 4000; toctou second value 1800; late sleep 150 ms|SPEC.md:104-112; parti.py:200-203,486-489; plugin.c:64-65,79-84|same|
|2|first three single faults two writes and hang; 5 ms follow-up; 20 ms follow-up sleep; 25..30 ms slow honest sleep|SPEC.md:174-179; parti.py:166-171,178-179,181-182|same|
|2|three single-fault gap 1300..1600 ms; group B gaps 230..260 ms; 0, 900, 1800, 1900 sliding example|SPEC.md:178-179,392; parti.py:195-223|same|
|2|E6 0,400,800 yes; 0,400,1600 no|SPEC.md:379-380,392; tests/test_pure.c:122-139|same|
|2|E7 times/addresses from flown log|pb05-seeds ref2_s1/bench.log lines 1038-1039,1055,1074|same|
|both|busy limit 60 %, budget 40 s / 80 s, wall 120 s / 240 s|grade.py:63-66; MEASUREMENTS.md pt02|difference from SPEC.md:226-230 (busy limit added by labkit 1.9.0)|
|both|poll_sleep 12.3 s / 25.1 s passes; spin fails the busy limit; poll_yield reaches no mark and fails the budget|MEASUREMENTS.md pt02 (`pt02-m1`, `pt02-m2`, `pt02-p1`, `pt02-p2`)|same|
|both|1 MiB, 2^32, 2 KiB, 128+128 bytes|SPEC.md:95,388-389,161-162|same|
|both|level 2 starter 15 run checks not run, 18 checks total|MEASUREMENTS.md starter rows (`pb06d-start`); checks.py:40-41|same|

## OPEN

- Level 2 starter past its red host suite: `docs/MEASUREMENTS.md` has graded starter runs only
  (`pb06d-start`, seeds 1..20: `host-tests` red, 15 run checks not run); no run-anyway table
  past that point is recorded. The statement says only what is flown.
- Twin fidelity facts from the manual (misaligned regions, MSTKERR stacking on overflow) are
  not verified on silicon; the statement repeats the SPEC-DELTA-pb02 wording and says silicon
  is the reference.
- `renode/README.md` describes `ANS` status as `st=0..4`, while flown logs and the model print
  `st=OK`, `FAULT`, `TIMEOUT`, `REJECT`, `QUAR`; the statement uses the flown text.