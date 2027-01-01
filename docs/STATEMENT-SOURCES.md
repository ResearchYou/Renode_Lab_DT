# Statement sources (rl10)

`SPEC.md` is `~/Renode_Lab_DT-factory/factory/plans/raillock/SPEC.md`; `yard.py` is
`trusted/model/yard.py`; `rl.h` is `firmware/include/rl.h`; `grade.py` is `trusted/tools/grade.py`;
`checks.py` and `judge.py` are under `trusted/tools/`. `MEASUREMENTS.md`, `REFERENCE.md` and
`SPEC-DELTA-rl0*.md` are files of `docs/`; `TRUSTED.md` describes the yard's files. Run ids
`rl04-p6` (level 1) and `rl04-p7` (level 2) are the flown seed 1 reference logs copied under
`tests/data/statement/` as `ref1_s1.log.gz` and `ref2_s1.log.gz` (TRUSTED.md:77-78). Rows with
level 1 or 2 hold only there; "both" holds in both statements. The statement's numbers are checked
by `tests/test_statement.py` T1 to T7; E1 to E5 are recomputed with `yard.py`.

## Story, files, interface, terms

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|a single line, passing loop, station, two approaches, main track, loop, two point machines|SPEC.md:22-29|same|
|both|desk asks one of eight routes (level 2: or cancels one); firmware reads board and desk, writes drives, six green pins, answers, panel register|SPEC.md:22-29, 95-107|same|
|both|answers at once, drives needed point, clears signal only when proved, releases only when safe|SPEC.md:24-29, 243-256|same|
|1|whole route released together, only after its train has left|SPEC.md:43-44, 247|same|
|2|flicker free, train past red, passed signal stays red, section release and cancel lock|SPEC.md:45-52, 248-249|same|
|2|starter is working level 1 solution with `TODO(level 2)`; 11/30: passes build, host-tests, trusted-inputs, aspect, lock, grant; fails run-completes, answers, safety, cancel; points, release, debounce not shown|MEASUREMENTS.md:50-56; SPEC-DELTA-rl08.md:3-5; REFERENCE.md:7-9|same (SPEC-DELTA-rl07.md:21 first corrected 10 to 11)|
|both|three files yours, rest given; grader adds its own given files; other changes ignored|SPEC.md:528-531; grade.py:66-72, 163-177|same|
|both|`rl_pure.c` compiled on host without Zephyr; only `rl_pure.h`, `rl.h`, standard headers|grade.py:218-224|same|
|both|`main.c` calls `rl_bench_init`, `rl_start` once, `rl_scan` for ever on main thread; stack 4096; may sleep; no interrupt|firmware/src/main.c:6-16; firmware/prj.conf:11; SPEC.md:100-103|same|
|both|`RL_ACCEPTED`, `RL_REFUSED`, `RL_FAILED` meanings; 0/1/2|rl.h:19; yard.py:156-159, 2130-2171|same; level 2 adds cancel accepted: yard.py:2121-2129|
|both|mandatory terms, one line each; aspect, debounce (level 2), point fault, detection loss, latency_us also defined; level 2 adds flicker, cancel, release, lock after a cancel, point loss|SPEC.md:34-52, 258-278; yard.py:20-39; checks.py:18-34; judge.py:66-109|definitions worded from the model|
|both|yes is any nonzero value|rl.h:43-48; SPEC-DELTA-rl05.md:9-13|same|
|both|both detection bits of a point at 1 not judged|SPEC.md:559-564; SPEC-DELTA-rl05.md:15-25|same|

