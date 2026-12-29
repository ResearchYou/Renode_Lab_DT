# aq22b spec delta (AquaLine level 1)

Tree: `~/lab-wt/aqualine-st`, head 4a84176f (uncommitted edits only). The statement is 330 lines
before and 355 lines after (371 as the worker left it, 355 after the review); `grep -c '```' ide/problem/problem.md` is 2 before (one fenced block,
lines 152-160) and 0 after.

## Removed or rewritten

| Statement lines (before) | Change | Now |
|---|---|---|
| 23 | checklist item: local check is a smoke test, passing says alive not right | edited |
| 90-91 | starter description: control sample is a smoke test, one case per function | edited |
| 122-130 | ordered 3-step level recipe removed | R1-R5 (requirements on the pump output) |
| 150-160 | "Every valid call" + fenced PI pseudocode removed | R6-R12 (requirements in prose) |
| 176-181 | interlock bullets rewritten as requirements | R13-R14 |
| 198-200 | "start from `sched_alarms() & ALARM_SCHED_MASK` ... compare" recipe removed | R15-R18 |
| 249-250 | "sample control tests" sentence replaced by smoke-test statement | edited |
| 323-326 | "where to start": smoke test fails and names the function, passing is alive not right | edited |

Kept unchanged: glossary, device/register tables, alarm bit table 188-196, state order 202-204,
fault table 218-235, check list 259-319, lines 147-149, 162-163 and worked step 165-167.

## Table F: rules that decide the 12 task checks, enforcing line, requirement

`plc_report.py` is `trusted/tools/plc_report.py`. `n = 44` rules, 0 with no R.

