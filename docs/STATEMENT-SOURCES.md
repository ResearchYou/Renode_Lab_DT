# Statement sources (ss07; ss10 adds the idle rows at the end)

`SPEC.md` is `~/Renode_Lab_DT-factory/factory/plans/slidestage/SPEC.md`; `stage.py` is
`trusted/model/stage.py`; `StagePlant.cs` is `trusted/renode/StagePlant.cs`; `gen_resc.py`,
`grade.py`, `checks.py` and `judge.py` are under `trusted/tools/`; `ss.h` is `firmware/include/ss.h`;
`completion.py` is `factory/kit/labkit/completion.py`. `MEASUREMENTS.md`, `SPEC-DELTA-ss0*.md` and
`REFERENCE.md` are files of `docs/`; `ss06-final-l1` and `ss06-final-l2` are the flown reference logs
of seed 1 copied to `tests/data/statement/` (`r-s1` rows). "Both" holds in both statements, "1" and
"2" in one. `tests/test_statement.py` checks the numbers (T2) and recomputes E1 to E5 (T3).

## Story, files, interface, terms

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|statement is the standard; stage, rules, numbers are the lab's own|SPEC.md:13-16|same|
|1|pathology slide scanner, two stepper axes, stitched pictures, no encoder|SPEC.md:18-24|same|
|2|plus two home switches, reference mark, homing/line/stop/slip|SPEC.md:20-24,34-37|same|
|2|starter is working level 1 solution with `TODO(level 2)`; 11 of 37 points; passes build, host-tests, trusted-inputs, run-completes, no-loss, enable, idle; fails answers, position, reported, soft-limit, pause, deadline, home, path, stop, slip|SPEC-DELTA-ss06.md:25-39; MEASUREMENTS.md:148-152|same|
|both|three files yours, rest given; grader builds its own given copy with your three|SPEC.md:374-376; grade.py:77,158-172|same|
|both|`ss_pure.c` also compiled on host without Zephyr; include only `ss_pure.h`, `ss.h`, standard headers|grade.py:214-224; SPEC-DELTA-ss04.md:6|same|
|both|`main.c` calls `ss_bench_init`, `ss_start`, then one job at a time via `ss_bench_wait`, `ss_move` or `ss_home`; main thread, 4096-byte stack; may sleep|firmware/src/main.c:11-20; firmware/prj.conf:8; ss.h:37-39|same|
|both|`ss_bench_answer` sends status and x, y; writes registers and returns; safe from main or timer interrupt|ss_bench.c:83-92; ss.h:40|same; reference calls it from timer_isr|
|both|18 prototypes of `ss.h`, each in a table row at its owner/thread/wait|ss.h:24-47|same|
|both|`SS_DONE`, `SS_REFUSED`, `SS_FAULT` meanings|ss.h:19; stage.py:1675-1689,1858-1895|same|
|both|all required terms, one line each; L2 adds its 11 terms|SPEC.md:60-137,148-161; stage.py:20-68|definitions worded from the model|

## Stage, rotor, pins and timer

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|step fraction 83/8 um = 10.375 um, does not divide um evenly|ss.h:8-9; stage.py:20-21; SPEC.md:119|same|
|both|pins PD0..PD5 outputs, PC6..PC8 inputs; names|ss.h:43-47; SPEC.md:109-113; ss_bench.c:107-151|same|
|both|You keep 100 steps/s, 1900 steps/s, 20,000 steps/s^2|ss.h:10-12; stage.py:22-24; SPEC.md:120|same|
|both|Rotor bears 115 steps/s, 2090 steps/s, 23,000 steps/s^2|stage.py:39-41; SPEC.md:90-91|same|
|both|20 ms acceleration window|stage.py:43; SPEC.md:91-92|same|
|both|lost step: true position stays behind, `LOST` logged, motion continues|stage.py:380-441; SPEC.md:81-94|same|
|both|rising STEP edge counts, falling edge nothing; no minimum high/low width|stage.py:424-441; StagePlant.cs:158-175; SPEC.md:111-113; reference slidestage.c:25-26 toggles in one call|same; checked in StagePlant.cs and stage.py (no width constant)|
|both|pulse while ENABLE low moves nothing and fails `enable`|stage.py:424-431,1609-1612; SPEC.md:171,193|same|
|both|ENABLE low above 115 steps/s causes `LOST ... back=1`|stage.py:353-373; StagePlant.cs:188-209; SPEC.md:91-92|same|
|both|TIM2, 84 MHz, prescaler 83 gives 1 us|SPEC-DELTA-ss02.md:11; gen_resc.py:21; TRUSTED.md:95-98|same|
|both|timer resolution 1 us to 10 us fine|stage.py:44; SPEC.md:190-191,257-260|same|
|both|timer interrupt or thread per step fine; PWM does not reach stage|SPEC.md:183-187,113; TRUSTED.md:100-103|same|
|both|rounding intervals to the tick (nearest, up or down) allowed within limits|SPEC.md:184,257-260; stage.py:466-475|same|