## The yard, trains, pins and desks (numbers)

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|8 routes, 6 sections, 2 points, 6 signals|SPEC.md:109-124, 180; rl.h:7-10|same|
|both|sections AW, T1, M, L, T2, AE; bits 0..5|SPEC.md:109-111, 158; yard.py:20-21; rl.h:21|same|
|both|six signals SW, SE, M1, L1, M2, L2; pins PD4..PD9; low is red|SPEC.md:110-111, 170-173; yard.py:24; InterlockingPlant.cs:14-16|same|
|both|points P1 in T1, P2 in T2; pins PD0..PD3, directions 0 normal 1 reverse|SPEC.md:109-111, 170-173; yard.py:22-23; rl.h:38|same|
|both|route table: names, owned sections, point, signal, approach section|yard.py:26-39; SPEC.md:114-123, 272-273|same (recomputed by T3)|
|both|conflict relation: share a section; self conflicts; 14 conflict, 14 do not; 28 pairs; list|SPEC.md:125-132; yard.py:89-93|same (recomputed by T3)|
|both|not conflicting differs from grantable now; route 7 vs route 1 with train in M|SPEC.md:127-132; yard.py:1927-1957|same|
|both|point travel 1.5 to 3 s|SPEC.md:142, 183; yard.py:53-54|same|
|both|train length 0.3..0.6; speed 3..5 s per section; front entry to rear exit|SPEC.md:134-139, 184; yard.py:55-58|same|
|both|standing train front at signal; braking point 1 s before signal; red stops and waits, red after runs past|SPEC.md:136-139, 185|same|
|both|standing train starts 1.0 to 2.0 s after green|SPEC.md:139, 185|same|
|both|derailment point moving/wrong under train; collision two trains in one section; `ACCIDENT`; safety|SPEC.md:140-146, 251; yard.py:747-752|same|
|both|inputs PE0..PE5 track circuits 1 free 0 occupied, broken wire 0; PE6..PE9 detection 0,0 moving|SPEC.md:95-99, 170-173; rl.h:34-35|same|
|both|desk offsets 0x00..0x14; OP 1 set (level 2: 2 cancel), ROUTE 1..8, ANS_ST 0/1/2, REQ_ID, LOCKS bits, ANS_N; BADWRITE ignored|SPEC.md:150-159; SPEC-DELTA-rl04.md:5-8; rl.h:33-40|same|
|both|one request at a time; `rl_request` returns 1 while open with `n`, `op`, `route`|SPEC.md:156-157; rl.h:24-30, 36|same|
|both|answer carries request number and is accepted/refused within 100 ms; failed update same number 6.0 to 6.1 s after drive; drive off, bits clear within 100 ms|SPEC.md:156-168, 243; rl.h:12-16; yard.py:49, 60, 65-67, 77|same|
|both|panel bit set within 100 ms of acceptance, held, cleared by due time; every green and drive edge within 100 ms|SPEC.md:164-168, 243-256; yard.py:63-64, 77|same|
|both|request unanswered 10 s dropped; 3 in a row `GIVEUP`; fails all but run-completes|SPEC.md:202; yard.py:49-50; judge.py:76-80|same|
|both|STAMP every 100 ms; END within 120 s cap|SPEC.md:147-148, 203, 237; yard.py:48, 51; grade.py:308-311|same|
|both|140 s / 150 s processor budget; reference about 33 to 35 s / 33.5 to 38.1 s; dearest accepted 45.2 s / 46.7 s; wall 420 s / 450 s|grade.py:57, 91-96; MEASUREMENTS.md:13-14, 33-39|same|
|both|awake over 60 % fails run-completes; 16 pace marks of 7.625 s|grade.py:59-66, 246-248, 289-290; MEASUREMENTS.md:44-45|same; contract sentence says half, grade.py sets 0.6; statement uses 60 %|
|both|budget stop: quarter reached, busy over 60 %, late reset loop; otherwise not judged, run again|SCENARIO_CONTRACT.md:93-95; grade.py:306-314|same with 60 % from grade.py:64|
|both|wall limit not judged; jump outside RAM/flash fails at once naming address|SCENARIO_CONTRACT.md:404-405; grade.py:302-305; docs test_grade.py:315-323|same|