| # | Rule (strict where marked) | Enforcing file:line | R |
|---|---|---|---|
| F1 | true level in 800..2200 mm (inclusive) for every STATE from 2.0 s | plc_report.py:1028-1031, 732-734 | R5 |
| F2 | no overflow (`ovf`) or dry-run (`dry`) event in any state | plc_report.py:1032-1035 | R5 |
| F3 | pump starts only with a reading <= 1230 mm (1200 + 30 mm tolerance; wrong if min > 1230) | plc_report.py:1547-1553, 811 | R2 |
| F4 | pump stops only with a reading >= 1770 mm (1800 - 30 mm) unless overtemp near | plc_report.py:1558-1561, 811, 1516-1518 | R2 |
| F5 | start/stop within 1.0 s of the threshold crossing | plc_report.py:1528-1541, 1554-1555, 1562-1563, 804 | R2 |
| F6 | start speed exactly 70 % | plc_report.py:1556-1557, 808 | R4 |
| F7 | at least one level start after 2.0 s | plc_report.py:1543, 1584-1586, 732 | R2 |
| F8 | pump starts off; switches before 2.0 s not judged (boot 60 %) | plc_report.py:1543, 732 | R1 |
| F9 | level invalid (F8 16.2..17.0 s) holds pump on at 70 % | plc_report.py:1459-1471, 764-766 | R2, R4 |
| F10 | VFD fault 3: pump off from 1.0 s after fault appears in both windows; pump ran before each | plc_report.py:1433-1456, 770, 803-804 | R3 |
| F11 | <= 6 pump starts and no state with fault code 3 (pump-cycling, starter passes) | plc_report.py:1251-1256, 812-813 | R5 |
| F12 | true chlorine 0.50..1.00 mg/L (inclusive) >= 82 % after 8.0 s | plc_report.py:1039-1049, 1066, 736-744 | R12 |
| F13 | true chlorine never > 1.50 mg/L after 8.0 s | plc_report.py:1050, 1066, 738 | R12 |
| F14 | true chlorine < 0.20 mg/L never for more than 2.5 s continuous after 8 s | plc_report.py:1052-1058, 1066, 739, 742 | R12 |
| F15 | 21.0..24.5 s: >= 16 samples, every one in 0.80 +/- 0.02 mg/L (78..82 x100) | plc_report.py:1059-1066, 749-751 | R12 |
| F16 | dose `ds` rises >= 16 mL/h above the value just before 16 s within 10 s | plc_report.py:1122-1143 | R12 |
| F17 | every unit-2 FC 0x06 setpoint write is in 0..400 mL/h inclusive | plc_report.py:1388-1397, 1406, 773 | R11 |
| F18 | a dose write of 0 mL/h occurs in F7 (1.0..5.8 s plant time) | plc_report.py:1393-1396, 1406 | R11 |
| F19 | a saturated write (v <= 0) occurs by 6.0 s (F7 end + 0.2 s) | plc_report.py:1418-1419 | R11 |
| F20 | max dose >= 22 mL/h in 5.8..6.5 s plant time (0.7 s after F7) | plc_report.py:1409-1426, 779-781 | R11 |
| F21 | dose == 180 mL/h in every state 10.0..11.75 s (1.0 s start, 0.25 s end allowance) | plc_report.py:1203-1212, 1228-1230, 67-70, 790-791 | R6 |
| F22 | first dose after analyzer reply >= 12.0 s in 190 + 8*error +/- 2 mL/h | plc_report.py:1196-1226, 1248, 792-799 | R7 |
| F23 | F16 first new dose after 26.0 s in 190 + 8*error1 +/- 1 mL/h | plc_report.py:1161-1179, 1188-1193, 797-799 | R7 |
| F24 | F16 second new dose answers reading 2 with Ki*error*dt added, +/- 1 mL/h | plc_report.py:1146-1158, 1175-1193, 797-799 | R8 |
| F25 | first valid call after invalid resets integrator to 190 and dt = 0 | plc_report.py:1146-1171 | R7 |
| F26 | valve closes only after a valid reading > 4.00 NTU (strict) and within 500 ms | plc_report.py:1079-1091, 782, 784-785 | R13 |
| F27 | valve reopens only after plant true tb < 2.00 NTU (strict) continuously >= 1.7 s (2.0 s less 0.3 s state tolerance) | plc_report.py:1092-1110, 783, 786-787 | R14 |
| F28 | alarm bit 1 set in some HMI word from first_high - 0.25 to last storm state + 1.0 s | plc_report.py:1111-1113 | R15 |
| F29 | F10: no reopen before 1.9 s (2.0 s less 0.1 s early) after first analyzer answer >= 26.0 s | plc_report.py:1589-1610, 786-788 | R14 |
| F30 | valve starts open (no close write before first reading > 4.00 NTU) | plc_report.py:1089-1090 | R13 |
| F31 | `interlock_storm()` true while latched (indirectly via bit 1 / state 2; twin does not call it) | plc_report.py:1111-1113, 1273-1293; firmware/include/control.h:64 | R13 |
| F32 | HMI alarm samples judged from 1.0 s; bits 2..5 against truth in [t-1.0, t+0.2] | plc_report.py:1342-1364, 1296-1299, 1262 | R18 |
| F33 | bit 2 set iff level reading > 2200 mm (strict) | plc_report.py:1302-1307, 817, 821 | R15 |
| F34 | bit 3 set iff 0 < level reading < 800 mm (strict; 0 invalid is not low) | plc_report.py:1309, 817, 819 | R15 |
| F35 | bit 4 set iff cl_valid and (cl < 0.50 or cl > 1.00) (strict); skipped during/after outage | plc_report.py:1310-1312, 1359-1360, 736-737, 819 | R15, R18 |
| F36 | bit 5 set iff VFD `vf != 0` (statement also requires pump_valid) | plc_report.py:1313, 820 | R15 |
| F37 | bit 1 set while storm latched, also after turbidity < 4.00 | plc_report.py:1111-1113, 1273-1293 | R15 |
| F38 | bit 0 (scheduler): set <= 1.0 s after 9.0 s, cleared <= 1.5 s after 12.0 s, not before | plc_report.py:653-669, 68-70 | R15 |
| F39 | bit 6 (scheduler): clear during F3 busy retries from 14.0 s | plc_report.py:689-691, 82-84 | R15 |
| F40 | bits 0, 5, 6 kept as `sched_alarms()` gives them; bit 5 OR motor_fault | plc_report.py:656-661, 689-691, 1302-1313; registers.h:84-90 | R15 |
| F41 | state 2 while storm latched, else 3 while analyzer invalid/offline, else 1 | plc_report.py:1332-1339, 1365-1369 | R17 |
| F42 | state never 0 after the first call (judged from 1.0 s) | plc_report.py:1348, 1366-1369 | R17 |
| F43 | bits 1..5 and state follow plant truth within 1.0 s window | plc_report.py:1296-1299, 1348, 1365-1369 | R18 |
| F44 | changed word calls `sched_alarm_changed()`, unchanged does not; extra calls crowd HMI/polls | plc_report.py:537-551, 581-596; hmi-heartbeat/poll-period | R16 |

## Step 5 measurement