## Pure functions and examples E1 to E8

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|`ss_um_to_steps`: +/-1,000,000 um; nearest step, ties away from zero; formula; 83 odd, no exact um tie; not judged full int32 overflow|stage.py:80-85; suite.py:46-52; SPEC.md:419|same|
|both|`ss_steps_to_um`: +/-100,000 steps; nearest um, ties away from zero; formula; exact tie at steps 4 mod 8; not judged overflow|stage.py:88-93; suite.py:60-65; SPEC-DELTA-ss03.md:11; SPEC.md:420|same|
|both|`ss_ramp_steps`: v1>v0 floor((v1^2-v0^2)/(2a)), v1<=v0 0; not judged a=0|stage.py:96-100; suite.py:71-80; SPEC.md:421|same|
|both|`ss_move_shape`: totals 0 to 5000 limits or calibration; counts exact, v_peak +/-1; total 0 counts 0, v_peak=v0; total 1 0/1/0; not judged other v0/vmax/a|stage.py:111-129; suite.py:93-117; SPEC-DELTA-ss03.md:9-10; SPEC.md:422|same|
|both|`ss_interval_us`: n in 0..total-1; up k=n, down k=total-1-n; nearest of formula, at least 1; cruise nearest 10^6/v_peak; suite accepts 10 us either way and either peak|stage.py:141-166; suite.py:120-149; SPEC-DELTA-ss03.md:12; SPEC.md:423|same|
|both|10 values, 4 and -4 exact ties, negatives among E1|stage.py:80-93; T3|recomputed|
|both|E2 four calls, one v1<v0; 90, 198, 0, 0|stage.py:96-100; T3|recomputed|
|both|E3 calibration 1000 and 200 moves; 0, 1, 2 steps at limits; 198/604/198/2000, 100/0/100/1428, 0/0/0/100, 0/1/0/100, 1/0/1/223|stage.py:111-129; SPEC.md:409-412; T3|recomputed|
|both|E4 move of 1000 at limits: 6180, 3820, 3028, 526, 6180; shape 90/820/90 peak 1900|stage.py:156-166; SPEC.md:411-412; T3|recomputed|
|both|E5 ideal 611579 us, deadlines 917369 and 937369 us|stage.py:169-192; SPEC.md:411-412; T3|recomputed|
|1|E6 request 20 of `ss06-final-l1`|run ss06-final-l1 r-s1 stage.log:2962-3001|same, lines copied|
|2|E6 request 6 of `ss06-final-l2`|run ss06-final-l2 r-s1 stage.log:7175576 area|same, lines copied|
|2|E7 home request 1 switch bounce of `ss06-final-l2`|run ss06-final-l2 r-s1 stage.log:4,201-203,269,591|same, lines copied|
|2|E8 slip, mark switch, fault answer of `ss06-final-l2`|run ss06-final-l2 r-s1 stage.log:698,1395,1509|same, lines copied|

