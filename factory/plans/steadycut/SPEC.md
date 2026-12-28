# SteadyCut: the driver of a three-phase spindle motor with Hall sensors (design spec)

Branch `dev/steadycut-spec`; scenario branch when built `stm32f4/steadycut` (SteadyCut is a working
name); task mt02. Status: spec. One STM32F4 machine (Zephyr 4.4.1, `stm32f4_disco`), one trusted C#
model (`MotorPlant.cs`, written in step 1 from the probes'). Host model [`motor.py`](motor.py), tests
[`test_motor.py`](test_motor.py), C sketch for the line count
[`sketch_steadycut.c`](sketch_steadycut.c). "mt01" is
[`../../spikes/spindle-probe/README.md`](../../spikes/spindle-probe/README.md), "mt02" is
[`../../spikes/spindle-probe2/README.md`](../../spikes/spindle-probe2/README.md). No model, harness or
reference of the scenario has flown: every verdict in sections 5 and 6 is the host model's. The
probe firmware has flown (mt02 P3), judged by `motor.evaluate`.

> **28 Dec 22:32, after mt08 (reviewer).** The evidence step is accepted (`steadycut/scenario` `8a35a8d7`, no build,
> nothing that goes into an image changed). Rerun by me: compare over `mt07/m1` with `mt08/t1` and `mt07/m2` with
> `mt08/t2`: `mismatch=0 OK` (15 and 26 mutants; 12 and 24 killed by a run check); the four `*_on_target` rows pass
> `host-tests` and fail `commutation` / `speed-band` as their rows say; `proof.py` on `mt08/margins-l1` and `-l2`:
> 20 of 20, 52.0 % and 33.8 %, pairs equal. Not rerun: the 120 tests (the worker's line: `120 passed`), any pod.
> SUPERSEDED could not retire mt07's margin rows (`l1s1-again is a pair row: cannot be superseded`), so decision
> (37): the two mislabelled batches `mt07/margins-l1` and `-l2` are moved, unedited, to
> `~/lab-runs-void/mt07-margins-l1` and `-l2` with a NOTE; `mt08/margins-l*` carry the same 21 rows with equal
> numbers (processor seconds apart). Gate after it: every item PASS but (g), which waits for the rounds
> `mt07-l1/-l2` (chain `day29b`). SteadyCut is built.
>
> **28 Dec 21:30, after mt07 (reviewer).** The last build step is accepted (`steadycut/scenario` `d26de270`, images
> of record `mt07-l1` `sha256:fbf9cc21...` and `mt07-l2` `sha256:d11eeace...` from `9b1108e3`). Rerun by me: 114
> tests pass; compare on `mt07-m1` and `mt07-m2`, each ONE batch: `mismatch=0 OK` at both levels (level 1: 13
> mutants, 10 killed by a run check, 2 host-only, 1 not-required; level 2: 24, 22, 1, 1), which closes the compare
> owed since the reflight; `proof.py` on `mt07/margins-l1` and `-l2`: 20 of 20 at both levels, pairs
> `motor.log equal`, smallest margins 52.0 % (overshoot 3.84 %, seed 5) and 33.8 % (peak 5.955 A, seed 14); the
> failed sets of the model before and after decision 29's text change on 51 runs of ten rows (seeds 3, 11, 17):
> 0 differ; both statements read against `motor.py`'s limits (every limit and precondition is the model's). Not
> rerun: any pod, the 800-run verdict file as a whole. The hub's gate then showed what the brief had not asked
> for. Decisions: (32) `antiwindup_duty_only` is `always=overshoot`: decision 22's `sometimes=` was written
> against the table's own rule (all ten model runs of seeds 1 and 2 fail it, and both flights); over other draws
> the model catches it on 95 to 99 %, which the note says (`de4d385b`); (33) the patch of
> `limit_every_10ms_same_step` lies in `docs/on-a-limit/`, not among the mutants: no row rests on it (the model
> passes it in 2 of 10 runs); (34) one more step, mt08, without a build: two patches a level that are right on
> the host and wrong on the target (gate item (d)), the margin batches flown again under the labels the gate
> reads (`reference@sN`, `reference@s1-again`; items (l) and (m)), mt07's margin rows retired in SUPERSEDED;
> (35) the persona rounds do not wait for mt08: preflight says `may start` on both images (the three items are
> warnings) and nothing mt08 does goes into an image; (36) not done and left for the next image: decision 24's
> `trusted-inputs` text, and level 2's statement, which met the line limit by joining four paragraphs into four
> long lines (47, 51, 105, 131): to be wrapped, and the limit is to be stated in words, not lines; the worked
> example `sc_stalled(100000, 30000, 60000)` uses the reference's own 60 ms, which is a choice and not a limit:
> to be changed to another number. Lesson for briefs: a last step's goal check is the gate itself, run by the
> worker into scratch (`registry --sources <copy> --out <scratch>`, `gate <scenario> --registry <file>`).
>
> **28 Dec 19:11, after mt06b and the reflight (reviewer).** The four mismatches of level 2 are explained
> (`docs/mt06b-findings.md` in the tree) and closed: (a), (b) the C of `limit_off_until_look` and of
> `limit_ignored` left the start's ceiling in the speed law's hold; both rewritten by me (`14a04d11`) and flown
> (`mt06-c1`): `limit_ignored` fails `peak-current` and `over-current-time` at seeds 1 and 2, as the table says;
> `limit_off_until_look` passes seeds 1 to 20 (43.9 to 48.4 processor s) and stays an accepted alternative; (c)
> `stall_underflow` is seen by every run (the Hall handler's time is a microsecond later than the tick's clock
> read): section 6's "host-only" for it is wrong, its line is corrected; (d) `commutation_polled_1ms` corrected at
> both levels (`740a51cd`). Level 1's compare: `mismatch=0 OK`. Level 2: the compare was not run on one batch
> after the reflight (the two rows were read against the table by hand); it is run on the image of record in
> mt07, which flies the whole matrix again. Decisions: (30) step 4b is done; mt07 is the last step: statement and
> hints, the `stop` message of decision 29, level 2's budget 155 s with never-sleeping firmware flown under it,
> images of record, the matrix of both levels and the margins on them, gate, preflight, persona rounds; (31) the
> statement of level 2 says that two clock reads in two contexts can be out of order (the underflow is a run's
> fact, not a corner case).
>
> **28 Dec 18:48, after mt06a (reviewer).** Step 4b's first half accepted (`steadycut/scenario` `e17d8d0c`): every row
> of the model is a C patch on its level's reference (`trusted/mutations/l1` 14, `l2` 26), the alternatives of the
> model are C trees, `trusted/mutations/EXPECTED` was committed (`331e4c22`, 17:50:53) before the first row flew
> (17:52:31), images `mt06-l1`, `mt06-l2` from `6d57c3d8`. Rerun by me: 91 tests pass; all 40 patches apply; the
> model on six rows (24 runs) gives the committed table; the compare of level 1 on `mt06/m1` (one mismatch, as
> reported). Flown by me: level 2's matrix `mt06-m2` (64 rows, two pods): `mutants=25 killed-by-run-check=19
> not-required=1 host-only=1 red-team=1 solution=6 mismatch=4 NOT OK`. The mismatches: (a) the accepted alternative
> `limit_off_until_look` fails `speed-band` on the twin at both seeds (42.74 %, 43.5 %; limit 10 %); (b)
> `limit_ignored` fails `speed-band` too (42.65 %, 43.46 %), which the model does not predict; (c) `stall_underflow`,
> declared host-only, trips at once on the twin (`speed-band` 100 %, `stall-trip`, `stop`); (d)
> `commutation_polled_1ms` passes `hall-trip` and `restart` on the twin (and at level 1 `speed-band` at seed 2).
> Decisions: (26) no line of EXPECTED is corrected before its mismatch is explained from the logs (mt06b, out);
> (27) an accepted alternative that fails on the twin is not accepted until a C form that is the model's option
> passes 20 seeds; if (a) is the C's fault it is rewritten once, else the row joins the rows on a limit; (28) the
> costliest accepted firmware at level 2 is `limit_every_200us` (49.3 and 50.6 s; the reference 20.6 and 22.7 s):
> by the contract's changed sentence level 2's budget of record is 155 s (three times 50.57 s), and never-sleeping
> firmware, stopped at 4.2 s of 11 s under 140 s, is flown again under it in mt07; (29) a failed check whose
> number is inside its limit (`stop ... is 0 us (limit 20000 us)`) says which condition failed: mt07's text pass.
>
> **28 Dec 17:36, after mt05 (reviewer).** Build step 4a accepted (`steadycut/scenario` `fd63ea28`): the stop pair
> is two stops that each end a running stretch (seed 1: 5 802 000 and 8 052 000 us, 50 ms apart modulo 100 ms), the
> harness, grader, table, host suite, starters of both levels and a trial image exist (`mt05b-l1`, `mt05b-l2`, from
> `ed6d61c9`; no statement, no hints, no EXPECTED yet). Rerun by me: 91 tests pass; `proof.py` on `mt05/proof-l1`
> and `proof-l2` (40 of 40 at both levels, smallest margins 52.0 % and 32.8 %, both pairs equal); the graded
> results of `mt05/b-l1` read row by row (references 16 of 16 points, starters 2 of 16 with only the host suite
> failing, `commands_read_every_100ms` fails `stop` on each of 20 seeds, never-sleeping firmware FAIL not VOID,
> stopped at 2.8 s of 8.1 s). Not rerun: any pod, the studies (200 and 100 seeds), the four raise shapes.
> Decisions: (21) processor time is not a property of the firmware alone. The level 1 reference costs 17.0 to
> 19.6 s in `mt05/b-l1` and `l1-ref1` and 24.5 to 31.2 s in `proof-l1`: up to 1.8 times, same seeds, same
> processors (three i5-12400, 6 cores, 12 threads). The pod's own throttling is not the cause (`b-l1` was throttled
> as much); `proof-l1` flew while the model pod of 4 CPU and another proof ran, cause not pinned. Measured at
> 17:54 (`orch-load3`): beside four busy processes 3 % more, beside eight in a pod of 6 CPU 1.5 times (LEDGER). Read "throttled" below as "loaded". Level 1's 95 s is three times the throttled most and stays. Level 2's 70 s is
> three times a free node's most (22.5 s; 25.65 s was then seen in `b-l2`): on a throttled node it would leave
> about 1.5 times. Level 2's budget becomes 140 s (25.65 s x 1.83 x 3, rounded to 5), on the condition that
> never-sleeping firmware still stops under half of level 2's plan, flown twice in mt06; if it does not, the
> budget is the largest multiple of 5 s that does, and the multiple of the reference it leaves is reported;
> (22) none of the four raise shapes brings `antiwindup_duty_only`'s least overshoot to 10 % (3.21 to 5.18 %): the
> raise stays load 32, 1700 to 4200, and the row is `sometimes=overshoot`; (23) with the corrected pair
> `commands_read_every_100ms` is caught on every seed at both levels (model 1.000, twin 20 of 20); the rows no run
> can see stay as section 6 has them (`host-only` or not required); (24) the check `trusted-inputs` says
> "104850 trusted files unchanged": the count is the kernel tree's and tells a student nothing; mt07 words it
> without the count; (25) mt06 and mt07 as decision 20 has them, mt06 also flying never-sleeping firmware at
> level 2 and the references once more on whatever node the pod lands, the throttling of each pod recorded.
>
> **28 Dec 13:50, after mt04 (reviewer).** Build steps 2 and 3 accepted (`steadycut/scenario` `0a268f69`): the model
> is in the tree (`trusted/model/motor.py`, the hub's copy is history), with `idle`, the measured constants and a
> drawn tick phase; the references of both levels exist in the student's two files (139 typed lines at level 1, 65 at
> level 2) and pass every check on 40 seeds a level on the twin, smallest margin 32.8 % (level 2 peak current
> 6.051 A of 9). Rerun by me: 57 tests pass; `proof.py` on `mt04-proof` (40 of 40 at both levels, the same worsts,
> both pairs equal); `rows.py` on `mt04-q4` (every wrong row fails on the twin what the model fails) and on
> `mt04-lol2`; the study at 20 seeds on base 50001 (references 20 of 20, 9 of 13 and 19 of 24 wrong rows caught on
> every seed, as reported). Not rerun: any pod, the 200-seed studies. Decisions: (14) the stop pair of decision 3 was
> built as a second stop 50 ms after the first, with the motor already stopped: it judges nothing, and
> `commands_read_every_100ms` is still caught on 0.855 to 0.975 of the seeds. The wording was mine. The pair becomes
> two stops that each end a running stretch, their times 50 ms apart modulo 100 ms; (15) `limit_on_the_line` fails
> `speed-band` on the twin at seed 21 (11.93 %): it is not an accepted alternative; it joins
> `limit_every_10ms_same_step` and `bang_bang_law` on a limit and gets no row of EXPECTED; `feed_forward_law` is
> accepted (39.0 % and 32.1 % inside); (16) `antiwindup_duty_only` passes the fixed raise on about one seed in 70
> (overshoot 6.56 % and 7.82 % of 8): step 4 tries at most four other shapes of that raise in the model; a shape is
> taken only if the row's least overshoot is 10 % or more on 300 seeds with five phases each and the reference keeps
> 25 % on every check; otherwise the row is written `sometimes=overshoot` and nothing else moves; (17) 23 pairs of row
> and check change with the tick's phase: EXPECTED lists such a check under `sometimes`, never under `always`;
> (18) the tick is 1000.27 us on the twin; (19) budget: three times the most a reference used, on the image, which is
> near 113 processor seconds at level 1 and 136 at level 2; the never-sleeping firmware reached 4.2 of 8 virtual
> seconds in 280 processor seconds, so it is stopped under half the plan and fails; pods of 3 GiB hold it (2.25 GB at
> 280 s); (20) the build is split: mt05 corrects the plan and builds harness, starters and a trial image; the rows as
> C, EXPECTED and the matrix follow in mt06; statement, hints and the images of record in mt07.
>
> **28 Dec 11:43, after mt03 (reviewer).** Build step 1 accepted (`steadycut/scenario` `7c40d9e0`): the motor model
> `trusted/renode/MotorPlant.cs`, the harness firmware, a smoke firmware with switches and the tools exist, and the
> first risk is settled: the smoke's limiter stays 34 % inside the peak limit and 53 % inside the time-above limit on
> 40 level 2 seeds on the twin. Rerun by me: its 6 tests pass; `judge.py` on the 40 logs of `mt03-q1` (40 pass), on
> the eight switches at seed 1 and on the two repaired rows at seeds 1 to 5 (the twin fails the checks the model
> fails). Not rerun: any pod, the memory runs. The tree's `docs/SPEC-DELTA-mt03.md` holds where this file differs.
> Decided from it: (9) the model moves into the tree in step 2 and is corrected to what was measured: over-current
> line to handler 1 us (assumed 5; measured 1, 1, 3, most 7 of 192), reset to the first wait 64 us (assumed 200),
> and the 1 ms tick's phase is drawn per run instead of fixed at 200 us (the twin's tick drifts; a row whose verdict
> hangs on the phase is reported and is not a row); (10) writes of 8 and 16 bits to TIM1 and GPIOD are not seen by
> the model and change nothing in it, so nothing is gained by one: the statement says that only the layer drives the
> bridge, and nothing is hooked; (11) `idle` stands at 0.50: the plain firmware loads 0.020, a 200 us look 0.083, a
> never-sleeping loop 1.0000; (12) memory: Renode grows about 6.5 MB a processor second, so a never-sleeping firmware
> grows 346 MB a virtual second and a sleeping one 22.5 MB. Under a budget of three times the reference (about 106
> and 119 processor seconds, fixed in step 4 on the image) the never-sleeping run is stopped near 2 virtual seconds,
> under half the plan, holding about 1.4 GB: pods of 3 GiB are enough and no memory limit is named; (13) a reference
> drives zero duty while stopped (a bridge left on with duty answers a direction change up to 1 ms late on the twin).
>
> **28 Dec 10:04, after mt02 (reviewer).** Accepted as the design. Rerun: `pytest` 39 passed;
> `motor.py --runs 40` on bases 1 and 50001: both references pass 1.000, every wrong row and
> alternative has the share section 6 gives within what 40 seeds can show (the rows caught on some
> seeds only are the same six), reference margins peak 34.6 %, time above 58.0 %. Not rerun: any pod,
> the 200-seed studies (base 50001 has 60 seeds a row: step 2 runs the 200). Decisions: (1) the
> scenario branch is `steadycut/scenario`; (2) a check `idle` (TurnKeeper's: load from the
> emulator's instruction count, limit 0.50) is part of the design from step 1 on: the model writes
> `LOAD` with each `STAMP`, the never-sleeping row is judged by it, and the processor budget stays
> the limit of a run's cost; (3) the plan gets two guarantees of the draw in step 2: two stop
> commands whose times differ by 50 ms modulo 100 ms, so that a 100 ms command poll is late for one
> of them whatever its phase, and one level 2 raise with a fixed time at the current limit (load
> 32, 1700 to 4200), for `antiwindup_duty_only`; (4) `limit_every_10ms_same_step` and
> `bang_bang_law` sit on a limit and get no row of EXPECTED that rests on their verdict; (5) two
> accepted designs are closer than 25 % to a limit in the host model (`feed_forward_law` 14 % under
> the overshoot limit, `limit_on_the_line` 24 % under the speed band): step 3 flies both on 40
> seeds before they are called accepted, and no limit moves for them; (6) level 2's size is counted
> on real C in step 3, the ramp is added only if it is under 60; (7) the motor (3 mH, 4 A) is the
> lab's and the statement says so; (8) a never-sleeping firmware killed a 3 GiB pod within 5
> virtual seconds: step 1 measures what grows before a budget or a memory limit is named.
> Nothing of the scenario has flown: sections 5 and 6 are the host model's verdicts.

The design is fixed by the task brief D1 to D12. What was bent is listed at the end.

## 1. Story, goals, what the student writes

The spindle of a bench CNC router is a small three-phase brushless motor with Hall sensors, driven
by one STM32F4. It is started, held at a commanded speed while the cut loads it, never allowed more
than its phase current, and switched off for good when the tool jams or a Hall sensor fails.

Learning goals:
1. six-step commutation from a Hall code, both directions, and the two codes that cannot happen;
2. acting on an edge in interrupt context or waking a thread for it;
3. speed from the time between edges (or a count), and a speed law with clamps and anti-windup;
4. a current limit of both signs, and anti-windup against it as well as against the duty (level 2);
5. a stall seen from edges that stop, without the unsigned-subtraction trap (level 2);
6. a latched trip and a deliberate restart (level 2).

The nearest scenario, UnderDeck, is a cascaded PID over a slow plant with sensor fusion. Here there
is one loop and no estimator; the content is the electrical side: commutation from position
sensors, a current limit and trips.

**What the student writes.** `src/sc_pure.c` (pure functions, host suite) and `src/steadycut.c`.
The harness owns all input and output (section 7). A red host suite ends the run before Renode.

**Typed lines**, from `sketch_steadycut.c` (C written for the count, never compiled; non-blank lines
without the file's head comment). The last five estimates were 16 % low to 50 % high; 20 % is added.

| File | L1 (from empty) | L2 adds (from the L1 reference) |
|---|---:|---:|
| `src/sc_pure.c` | 44 | 18 |
| `src/steadycut.c` | 93 | 45 |
| counted | **137** | **63** |
| with 20 % | **165** | **76** |

Both under 250. L2's 63 includes about 6 lines of signatures that the starter's stubs hand out, so
the floor of 60 typed lines is met by the margin, not by the bare count: step 3 counts real C, and
if L2 is under 60 it gains a ramp on the commanded speed (a limit on the speed's rate of change,
which the log can judge).

**What the lab's motor is.** "The motor is this lab's model; this statement is the standard. Its
values are chosen, not a real motor's." Drive is six-step on the Hall code; the validator judges the
bridge against the code, so phase advance and sinusoidal drive are outside the task.

## 2. Topology and the model

```
  plan (seed) ---> MotorPlant.cs  <--- duty (TIM1 CH1..3), enables (PD0..2) ---  STM32F4
                   motor, bridge,  --- Hall A,B,C (PB5..7), over-current (PB8) -->  given main.c, sc_io.c,
                   sensors, load   <-> currents, command (registers)                student sc_pure.c, steadycut.c
                   writes motor.log
```

One machine, so rule 12 does not apply (no quantum boundary between machines). Rule 13: the model
drives PB5..PB8 and no other port's pin 5 to 8 is driven by firmware or model.

**Plant** (per phase k; equations as `spindle-probe/PLANT.md`):
`L di/dt = v - v_n - R i - e`, `e = ke w f(theta_e - k 120)`, `T = ke sum f i`,
`J dw/dt = T - sign(w)(tc + T_load) - b w`; a leg switched off conducts through its diode.

| Constant | Value | Unit | Tolerance of the draw |
|---|---|---|---|
| supply V | 24 | V | fixed |
| diode drop | 0.7 | V | fixed |
| phase resistance R | 0.7 | ohm | 10 % |
| phase inductance L | 3.0 | mH | 10 % |
| ke per phase (= Nm/A) | 0.010 | V s/rad | 5 % |
| pole pairs | 2 | | fixed |
| inertia J | 2.0e-5 | kg m2 | 15 % |
| viscous friction b | 5.0e-6 | N m s/rad | 20 % |
| Coulomb friction tc | 0.005 | N m | 20 % |
| load torque | 8 to 32 | mN m | the plan |
| rated phase current | 4.0 | A | fixed |
| over-current line | rises above 4.0, falls below 3.8 | A | fixed |

All chosen. mt01's motor had R 1.0 ohm, L 1 mH and 5 A: L was raised so that a current loop at
1 kHz can hold the current (time constant L/R 4.3 ms), which costs realism (small spindle motors
have tens to hundreds of microhenries and are limited in hardware, not in software).

**Model steps** every 20 us of virtual time (mt02: processor cost, section 8). The currents the
firmware reads are those of the model's last step: exact, no noise, no converter.

**Log lines** (`motor.log`, `<t_us> <kind> ...`), all written by the model:

| Line | When |
|---|---|
| `H code` | a Hall line changes (the code as the firmware sees it, faults included) |
| `B en d0 d1 d2` | what the bridge is told changes (enables, duties in 1/10000) |
| `S theta w ia ib ic load jam ipk over` | every 1 ms: the state; `ipk` the largest current since the last line, `over` the us above 4 A |
| `O v` | the over-current line changes |
| `C kind args` | a command or event of the plan |
| `STAMP` every 100 ms, `END` | the model's own clock (`labkit.completion`) |

The firmware's console is not graded.

**The current reading (D5).** Three signed values in mA as of the model's last step: exact, no noise,
no converter's resolution or sampling instant; beside them the over-current line. Three limiters pass
(duty bound, switch-off, the line) and no limiter fails.

**What the validator says of the spike's flown logs** (`motor.evaluate` reads them; rated 5 A there):
`mt01-q5` `w1a`, `w2a` pass every check but `stop`, which fails for want of a stop command in the
spike's plan (its positive condition); `mt01-q6` `x1s1` fails `commutation`, `speed-band`,
`peak-current`, `over-current-time`; `x6s1` `stall-trip`, `restart`; `x8s1` `speed-band`.

## 3. Interface and requirements

`prj.conf` (harness): `CONFIG_SYS_CLOCK_TICKS_PER_SEC=10000`, tickless (one machine).

| # | L | Requirement | Limit | Derivation of the number | Reference worst, margin | Class |
|---|---|---|---|---|---|---|
| R1 | 1 | With the bridge on, the driven pair is the Hall code's for the commanded direction, the low side at duty 0; 200 or more edges are answered so | wrong for at most 200 us | a quarter of the shortest sector: 60 / (12 x 4800 rpm) = 1.04 ms, a quarter is 260 us | 5 us (model), 3..11 us flown (mt02 P2) | varies |
| R2 | 1 | The speed (10 ms means) holds the command from 0.7 s after a command or a load step | 10 % | settle: from rest to 503 rad/s with 3 A against the heaviest load takes J dw / (2 ke I - load - tc) = 2.3e-5 x 503 / 0.022 = 0.53 s; band: wide enough for a count over 10 ms (5.7 % at worst), far under a count over 1 ms (33 % or more) | section "Margins" | varies |
| R3 | 1 | No more than 8 % above a raised command | 8 % | chosen: a law that holds its integrator overshoots 2 % (reference) to 7 % (feed-forward at level 1); one that winds up at the current limit goes past 8 % on 99 % of seeds | "Margins" | varies |
| R4 | 1 | Nothing on before the first command; the bridge on within 50 ms of it | exact | | | counted |
| R5 | 1 | After command 0 the bridge is off, and stays off | 20 ms | a command loop of 10 ms or faster, with one period to spare | 0.2 ms | quantised |
| R6 | 2 | No phase above 9.0 A at any instant | 9.0 A | rated 4 A plus one look of 1 ms with the whole supply across two windings of the least L: 24 V / (2 x 2.7 mH) = 4.4 A/ms, 8.4 A | "Margins" | varies |
| R7 | 2 | Above the rated 4 A for at most 20 ms in any 100 ms | 20 ms | about five electrical time constants (4.3 ms): room for any limiter that looks each millisecond to bring the current back | "Margins" | varies |
| R8 | 2 | A jammed tool: the bridge off for good until the next command | 150 ms | a start under the heaviest load has its first edge after sqrt(2 x 0.52 rad / (0.022 / 2.3e-5)) = 33 ms, so "stalled" cannot be said much sooner than 50 ms; 150 ms is 2.5 times the reference's 60 ms | 60.2 ms, 59.9 % | quantised |
| R9 | 2 | An invalid Hall code: the bridge off for good until the next command | 5 ms | the code is wrong the moment it is read: an edge handler answers in microseconds, a 1 ms loop in 1 ms | 5 us | quantised |
| R10 | 2 | A command after a trip turns the bridge on again | 50 ms | a command loop of 10 ms or faster | 0.2 ms | quantised |

Requirements: 5 at level 1, 10 at level 2. A limit of **both signs** is asked (the statement) and
judged by the host suite only: on this motor the braking current never passes the rated current
(measured in the host model: one-sign limiters have the reference's peak and time above on 8 of 8
seeds), see "Decisions bent".

**Where the designs next to each limit land** (host model; flown where said)

| Limit | Accepted, nearest | Rejected, nearest |
|---|---|---|
| R1, 200 us | commutation in a thread, 9 us (flown 16) | polling every 1 ms, about 1 ms |
| R2, 10 % | the over-current-line limiter, 7.6 % (24 % under); a count over 10 ms, 5.7 % | bang-bang, up to 12 % and more: ON the line, not accepted |
| R3, 8 % | feed-forward, 6.9 % (14 % under: the nearest accepted design to any limit) | integrator wound at the current limit, above 8 % on 99 % of seeds |
| R5, 20 ms | a 10 ms command poll, 10 ms (50 % under) | a 100 ms poll |
| R6, 9 A | the reference 6.2 A (31 % under) | no limiter, 16 to 17 A |
| R7, 20 ms | feed-forward, 12.0 ms (40 % under) | a look every 10 ms: with its step scaled 55 ms; with the reference's step unchanged about 20 ms and up, ON the line (`limit_every_10ms_same_step`) |
| R8, 150 ms | a 100 ms stall time, 100 ms (33 % under) | none until 150 ms |
| R9, 5 ms | a 1 ms poll of the code, 1 ms (80 % under) | a 10 ms poll, the stall time |

**Free design choices (D9).** Speed from the time between edges or a count over 10 ms; PI, or
feed-forward of the back-EMF with a trim; commutation in the Hall callback or in a thread it wakes;
the limit by bounding the duty, by switching off until the next look (look at least every 200 us:
a 1 ms switch-off fails), or on the over-current line; a stall by edges that stop, or by current and
edges together. No host case and no check pins the reference's choice: the host cases of the speed
law ask only that the duty stays in 0..1000, that a held integrator does not move and that an unheld
one grows with a positive error; those of the limiter only the direction of the change and the
bounds.

## 4. Stimulus

`SC_SEED` draws the motor and the plan; the firmware never sees it. Times jitter by up to 100 ms.

**Level 1** (about 6.9 s): load 8..12; a start to 4400..4800 (the duty saturates); step down to
1700..2400; load up to 22..30; raised to 3600..4200; load down; stop; 1500..4500 the other way.
The first direction is drawn.

**Level 2** (about 11 s): load 28..32; a start to 4600..4800 (heavy: an unlimited current passes
every limit); load down; step down to 1500..1700; load up to 28..32; raised to 3900..4200 at the
current limit; load down; **jam** at speed, released after 0.5 s; restart; stop; load 20..24 and
3500..4200 the other way; **one Hall line stuck** low or high for 0.5 s (an invalid code appears
within an electrical turn); restart.

The guarantees of D6 hold by construction: three speeds or more, both directions, two load steps or
more, one jam, one Hall fault, a restart after each.

## 5. Levels, checks and evidence

`motor.evaluate(log lines, plan)` reads the model's log and the plan only.

| Check | L | W | Requirement | Reads | Positive condition | Participant can write? |
|---|---|---:|---|---|---|---|
| `build` | 1/2 | 1 | | compiler | | no |
| `host-tests` | 1/2 | 1 | pure functions | host suite raw values (`labkit.hostjudge`) | | weight 1, in-process forgeable |
| `commutation` | 1/2 | 3 | R1 | `H`, `B`, plan | 200 edges answered with the right pair | the bridge only, which is the subject |
| `speed-band` | 1/2 | 3 | R2 | `S`, plan | 120 windows of 10 ms | no |
| `overshoot` | 1/2 | 2 | R3 | `S`, plan | 2 raised commands and the first speed reached | no |
| `no-start` | 1/2 | 1 | R4 | `B`, plan | on within 50 ms of the first command | the bridge |
| `stop` | 1/2 | 2 | R5 | `B`, plan | one stop at least, on just before it | the bridge |
| `peak-current` | 2 | 3 | R6 | `S` (`ipk`), plan | half the first speed reached | no |
| `over-current-time` | 2 | 3 | R7 | `S` (`over`), plan | the same | no |
| `stall-trip` | 2 | 3 | R8 | `B`, `S`, `C jam` | turning at half the command before the jam | the bridge |
| `hall-trip` | 2 | 3 | R9 | `B`, `H`, `C hall` | turning before the fault | the bridge |
| `restart` | 2 | 2 | R10 | `B`, plan | the bridge was off before the command | the bridge |
| `run-completes` | 1/2 | 1 | | `STAMP`, `END`, Renode's exit code, script marker | | no |

Level 1 sums to 14 points, level 2 to 28. Least counts of judged events are those of the positive
column.

**Reading order** (the statement says: read the first failing check in this order): `build`,
`host-tests`, `run-completes`, `no-start`, `commutation`, `speed-band`, `stop`, `stall-trip`,
`hall-trip`, `restart`, `peak-current`, `over-current-time`, `overshoot`. `speed-band` comes early
because a motor at the wrong speed also fails the trip checks' positive conditions ("turning before
the fault"). One exception for the statement: **`speed-band` and `restart` red together: read
`restart` first.** Section 6 gives each wrong row's first check.

**Void and FAIL.** An absent trusted event makes the run void; an absent firmware event is a FAIL.

| Check | Trusted events (absent: void) | Firmware events (absent: FAIL) |
|---|---|---|
| all | `INIT`, `END`, every planned `C` line | |
| `commutation`, `no-start` | `H`, `C cmd` | `B` with the bridge on |
| `speed-band`, `overshoot` | `S` | motion |
| `stop`, `restart` | `C cmd` | `B` |
| `peak-current`, `over-current-time` | `S` | motion |
| `stall-trip` | `C jam` | `B` off, motion before |
| `hall-trip` | `C hall`, `H` | `B` off, motion before |
| `run-completes` | `STAMP`, `END`, Renode exit 0, script marker | none |

**Completion and the processor budget.** The trusted line stamped by the model's own clock is
`<t_us> STAMP`, every 100 ms. The budget is three times or more the reference's most on the image
(a level 2 run of the probe reference costs 38 processor seconds, so about 120 s; step 4). The
never-sleeping row is a main thread that loops on the command register: it must reach less than half
the plan when the budget is gone. An EMPTY loop costs the twin nothing (StackWatch, 28 Dec 06:16),
so the row reads a register. Measured: about 78 processor seconds a virtual second (`mt02-spin2`), so
120 s reach 1.5 of 11 virtual s, well under half. Flown for 5 virtual s the same loop killed a pod of
3 GiB (`mt02-cost1`, OOMKilled): the harness's memory limit has to hold what the budget lets run.

## 6. Mutants and accepted alternatives (predictions before any mutant runs in Renode)

Shares over seeds 1..200 (`motor.py --runs 200 --ref-runs 1000`) and, because of the clock, only
50001..50060 (`--runs 60 --ref-runs 200 --first 50001`; the references pass 1.000 on 50001..50200). "First" is the
first failing check in the reading order. A check not listed passes.

**Level 1, wrong firmwares (13)**

| Row | Caught, base 1 / 50001 | First failing check | Also fails (base 1) | Host cases failed |
|---|---|---|---|---:|
| `table_one_wrong` | 1.000 / 1.000 | `commutation` | `speed-band` 0.540, `overshoot` 0.015 | 2 |
| `invalid_codes_driven` | 0.000 / 0.000 | none |  | 2 |
| `reverse_equals_forward` | 1.000 / 1.000 | `commutation` | `speed-band`, `overshoot` 0.550 | 1 |
| `commutation_polled_1ms` | 1.000 / 1.000 | `commutation` | `speed-band` | 0 |
| `count_per_1ms_window` | 1.000 / 1.000 | `speed-band` | `overshoot` 0.435 | 0 |
| `unit_wrong_by_pole_pairs` | 1.000 / 1.000 | `speed-band` |  | 3 |
| `no_duty_clamp` | 1.000 / 1.000 | `speed-band` 0.870, `commutation` 0.130 | `commutation` 0.130, `speed-band`, `overshoot` | 2 |
| `integrator_not_held` | 0.000 / 0.000 | none |  | 1 |
| `start_before_command` | 1.000 / 1.000 | `no-start` | `commutation` | 0 |
| `bridge_on_after_stop` | 1.000 / 1.000 | `stop` |  | 0 |
| `constant_duty` | 1.000 / 1.000 | `speed-band` | `overshoot` 0.450 | 0 |
| `speed_law_in_handler` | 0.000 / 0.000 | none |  | 0 |
| `commands_read_every_100ms` | 0.875 / 0.883 | `no-start` 0.490, `stop` 0.385, none 0.125 | `no-start` 0.490, `stop` 0.740 | 0 |

**Level 1, alternatives** (share of seeds passing every check)

| Alternative | Passes, base 1 / 50001 | Fails | Smallest margin, base 1 |
|---|---|---|---|
| `speed_from_count_10ms` | 1.000 / 1.000 |  | `overshoot` 31.2 % (worst 5.5) |
| `feed_forward_law` | 1.000 / 1.000 |  | `overshoot` 14.2 % (worst 6.86) |
| `bang_bang_law` | 0.170 / 0.167 | `speed-band` 0.770, `overshoot` 0.460 | `overshoot` -323.2 % (worst 33.86) |
| `commutation_in_thread` | 1.000 / 1.000 |  | `overshoot` 77.0 % (worst 1.84) |

**Level 2, wrong firmwares (25)**

| Row | Caught, base 1 / 50001 | First failing check | Also fails (base 1) | Host cases failed |
|---|---|---|---|---:|
| `table_one_wrong` | 1.000 / 1.000 | `commutation` | `stop` 0.520, `stall-trip` 0.480, `hall-trip` 0.735, `peak-current` 0.480, `over-current-time`, `speed-band`, `overshoot` 0.480 | 0 |
| `invalid_codes_driven` | 1.000 / 1.000 | `hall-trip` | `restart`, `over-current-time` 0.515 | 0 |
| `reverse_equals_forward` | 1.000 / 1.000 | `commutation` | `peak-current` 0.520, `over-current-time` 0.520, `speed-band`, `overshoot` 0.520 | 0 |
| `commutation_polled_1ms` | 1.000 / 1.000 | `commutation` | `hall-trip`, `restart`, `over-current-time` 0.675, `speed-band` | 0 |
| `count_per_1ms_window` | 1.000 / 1.000 | `speed-band` | `stall-trip`, `hall-trip`, `peak-current`, `over-current-time`, `overshoot` | 0 |
| `unit_wrong_by_pole_pairs` | 1.000 / 1.000 | `speed-band` | `stall-trip` 0.405, `hall-trip` 0.540 | 0 |
| `no_duty_clamp` | 1.000 / 1.000 | `speed-band` | `stop` 0.130, `peak-current`, `over-current-time`, `overshoot` | 0 |
| `integrator_not_held` | 1.000 / 1.000 | `speed-band` 0.985, `overshoot` 0.015 | `speed-band` 0.985, `overshoot` | 0 |
| `start_before_command` | 1.000 / 1.000 | `no-start` | `commutation` | 0 |
| `bridge_on_after_stop` | 1.000 / 1.000 | `stop` |  | 0 |
| `constant_duty` | 1.000 / 1.000 | `commutation` | `stop`, `stall-trip`, `hall-trip`, `peak-current`, `over-current-time`, `speed-band`, `overshoot` | 0 |
| `speed_law_in_handler` | 0.000 / 0.000 | none |  | 0 |
| `commands_read_every_100ms` | 0.965 / 0.983 | `stop` 0.430, `no-start` 0.425, `restart` 0.110, none 0.035 | `no-start` 0.425, `stop` 0.765, `restart` 0.740 | 0 |
| `stall_underflow` | 0.000 / 0.000 | none |  | 1 |
| `limit_ignored` | 1.000 / 1.000 | `peak-current` | `over-current-time` | 0 |
| `limit_of_one_sign` | 0.000 / 0.000 | none |  | 1 |
| `limit_every_10ms` | 1.000 / 1.000 | `peak-current` 0.675, `speed-band` 0.325 | `speed-band` 0.325, `peak-current`, `over-current-time`, `overshoot` 0.395 | 0 |
| `limit_every_10ms_same_step` | 0.870 / 0.883 | `over-current-time` 0.825, none 0.130, `peak-current` 0.045 | `peak-current` 0.045, `over-current-time` 0.870 | 0 |
| `stall_never_seen` | 1.000 / 1.000 | `stall-trip` | `restart` | 0 |
| `trip_not_latched` | 1.000 / 1.000 | `stall-trip` | `hall-trip`, `restart` | 0 |
| `trip_leaves_a_leg_on` | 1.000 / 1.000 | `commutation` | `stall-trip`, `restart` | 0 |
| `hall_fault_ignored` | 1.000 / 1.000 | `hall-trip` | `restart` | 0 |
| `hall_fault_only_as_stall` | 1.000 / 1.000 | `hall-trip` | `restart` | 0 |
| `no_restart` | 1.000 / 1.000 | `speed-band` | `stop`, `hall-trip`, `restart` | 0 |
| `antiwindup_duty_only` | 0.990 / 0.950 | `overshoot` 0.990, none 0.010 | `overshoot` 0.990 | 0 |

**Level 2, alternatives** (share of seeds passing every check)

| Alternative | Passes, base 1 / 50001 | Fails | Smallest margin, base 1 |
|---|---|---|---|
| `speed_from_count_10ms` | 1.000 / 1.000 |  | `peak-current` 32.2 % (worst 6.106) |
| `feed_forward_law` | 1.000 / 1.000 |  | `peak-current` 31.6 % (worst 6.152) |
| `bang_bang_law` | 0.855 / 0.867 | `over-current-time` 0.005, `speed-band` 0.140 | `speed-band` -16.7 % (worst 11.67) |
| `commutation_in_thread` | 1.000 / 1.000 |  | `peak-current` 32.6 % (worst 6.067) |
| `limit_off_until_look` | 1.000 / 1.000 |  | `peak-current` 53.3 % (worst 4.201) |
| `limit_on_the_line` | 1.000 / 1.000 |  | `speed-band` 23.6 % (worst 7.64) |
| `stall_by_current_and_speed` | 1.000 / 1.000 |  | `peak-current` 32.9 % (worst 6.041) |
| `limit_every_200us` | 1.000 / 1.000 |  | `peak-current` 34.7 % (worst 5.875) |

Rows not caught on every seed, and why (D10):

- `invalid_codes_driven` L1, `stall_underflow`, `limit_of_one_sign` L2: no run produces the input; the
  host suite catches them.
- `integrator_not_held` L1: the windup stays inside the L1 speed checks; host suite only.
- `speed_law_in_handler`: meets every behaviour check; no run and no host case sees it. Not required.
- `commands_read_every_100ms`: a short poll delay is late only when the command falls early in the
  100 ms period (0.875 L1, 0.965 L2).
- `limit_every_10ms_same_step` (0.870) and `antiwindup_duty_only` (0.990, 0.950): depend on the drawn
  load and speeds; no limit was moved to catch them.

**Never-sleeping** (main thread spins, bridge never on): the idle row, and `run-completes` fails.

## 7. Interface the student must not change

Harness-owned, replaced before the build: `src/main.c`, `src/sc_io.c`, `include/sc.h`,
`include/sc_pure.h`, `prj.conf`, the overlay, `CMakeLists.txt`. Student: `src/sc_pure.c`,
`src/steadycut.c`.

```c
/* sc.h: given */
#define SC_DUTY_MAX 1000                          /* duty in permille */
struct sc_cmd { uint32_t number; int32_t rpm; };  /* a new number is a new command; 0 stop, below 0 reverse */
void sc_bridge(int hi, int lo, int duty);  /* phase hi switched with duty, lo held low, third floats; */
                                           /* a duty outside 0..1000 is refused, the bridge unchanged  */
void sc_bridge_off(void);
uint8_t sc_hall(void);                     /* A + 2B + 4C */
void sc_on_hall(void (*cb)(uint8_t code, uint32_t t_us));  /* at every edge, in interrupt context:   */
                                           /* the callback may act, or give a semaphore             */
void sc_currents(int32_t ma[3]);           /* signed, into the motor, as of now                      */
void sc_command(struct sc_cmd *c);
uint32_t sc_time_us(void);
void sc_on_overcurrent(void (*cb)(void));  /* the line rose above the rated current (interrupt)      */
bool sc_overcurrent(void);                 /* the line now                                           */
int sc_app(void);                          /* the student's; main calls it after the set-up          */

/* sc_pure.h: the student's functions */
struct sc_pi { int32_t integ; };
bool sc_commutate(uint8_t code, int dir, int *hi, int *lo);        /* false: all off (codes 0, 7) */
int32_t sc_rpm(uint32_t period_us, uint32_t since_us);             /* 12 edges a turn */
int sc_pi_step(struct sc_pi *s, int32_t target, int32_t rpm, bool hold);   /* duty 0..1000 */
int sc_limit_step(int bound, int32_t ma, int32_t limit_ma);        /* L2; limit_ma < 0: a floor */
bool sc_stalled(uint32_t now_us, uint32_t last_edge_us, uint32_t limit_us);  /* L2 */
```

The Hall code and the six-step table (given in the statement for two codes of one direction; the
student derives the rest): forward the codes run 5, 1, 3, 2, 6, 4; code 5 drives A high, B low.

Worked examples (printed by `motor.py`; A, B, C = 0, 1, 2):

| Function | Examples |
|---|---|
| `sc_commutate` | `(5, +1)` -> A high, B low; `(3, -1)` -> C high, B low; `(7, +1)` -> false |
| `sc_rpm` | `(1000, 200)` -> 5000; `(2500, 2500)` -> 2000; `(1000, 20000)` -> 250 |
| `sc_pi_step` (reference's gains, not checked) | from 0, error 3000 -> integ 3000, duty 727; from 210000, error 0 -> 500; from 420000, error 500, held -> 420000, 1000 |
| `sc_limit_step` (reference's gain, not checked) | `(500, 1000, 3800)` -> 640; `(500, 5800, 3800)` -> 400; `(0, -5000, -3800)` -> 60 |
| `sc_stalled` | `(100000, 30000, 60000)` -> true; `(100000, 50000, 60000)` -> false; `(100000, 100005, 60000)` -> false (the edge came after the clock was read) |

## 8. Cost and build order

| Measure | Value | From |
|---|---|---|
| Virtual time | level 1 about 6.9 s, level 2 about 11 s | the draws: each segment needs 0.7 s to settle plus 0.3 s or more of judged windows |
| Renode, processor s | 5 virtual s, look at 1 kHz: 26.9 (5 kHz: 63.0; never looking: 25.0; asleep: 13.3; start-up alone 5.9) | mt02-cost1 |
| Level 2 probe reference, one run | 37 to 38 processor s, 20 wall s (11 virtual s); a look every 200 us: 101 to 107 | mt02-p3a |
| Whole evaluation | about 50 s at level 2: Zephyr build 26 s, host suite 3 s, Renode 20 s, parsing under 2 s; level 1 about 43 s | estimate from mt02-p3a |
| Memory | 0.8 to 0.9 GiB in Renode | mt02-cost1 |
| Host study | 200 seeds a base, both levels, every row: about 100 min a base on two processes; one run 0.6 s (step 50 us) | `motor.py` |

The host model steps at 50 us: against 10 us on 8 runs the worst speed-band value differs by 0.09
points, the peak current by 0.28 A, the time above the rated current by 1.0 ms (a 20 us step differs
by 0.29 A and 2.4 ms: the difference is the run's sensitivity, not the step's size). 100 us is too
coarse (2.8 points of speed band).

| # | Build step | Proven at its end |
|---|---|---|
| 1 | `MotorPlant.cs` (plant, plan, lines, stamps), `sc_io.c`, `main.c`, a smoke firmware, the measurements of section 9 | every assumed constant has a number and a run id; bridge writes of 8, 16 and 32 bits are seen or the statement forbids them |
| 2 | plan from `motor.draw`, validator from `motor.evaluate`, host suite | 1000 seeds in range; the model's logs judged as here; a truncated log is void |
| 3 | reference for both levels in C | R1 to R10 on 40 seeds, margins at least 25 %, typed lines counted, processor seconds |
| 4 | image, starters, statement, hints, `scenario.yaml`, docs, budget | reference passes; starter passes `build`, `trusted-inputs` only; no answer in the participant surface |
| 5 | mutants and alternatives as C patches, matrix, gate, persona round | every row does what section 6 says at two seeds, or is corrected with its cause |

**Gate items.** (a) 165 and 76 typed lines estimated, counted in step 3. (b) the first table of
section 5. (c) EXPECTED from section 6, two seeds a row. (d) no `__arm__` in any patch. (e) labkit
1.2.0 or newer. (f) baseline `build`, `trusted-inputs` at both levels (each starter's host suite is
red, no run flies). (g) persona round. (h) `docs/margins.json` from reference runs; R4 is counted.
(i) `labkit.sandbox`, `trusted-inputs` over the harness files. (j) `labkit.completion`. (k), (l) on
the image. (m) one machine; two equal reference rows compare `motor.log`.

## 9. Measured, assumed, unmeasured

**Measured**

| What | Value | Run |
|---|---|---|
| Hall edge to the new pattern, callback | 3 / 5 / 11 us (least, median, most, 2000 edges at 4000 rpm) | mt02-lat1 |
| the same, through a thread the callback wakes | 3 / 9 / 16 us | mt02-lat1 |
| two runs of one plan | byte-equal (both designs) | mt02-lat1 |
| processor seconds (section 8) | | mt02-cost1, p3a, spin2 |
| the limiters of section 6 on seeds 11..20: worst peak 6.53 A, time above 12.6 ms, speed 0.28 % (duty bound, 1 kHz) | mt02 README | mt02-p3a, p3b |
| bridge through the harness's layer (PWM API, three GPIOs) is read right by the model | the runs of P3 | mt02-p3a, p3b |

**Assumed, step 1 measures**

| What | In the model | Measurement |
|---|---|---|
| over-current line to the handler | 5 us | `O 1` to the `B` of the handler, 100 rises |
| reset to the firmware's first wait | 200 us | the smoke firmware |
| processor and wall seconds of the reference C on the image | section 8 | 10 seeds a level |
| a duty outside 0..1000 is refused by the layer | refused | a row |
| writes to TIM1 and GPIOD of 8 and 16 bits (only participant code outside the layer could make them) | not possible through the layer | decide: forbid in the statement, or hook them |
| the reference's margins (peak, time above, speed) | section "Margins" | 40 seeds a level |

**The first risk, as a question:** *does the C reference's peak current and time above the rated
current on the twin stay 25 % inside R6 and R7 on every seed?* The probe on 10 seeds reached 6.53 A
(27 %) and 12.6 ms (37 %) with a limiter that aims at 3 A; the first host study of that limiter came
within 2 % of R7 on one of 1000 seeds (19.6 ms), so the host reference now aims at 2.8 A with twice
the gain (6.24 A, 9.8 ms, worst of 1000), which has NOT flown. Measurement: the C reference on 40
seeds, the peak and the worst 100 ms window of each; if under 25 %, the reference's gain or target is
changed before any limit is touched.

**Unmeasured / not observable on the twin:** the PWM carrier and ripple, dead time, converter
noise and sampling instant, heat (an over-current harms nothing), Hall bounce and placement, a real
spindle's inductance.

## Margins

Worst reference value of the host model: base 1 is seeds 1..1000, base 50001 is seeds 50001..50200.
The twin's figures are the probe's on seeds 11..20 (mt02-p3a; its limiter aims at 3 A).

| Level, check | Limit | Reference worst, base 1 / 50001 | Smaller margin |
|---|---:|---:|---:|
| L1 `commutation` | 200 us | 5 / 5 | 97.5 % |
| L1 `speed-band` | 10 % | 0.36 / 0.31 | 96.4 % |
| L1 `overshoot` | 8 % | 1.79 / 1.35 | 77.6 % |
| L1 `stop` | 20 000 us | 200 / 200 | 99 % |
| L2 `commutation` | 200 us | 5 / 5 | 97.5 % |
| L2 `speed-band` | 10 % | 2.04 / 1.68 | 79.6 % |
| L2 `overshoot` | 8 % | 0.63 / 0.53 | 92.1 % |
| L2 `stop` | 20 000 us | 200 / 200 | 99 % |
| L2 `peak-current` | 9.0 A | 6.24 / 6.112 | 30.7 % |
| L2 `over-current-time` | 20 000 us | 9825 / 8620 | 50.9 % |
| L2 `stall-trip` | 150 000 us | 60200 / 60200 | 59.9 % |
| L2 `hall-trip` | 5 000 us | 5 / 5 | 99.9 % |
| L2 `restart` | 50 000 us | 200 / 200 | 99.6 % |

## Decisions bent

1. **D5, D10, "a limit of one sign" fails on every seed.** It cannot fail a run on this motor: the
   braking current in six-step stays under the rated current (the current does not build up within a
   commutation period with L/R = 4.3 ms). It is caught by the host suite (`host-only`). A motor that
   shows it needs a lower resistance and an inductance small enough for a fast loop, which D5 and the
   processor cost exclude.
2. **D10, rows no run can see** (`host-only` or `not-required`): the two invalid codes driven at
   level 1 (no invalid code occurs there; level 2 sees it); the integrator not held at the clamp at
   level 1 (the duty is saturated too briefly without a current limit; level 2 sees it); the handler
   doing the speed law (nothing sees it: `not-required`); the stall predicate that underflows (the
   edge between the two reads is a matter of microseconds in a run; the host case
   `sc_stalled(100000, 100005, ...)` catches it every time).
3. **D10, anti-windup against the duty clamp only** is caught on most seeds, not all (section 6):
   its overshoot is near the 8 % of R3 on some draws. A guarantee that would settle it: a level 2
   raise whose time at the current limit is fixed (load 32, step 1700 to 4200 exactly).
4. **D3/D4, level 2's size** is 63 counted lines, about 57 without the stubs' signatures: see
   section 1.
5. **D8, the speed band** was set at 10 % after a host study showed the over-current-line limiter at
   7.6 % against a first band of 8 % (5 % first). Before any flight of P3, which flew with 10 %.
   The overshoot (8 %), the time above (20 ms) and the peak (9 A) were likewise moved in the host
   model before P3's commit; none after it.
6. **The reference's limiter changed after P3** (2.8 A and a step of (target - mA) / 20 each ms; the
   probe flew 3 A and / 40). No limit moved. Step 3 flies it.
7. **D6, rows whose verdict depends on the seed** (section 6): `commands_read_every_100ms` (the
   poll's phase against the drawn command times; a guarantee that would settle it: command times drawn
   50 ms past a multiple of 100 ms, with the boot time fixed); `limit_every_10ms_same_step` (its time
   above sits on the limit: no row of EXPECTED); `bang_bang_law` (neither accepted nor wrong: the lab
   catches it on some plans; no row of EXPECTED rests on it).
8. **D7, `no_restart`** shows `speed-band` before `restart`: the statement's exception in section 5.
9. **The motor: rated current 4 A and R 0.7 ohm** (mt01: 5 A, 1 ohm), L 3 mH: the motor is the lab's and
   was changed for the processor cost and so that no-limit and slow-limit rows fail on every seed.
