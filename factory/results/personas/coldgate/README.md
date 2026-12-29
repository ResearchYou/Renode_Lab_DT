# ColdGate persona rounds

## Round 1, 26 Dec 2026, images `renode-lab/coldgate:cg12-l1` and `cg12-l2`

Commit `0fd35b1a` (`coldgate/scenario`), digests `6effca484810` and `f1f5902ef69f`. Six
sessions per level, 180 persona minutes, two at a time, hints from
`factory/personas/hints/coldgate-cg12.md`, quick check
`bash /workspace/firmware/tests/run.sh` (the host suite the statement names). Level 1 ran
14:36 to 15:06, level 2 15:07 to 15:43. Tables: `round_table.py . --tag cg12-l1` (or `-l2`);
session folders `cg12-l<n>--<persona>--<time>` beside this file.

| Level | Passed in budget | First judged run | Minutes at pass (of 180) | Hints | Typed lines | SUS |
|---|---|---|---|---|---|---|
| 1 | 6 of 6 | 3 (Andrei, Cristian, Sofia) | 58, 59, 66, 141, 158, 162 | 1 (Darius) | 157 to 230 | 47.5 to 75 |
| 2 | 6 of 6 | 5 (all but Ioana: 17 of 18, then 18) | 29, 34, 40, 60, 85, 98 | 0 | 70 to 137 | 30 to 82.5 |

Gate item (g): PASS at both levels (not every session passed on its first run).

### What the round says

1. **Level 1 sits where it should.** Three sessions needed a second or third judged run,
   the two beginners finished with 18 and 22 minutes to spare, one hint in six sessions.
2. **Level 2 is at the easy edge.** Five of six passed on their first judged run and the
   slowest used 98 of 180 minutes. The starter of level 2 is the level 1 reference (15 of
   18 checks green before a line is typed); the work is one queue and a round robin, 70 to
   137 lines. The gate's rule passes it by one session. Not changed on this evidence alone:
   with a quick check that covers the level's rules, a first judged run that passes is what
   a careful student does. The number to watch is the minutes: a budget of 120 would still
   have held all six.
3. A passing first run with the quick check is not comparable with the rounds of 24 and 25
   December that ran without one (VoltChain, GridSync: see their write-ups).

### Findings about the text (checked against the student files, for `cg13` text pass)

1. **`struct pollfd` does not build on the board** (level 1). The starter has no poll loop
   and the statement does not name `zsock_pollfd` / `ZSOCK_POLLIN`; four of six lost 5 to 15
   minutes and a build on "array type has incomplete element type struct pollfd" (Ana,
   Darius, Ioana said so; Sofia's first block). The host suite cannot show it: it does not
   build `gateway.c` for the board. One line in the statement's notes or the two includes in
   the starter remove a trap that teaches nothing about Modbus.
2. **Level 2 starter contradicts the statement**: `firmware/src/gateway.c:2` says a reply is
   awaited for 200 ms, `problem.md:64` and `:111` say the response timeout is 300 ms (Ana).
3. **ADU, SCADA, RTU and MBAP are used before they are explained** (Sofia at both levels,
   Darius, Andrei on "MBAP"). ADU is in the first table of the statement without expansion.
4. "T3.5 and T1.5" named as confusing by five sessions: the statement gives the numbers but
   not what the names stand for (character times).
5. Lab-wide, not ColdGate's: the typed-line count is shown only after the edit (Andrei,
   Cristian, Darius, Sofia, Ioana); three sessions had a block over its allowance at level 1.

## 29 Dec 23:57: `cg17-l1`, `cg17-l2` are the images of record; no new round

Gate item (g) reads UNKNOWN for `cg17`: no persona session ran on these tags. What a participant sees is the
same: the surfaces extracted from `cg17-l1` and `cg17-l2` (`session.py extract`, 18 and 17 files) do not
differ in any path from those of `cg15` (`~/lab-sessions/logs/prep-marks.txt`). The images differ in the
grader only (the run is cut into slices with a mark between them, labkit 1.7.0, so that a stopped run says
how far it came). Flown on `cg17`: 31 and 20 mutant rows as EXPECTED, and the 16 margins are those of `cg15`.
The rounds on `cg15` are taken to speak for `cg17`; the next change a participant can see gets a round of
its own.