## Pure functions and examples E1 to E7

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|prototypes and meanings of 15 rl.h prototypes|rl.h:33-52|same (T6 checks every prototype in a table)|
|both|`rl_conflict`: nonzero iff share section, self conflicts; judged 64 ordered pairs 1..8; not judged outside 1..8|rl.h:43-44; SPEC.md:556-564; yard.py:89-93; suite.py:55-61|same|
|both|`rl_points_need`: 0 unused, 1 normal, 2 reverse; judged routes 1..8 P1/P2; not judged other points|rl.h:45; SPEC.md:562; yard.py:96-103; suite.py:64-67|same|
|both|`rl_admits`: nonzero iff every owned section bit set in free mask; judged routes 1..8 any mask; not judged bits above 5|rl.h:46; SPEC.md:563; yard.py:106-110, 546-547; suite.py:70-81|same|
|both|`rl_aspect`: nonzero iff route 1..8, needed point bit 1, owned bits free; route 0 red; judged routes 0..8, 0/1 detection (0,0 allowed), any mask; not judged outside 0..8 and both detection bits 1|rl.h:47-48; SPEC.md:548-549, 564; yard.py:113-121; suite.py:84-115|same|
|both|E1 six pairs with free_mask=59, no route set, points normal; conflict and granted now|yard.py:89-93, 106-110, 1942-1951; T3|recomputed; state is a chosen yard state|
|both|E2 four calls: route/P1 1, route/P2 0, route 2/P1 2, route 4/P2 2|yard.py:96-103; T3|recomputed|
|both|E3 four masks 6,7,61,58; route 1 padding AW|yard.py:106-110; T3|recomputed|
|both|E4 five calls, P1 moving (0,0), route 2 ignores P2, route 0 red, AE occupied mask 31|yard.py:113-121; T3|recomputed|
|both|E5 routes 1 and 8 mask 54|yard.py:26-29, 21; SPEC.md:158|recomputed; same mask appears in l1s1 reference at 2129993|
|1|timeline request 2 `REQ` to release, 10 lines|run rl04-p6, tests/data/statement/ref1_s1.log.gz at 1060008..23409777|same, lines copied|
|2|E6 route 1 flickers and release lines, request 5 to A stop|run rl04-p7, tests/data/statement/ref2_s1.log.gz at 9440015..20750013|same, lines copied|
|2|E7 cancel with train in approach, request 8 to 11|run rl04-p7, tests/data/statement/ref2_s1.log.gz at 0..33279775|same, lines copied|