## Requests, counts and run limits

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|1|22 requests: 15 small (9 to 14 um), 2 long, 1 medium ~200 steps, 2 short, 2 refused 300 to 1500 um outside soft limits|stage.py:231-248,226; SPEC.md:201-216|same|
|2|27 requests: 2 home (both axes), 1 slip, 2 line, 1 short, 1 medium ~200, 15 small 9 to 14 um on y, 2 refused on x 300 to 1500 um, 3 stop (accel/cruise/decel, 2.5 s fallback)|stage.py:250-280,1248; StagePlant.cs:477-487,525,560-565; SPEC.md:202-216|same|
|both|first request after boot; next 1 ms after answer; deadlines from `REQ` time|StagePlant.cs:418; stage.py:27,33; SPEC-DELTA-ss02.md:8-9; stage.py:1740-1744|same|
|both|unanswered request dropped 12 s; 3 in a row `GIVEUP`; all run checks but `run-completes` fail|stage.py:34-35,1649-1656; StagePlant.cs:42,534-549; SPEC.md:125|same|
|both|zero move (rounded target equals position) answered `done` at once, no pulse, 1,000 us deadline|stage.py:754-756,187-188; SPEC.md:528-530|same|
|both|each request answered once; no pulse after answer; answer carries held position by `ss_steps_to_um` for refused/stopped/faulted too|stage.py:1658-1690,1768-1779,1795-1796; SPEC.md:167-169|same|
|both|25,000 um allowed, 25,001 um refused, refused means no pulse|stage.py:1679,1781-1793,25; SPEC.md:172,121|same|
|both|`STAMP` 100 ms, `END`; normal run 2.4 s (L1) / 8.8 s (L2); script cuts at 41 virtual s|stage.py:30; grade.py:66; gen_resc.py:17; StagePlant.cs:631-638|same|
|both|processor time budget 410 s (L1), 430 s (L2); reference about 26 s / 31 s with the 205 pace marks|grade.py CPU_BUDGET_S; MEASUREMENTS.md section ss10|changed in ss10; the dearest accepted sentence is removed (idle fails those rows)|
|both|budget stop: busy over half fails `run-completes` and `idle`; stuck late in one slice fails `run-completes`; otherwise void (busy marks with kit 1.10.0)|stage.py IDLE_LIMIT; grade.py emulate; labkit completion AWAKE|changed in ss10|
|both|`LOAD` line description: two lines, after first `REQ` and before `END`; instructions and million instructions a second; `idle` uses them|StagePlant.cs Log; stage.py evaluate|added in ss10|
|both|R16 `idle`: wait without keeping the processor busy; idle at least half, from first `REQ` to `END`; limit 50 %|TurnKeeper R17; stage.py IDLE_LIMIT; checks.py|added in ss10|
|both|`bash firmware/tests/run.sh` compiles only `src/ss_pure.c`|firmware/tests/run.sh|stated in ss10|
|both|intervals way down mirror way up; last interval equals first (E4)|stage.py step_interval_us; E4|stated in ss10|
|both|TIM2 registers directly, no Zephyr counter driver needed|TRUSTED.md timer choice (D5); reference slidestage.c|stated in ss10|
|2|requests 4 and 5 are line moves, plan lines carry `line=1`; `path` judges only those|stage.draw(2, seed) for seeds 1..3; gen_plan.text; stage.py evaluate line|stated in ss10|
|both|starter level 2 passes build, host-tests, trusted-inputs, run-completes, no-loss, enable, idle (11 of 37)|MEASUREMENTS.md ss10 flights; scenario.yaml baseline|changed in ss10|
|both|check totals 25 and 37 points with idle 2 points after deadline (L1) and after slip (L2)|checks.py TABLE; stage.py WEIGHT|changed in ss10|
|both|wall clock limit 930 s (L1), 1080 s (L2); hit is void|grade.py:63,73-74; completion.py:249-251|same|
|both|jump to address with no RAM/flash ends run at once, fails `run-completes`, report names it|completion.py:183-195; SPEC-DELTA-ss04.md:11; SPEC-DELTA-ss06.md:47|same|