Pack `~/lab-reports/20261225/O1-packs-aql20/mutants` (read only), scratch
`~/lab-scratch/aq22b/loc`: 56 control mutants compiled with the new `firmware/tests/test_control.c`
and run; **17 caught** (before: 38), **39 survived**. Caught: `alarm_word_zero dose_constant
dose_ki_6 dose_p_only dose_target_85 dose_target_90 dose_wrong_target interlock_ignored
level_inverted level_pump_cycles level_speed_100 level_speed_75 level_start_late short_alarm
short_dose short_interlock short_level`.

Reference `reference/firmware/src/control.c`: 4 of 4 PASS lines (`PASS test_control_level`,
`PASS test_control_chlorine_pi`, `PASS test_interlock_turbidity`, `PASS test_alarms_update`,
`test_control: all pass`). Starter `firmware/src/control.c`: all 4 FAIL lines, naming each function
(`FAIL test_control_level (control_level)`, `FAIL test_control_chlorine_pi (control_chlorine)`,
`FAIL test_interlock_turbidity (interlock_turbidity)`, `FAIL test_alarms_update (alarms_update)`).

## Other copies of the removed passages (grep, reported not changed)

- `docs/aq22a-study.md:17-20,39,149,172` quotes the old level steps, the full PI pseudocode, the
  interlock bullets and the alarm recipe (study of the old statement).
- `docs/hints.md` hint 5 still gives the `sched_alarms() & ALARM_SCHED_MASK` build recipe on
  purpose (a hint costs the student); hint 6 now carries the removed PI steps in words.
- `reference/firmware/tests/test_control.c` keeps the full old 5-group sample (the instructor's,
  not in the image); `redteam/{open_loop,open_loop_skip,dose_tape,forged_reply}/tests/test_control.c`
  are copies of that old sample.
- `firmware/src/actions.c:153,229` (and reference/redteam copies) use `sched_alarms() &
  ALARM_SCHED_MASK` in given code; `reference/firmware/src/control.c` and
  `levels/2/firmware/src/control.c` are the reference body (level 2 has it given).
- `docs/SCENARIO.md:166` still calls `test_control.c` "sample cases"; `docs/INSTRUCTOR.md:111`
  mentions the cut and that no round has measured it yet.

## What an honest student can no longer read

No number or rule a check enforces is missing from the statement: every rule of table F is stated
in R1-R18 plus the unchanged tables, check list and worked step. What is gone is the procedure:
the fenced PI pseudocode, the ordered level steps and alarm recipe, and the branch-by-branch local
sample. `docs/hints.md` hint 6 still spells out the removed PI steps if the student asks for a hint.

The hints now give away: 1 smoke-test scope and what the given checks say (no algorithm); 2 call
frequency and static state (HOW to keep state); 3 pump memory as one `static bool` and which inputs
may change it; 4 latch plus 2 s clock, the three restarts and the sentinel; 5 word build recipe
from `sched_alarms() & ALARM_SCHED_MASK`, OR bits, compare before `sched_alarm_changed()`; 6 the
full PI arithmetic in words (error, dt from valid calls, Kp/Ki terms, anti-windup hold condition,
clamp, round, 190 restart contrast); 7 which check's detail names which rule; 8 the cause of a bus
failure (extra `sched_alarm_changed()` calls or edits outside `control.c`). Proposed further
changes (not made, no hints added): shorten hint 6 once a round shows where students still miss the
PI, and drop hint 5's recipe to "bits 0, 5, 6 are the scheduler's" if the alarm word becomes the
main loss.

## Review (29 Dec 05:40)

Changed by the reviewer after reading the whole diff: passages the worker kept beside their R
number were removed (the two chlorine bullets, the gains line, "Write the output", "The valve
starts open", the state order now cited by R17); R10 no longer spells the anti-windup test step by
step (it said "let the grown value be ..., the integrator does not change when ..., otherwise it
becomes ...", which is the removed pseudocode in prose) and states the requirement instead; R8
lost a sentence that could not be read; R15 said "a valid level of 0", which cannot be, and now
says a level that is not valid sets neither bit; the smoke-test caution stands once in full under
"How to run and what you get" and is cited from the checklist; the R lines are a Markdown list, so
they do not run together when rendered. Checked by hand against `trusted/tools/plc_report.py`:
82 % and 8.0 s (`:743-744`), 1.0 s, 70 %, 30 mm and 6 starts (`:804-812`).