## Rules and limits

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|R1 answered once; accepted/refused within 100 ms; failed 6.0 to 6.1 s after drive; drive off and bits clear 100 ms|SPEC.md:243; yard.py:60, 65-67, 2018-2183; grade.py:57|same|
|both|R2 drive only needed position/direction under no train; stop on detection within 100 ms; already-correct needs no drive|SPEC.md:244, 254; yard.py:2188-2272|same|
|both|R3 green only when set/proved/free; no conflicting greens; red within 100 ms of occupancy/detection loss/failed (level 2: cancel); passed signal stays red|SPEC.md:245; yard.py:2274-2390|same|
|both|R4 conflicting or occupied route refused; conflicting greens never stand|SPEC.md:246; yard.py:1932-1951, 2375-2390|same|
|1|R5 whole route released together when train left last section; allowed leave, due 100 ms later|SPEC.md:247; yard.py:1891-1898, 2033-2097|same|
|both|R8 green within 1 s after everything proved, 7 s after request; after detection loss clears, 1 s after new proof|SPEC.md:250, 187; yard.py:61-62, 2392-2447|same|
|both|R9 no accident, every train destination or exit; level 1 all three leave; level 2 A stops in M/L, B/C leave|SPEC.md:251, 290; yard.py:2574-2605|same|
|both|R10 pure functions pass host suite judged corners|SPEC.md:252; checks.py:20|same|
|both|R11 clock lines, END within 120 s, budget/busy limit|SPEC.md:253; yard.py:51, 2607-2610|same|
|both|R12 drive on only while route needs point; never on locked/occupied|SPEC.md:254; yard.py:2199-2272|same|
|both|R13 LOCKS bit within 100 ms of acceptance, held until allowed, cleared by due|SPEC.md:255; yard.py:2032-2097|same|
|2|R14 board is firmware's only world|SPEC.md:256; SPEC.md:103-107; test_fw_sees_only_the_board in yard.py tests|same|
|both|20 ms scan allowed beyond each bound|SPEC.md:376-384; yard.py:44|same|
|both|requests never fall near a change; answer independent of look|SPEC.md:333-343, 386-387; yard.py:2891-2949|same, as a promise without numbers|
|both|request answered in the look that sees it; refused if not grantable now, never queued|SPEC.md:270-271; yard.py:1927-1957, 2172-2182|same|
|both|point fault `PFAULT` starts 20 ms before request, lasts 6.5 s; detection 0|SPEC.md:196, 674; yard.py:75-76; TRUSTED.md:76-78|same to model; flown seed 1 gz shows PFAULT at same microsecond as REQ in rl04-p6/p7 (old ordering)|
|both|6 s timeout runs only until needed detection first comes; later loss red 100 ms, fails nothing|SPEC.md:271-278; yard.py:2111-2166, 2332-2370|same|
|2|R6 section released only after occupied, free 1 s unbroken, next route section occupied (or last); allowed 1.0 s, due 1.5 s (window 1.0 to 1.5 s)|SPEC.md:248, 258-263; yard.py:68-69, 1900-1901, 2630-2650|same|
|2|why 1 s condition: short flicker 250..600 ms with front in next section|SPEC.md:192, 197, 248; yard.py:254, 300-301|same|
|2|why next-section condition: long flicker up to 2 s while front still on section; releasing forgets vehicle|SPEC.md:246-248, 262; yard.py:243-255, 295-301|same|
|2|neither flicker releases anything|SPEC.md:248; yard.py:2460-2474, 2488-2501|same|
|2|1 s rule governs release and acceptance only; aspect/drive/approach read circuit as is; free since start counts after 1 s|SPEC.md:277-278; yard.py:1943-1951, 244-251; reference/firmware-l2/src/raillock.c:10-14, 184-186, 244-247|same|
|2|gain request one section earlier, counts by same 1 s rule|SPEC.md:248; yard.py:1932-1941; 289-292|same|
|2|R7 cancel with nobody in approach clears bits and red within 100 ms; with train red 100 ms and lock 8.0 to 8.5 s|SPEC.md:249; yard.py:66-67; yard.py:1874-1888, 2503-2571|same|
|2|cancel of a route not set is accepted; nobody in approach says nothing of train inside (goes on)|SPEC.md:273-274; yard.py:2121-2129; reference/firmware-l2/src/raillock.c:113-125|same; difference for train already inside when approach free: statement follows judge yard.py:1874-1882 (bits clear at cancel+100 ms), SPEC.md:274 says released behind; no plan case; see OPEN|
|2|cancel with train past braking point runs past; if enters lock counts no more and released behind; before braking stops and waits|SPEC.md:249; yard.py:1877-1887, 2542-2571|same|
|both|free choices: look period/phase or event design; points together/in turn; tables/switches; debounce with or without occupied edge; lock state shape; how 8 s/1 s timers kept; signal clearing up to 900 ms after proof|SPEC.md:258-263; yard.py:74|same|
|both|every time in statement is at least 100 ms; look every 95 ms passes; interrupt not needed; empty loop idle but answers nothing|SPEC.md:100-103, 182, 271; SCENARIO_CONTRACT.md:151-153; rank tests rl08: loop_late rows|same|
|both|checks table ids, weights, 24/30 points; red build/host-tests/trusted-inputs ends run; read from top; not shown earns nothing|checks.py:18-34; grade.py:185-230; SPEC.md:371-379, 396-398|same|
|both|one 20 ms scan beyond each bound in checks|SPEC.md:376-384; yard.py:44|same|
|both|host tests command and sample suite; grader output files; log line kinds and example lines|firmware/tests/run.sh; grade.py:291-300; renode/README.md:14-40|same; sample lines from rl04-p6/p7|
|both|what the twin cannot see (list); reset leaves yard, outputs fall, inputs re-driven; cap 120 s, two trains at once|SPEC.md:608-613; TRUSTED.md:45-47|same|
|both|where to start ordered by check|SPEC.md:577-583; checks.py:18-34|guidance derived from rules|

## Differences and OPEN

|Item|Statement says|Source|Status|
|---|---|---|---|
|budget stop busy share|"more than 60 %"|SCENARIO_CONTRACT.md:95 says "more than half"; grade.py:64 sets BUSY_LIMIT 0.6|difference: statement follows grade.py and task fact; contract sentence quoted with 60 %|
|point fault lead in flown seed 1 gz|"starts 20 ms before its request"|yard.py:76, TRUSTED.md:77; ref1_s1.log.gz REQ n=8 and PFAULT both at 34052824|difference: statement follows model code; gz flown log has old same-time order; no check reads lead|
|cancel with train already inside route, approach free|"a train already inside just goes on" (bits clear at cancel+100 ms)|SPEC.md:274 "released behind"; yard.py:1874-1882 clears at cancel+100 ms; reference cancel holds if rt->seen|difference; statement follows judge; plan has no cancel inside route; OPEN for model/SPEC reconciliation|
|level 2 starter points|11/30|MEASUREMENTS.md:55; SPEC-DELTA-rl08.md:3-5|same; earlier SPEC-DELTA-rl07.md:21 and REFERENCE.md:33 said 10, corrected|