## Rules and their sentences

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|R1 every request answered once with the right status|SPEC.md:167; stage.py:1658-1690; checks.py:23|same|
|both|R2 true position at done equals rounded target step; no step after answer|SPEC.md:168; stage.py:1795-1815; checks.py:24|same|
|both|R3 every answer carries true position by `ss_steps_to_um`, refused/stopped/faulted too|SPEC.md:169; stage.py:1768-1779; checks.py:25|same|
|both|R4 no lost step; every ENABLE pulse followed|SPEC.md:170; stage.py:1691-1699; checks.py:26|same|
|both|R5 ENABLE high at every STEP pulse|SPEC.md:171; stage.py:1609-1612; checks.py:27|same|
|both|R6 soft limits: 25,000 um allowed, 25,001 um refused, no move past 2410 steps|SPEC.md:172,121,67; stage.py:1781-1793; checks.py:28|same|
|both|the first interval counts from the rising edge of ENABLE, or from the last pulse if ENABLE stayed high; a pulse sent with ENABLE is lost|stage.py `set_enable`, `_check_step`; StagePlant.cs `OnGPIO` case ENABLE|added at the review; the SPEC does not say it|
|both|R7 20 ms pause on reversal, last pulse one way to first pulse other on same axis; none otherwise; check allows 500 us less|SPEC.md:173,256; stage.py:1749-1765; checks.py:29|same|
|both|R8 deadline 1.5 x ideal move time + 20 ms reversal; check allows 500 us more|SPEC.md:174,255-256,527-533; stage.py:1730-1744; checks.py:30|same|
|both|R9 pure functions pass host suite on judged corners|SPEC.md:175; grade.py:214-225; checks.py:20|same|
|2|R10 home: 250 steps/s fast, 15 steps back-off, 115 steps/s slow, 5 ms closed, 2 steps from switch, 2 steps apart, 2 ms bounce|SPEC.md:129-130,176,255-256; stage.py:48-59,1935-1983; checks.py:31|same; check's SLOW_MAX 140 is its tolerance, not stated|
|both|R11 (L2) line move: both axes start/end together, 2.0 steps from line, perpendicular distance formula|SPEC.md:177; stage.py:1816-1834; checks.py:32|same|
|2|R12 stop: ramp down within limits, no lost step, 1.5 x ideal stop distance + 3 steps, done with true position|SPEC.md:178,134,487-489; stage.py:1835-1857; checks.py:33|same|
|2|R13 slip: mark 6,000 um = step 578, 4 to 8 steps at 80 ms, fault, 1.5 x ideal + 3 + slip, home done, moves land right|SPEC.md:131-133,179,218-220; stage.py:60-61,68,1858-1902,254; checks.py:34|same|
|both|R15 timer interrupt toggling STEP, no timer PWM; no check reads timer; thread per step accepted|SPEC.md:181,183-187,349-351; checks.py:20-35|same; no dedicated R15 check id exists (OPEN note)|
|1|ideal move formula and worked 611579/917369/937369 us, D=0 1,000 us|stage.py:169-192; SPEC.md:411-412,527-530|same|
|2|homing words: start positive side, fast 250, back-off 15, slow 115, closed 5 ms, final 2 steps, two homes 2 steps, closed switch backs off fast, both positions 0, bounces 2 ms both edges|SPEC.md:129-130,141,220,534-538; stage.py:48-59,337,1018-1244; StagePlant.cs:283-345|same|
|2|line move starts/ends together; mark 6,000 um = 578, clean edge either direction, no bounce|SPEC.md:131,133,177; stage.py:337-343; StagePlant.cs:283-299|same|
|2|slip: 4 to 8 steps back at 80 ms, compare commanded x to mark, fault answer true position, distance 1.5 x ideal + 3 + |slip|, home follows|SPEC.md:132-133,179,218-220,516-519,534-540; stage.py:940-1006,1858-1902|same|
|both|Free choices: ramp shape, interval rounding 1..10 us, interrupt/thread, fast home >=250 and back-off >15, mark/slip handling, stop/slip routine, RAM, line profile sharing|SPEC.md:183-187; docs/SPEC-DELTA-ss03.md:12; MEASUREMENTS.md:36-42|same|

## Checks, how to run, twin limits, start (numbers and statements)

|L|Sentence or number (short)|Source|Status|
|---|---|---|---|
|both|check ids, weights, reading order; red build/host-tests/trusted-inputs ends run; rest "not run"|checks.py:18-50; SPEC.md:231-253; grade.py:325-329|same|
|1|23 points in all (12 checks)|checks.py:18-35,40-44; test_checks.py:34|same|
|2|35 points in all (16 checks); example no-line-move message|checks.py:18-35; stage.py:2004-2005; test_checks.py:34|same|
|both|check with nothing to judge fails and says so|stage.py:1984-2013; SPEC-DELTA-ss06.md:3-43|same; wording from model|
|both|host tests `bash firmware/tests/run.sh`, CC=clang; grader Run button; results `challenge/output` or `/workspace/output` with report.html and stage.log|firmware/tests/run.sh:2-17; ide/README.md:49,67; renode/README.md:28-34|same|
|both|stage.log line format; one line of each kind MODEL, STAMP, REQ, DIR, EN, STEP, ANS, END; L2 adds SWITCH, SLIP, STOP; LOST/GIVEUP|SPEC.md:148-161; renode/README.md:36-56; runs ss06-final-l1/l2 seed 1|same; quoted lines copied|
|both|twin cannot see torque, resonance, microstep current, winding heat, supply ramps, belt elasticity, bounce beyond 2 ms, detent/holding torque|SPEC.md:463-465|same|
|1|where to start: pure functions (`host-tests`), refusals and zero moves (`answers`, `soft-limit`), timer step loop (`position`, `reported`, `no-loss`, `enable`, `pause`, `deadline`) 23 of 23|SPEC.md:26-37,175; REFERENCE.md:28-33|derived from checks; order not flown step by step|
|2|where to start: keep L1 green, `ss_home` (`home`), stop (`stop`), line (`path`), mark/slip (`slip`, `reported`, `answers`) 35 of 35|SPEC.md:34-37; MEASUREMENTS.md:148-152; REFERENCE.md:28-33|derived from checks; order not flown step by step|

## OPEN

- R15 has no check of its own in `checks.py`; the statement says so and points to `no-loss` and
  `enable`. A thread woken by the interrupt is accepted by the model (`thread_per_step`, SPEC.md:349).
- The check's own homing tolerance `SLOW_MAX` is 140 steps/s (`stage.py:50`) while the statement
  asks at most 115 steps/s (SPEC.md:129, `F_START_PHYS`); the statement gives the asked 115 and
  leaves the tolerance out, as the brief asks.
- `docs/ss06-prediction.md` and `docs/MEASUREMENTS.md` still call the level 2 starter 26/35 in one
  older line and 9/35 in the baseline; the statement says 9/35 (MEASUREMENTS:148-152, final image).
- `docs/REFERENCE.md:49` writes the slow approach limit as 140 (the check's tolerance), not 115.


## Numbers inside examples and quoted log lines

|L|Numbers|Source|Status|
|---|---|---|---|
|both|E1 calls and results: 10, 1; 21, 2; -10, -1; 25000, 2410; 1, 10; 8, 83; -3, -31; 4, 42; -4, -42; 100000, 1037500|stage.py:80-93; suite.py:30-68|same; T3 recomputes|
|both|compact E1/E2/E3/E4 call numbers: 0,100,1900,20000; 1,100,1900,20000; 100,100,20000; 100,1900,20000; 1000,100,1900,20000; 1000,200,2000,10000; 1900,100,20000; 2,100,1900,20000; 200,200,2000,10000; 200,2000,10000|stage.py:96-129; T3|same; forms of the calls above|
|both|E2 calls and results: 100, 1900, 20000, 90; 200, 2000, 10000, 198; 1900, 100, 20000, 0; 100, 100, 20000, 0|stage.py:96-100|same; T3 recomputes|
|both|E3 calls and results: 1000, 200, 2000, 10000 -> 198, 604, 198, 2000; 200, 200, 2000, 10000 -> 100, 0, 100, 1428; 0, 100, 1900, 20000 -> 0, 0, 0, 100; 1 -> 0, 1, 0, 100; 2 -> 1, 0, 1, 223|stage.py:111-129; SPEC.md:409-412|same; T3 recomputes|
|both|E4 move shape call 1000, 100, 1900, 20000 gives 90, 820, 90, 1900; intervals 0: 6180, 1: 3820, 2: 3028, 90: 526, 999: 6180|stage.py:141-166; SPEC.md:411-412|same; T3 recomputes|
|both|E5 1000 steps, 611579 us ideal, 917369 us deadline, 937369 us with reversal, 20 ms pause, 0 steps 1,000 us|stage.py:169-192; SPEC.md:411-412|same; T3 recomputes|
|1|E6 log times and values: 2216760, 2236043, 2242225, 2246044, 2249071, 2309080, 2309082, 20, 19, -10625, 10624, 35|run ss06-final-l1 r-s1 stage.log:2962-3001|same lines|
|1|how-to log lines: 0, 100000, 200000, 200006, 210009, 210011, 2400000, 13, 10|run ss06-final-l1 r-s1 stage.log:1-9,2400 end|same lines|
|2|E6 log times and values: 7088025, 7107494, 7113678, 7117497, 7120524, 7175573, 7175575, 7175576, 6, 5, -4121, -2539, -4119, -2542|run ss06-final-l2 r-s1 stage.log:7088025 area|same lines|
|2|E7 log times and values: 200000, 682844, 682970, 683108, 695872, 2373543, 1|run ss06-final-l2 r-s1 stage.log:4,201-203,269,591|same lines|
|2|E8 log times and values: 2454543, 2727951, 2813562, -8, 2, 6848, 2334|run ss06-final-l2 r-s1 stage.log:698,1395,1509|same lines|
|2|how-to log lines: 0, 100000, 200000, 200006, 206186, 682844, 716058, 2373543, 2454543, 2813562, 7579537, 8900000, 25|run ss06-final-l2 r-s1 stage.log:1,2,4,5,6,201,209,591,698,1509,5080,8900000 END|same lines|
