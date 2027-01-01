# ss10: the `idle` check (R16) and the bench's two LOAD lines

- `trusted/renode/StagePlant.cs`: writes `<us> LOAD <instructions executed> <PerformanceInMips>` right
  after the first `REQ` and right before `END` (the count is read when the line is written). No other
  line moves; the reference's `stage.log` without its LOAD lines is byte-equal to ss09 at seeds 1 and
  2 of both levels.
- `trusted/model/stage.py`: `fly` writes the two lines for every policy. A sleeping/interrupt design
  gets the named share `SLEEPING_SHARE = 0.02`; `Policy(awake=True)` gets
  `NEVER_SLEEPING_SHARE = 1.0`. `evaluate` adds `idle`: `executed / (mips * span_us)` at most
  `IDLE_LIMIT = 0.50` between the two LOAD lines; no first line, no second line or no `END` is void;
  after `GIVEUP` all checks except `run-completes` keep their `not reached` failure. Its failure text
  is the one the brief gives. `stage.CHECKS`/`WEIGHT` and `checks.TABLE` add `idle` (2 points,
  robustness, after `deadline` at level 1 and after `slip` at level 2); totals are 25 and 37.
- `trusted/tools/grade.py`: the script keeps `gen_resc.py`'s script but replaces its single `RunFor`
  with 205 slices of 0.2 s on the 20 us quantum, each with a kit 1.10.0 pace mark carrying the busy
  share of machine `stage` (`paced_run(..., busy=("stage",))`). `run_renode(..., busy_limit=2.0)` does
  not stop a run early (a busy processor's share can round to just above 1), so a firmware that never sleeps still gets its whole report when it finishes;
  the marks let `completion.judge` use its own 1.10.0 rules on a budget stop. When it names the
  firmware and the busy share is above half, `grade.py` fails `idle` beside `run-completes`; a stop
  that is the platform's stays void.
- `trusted/tools/expected_rows.py` and `trusted/mutations/`: `idler`, `polls_clock` and `poll_yield`
  now fail `idle` only. `polls_switch` (level 2) polls in the homing only and passes: its measured
  share is 0.224. A
  `sleeps_then_polls` candidate (a thread that `k_usleep`s to shortly before a step is due and polls
  the last 150 us) was measured and left out: its LOAD share was 1.4 % at level 2, but the 500 us
  tick made it wake early or late at 1900 steps/s and the level 2 flight failed `deadline`, `stop`
  and `slip` (the first version failed `position`, `reported`, `no-loss` at level 1). Its numbers
  are in MEASUREMENTS.md; no patch is in the tree.
- Home failure messages in `stage.py` name the failed rule first (`switch sequence`, `approach speed`, `back-off count`,
  `debounce`, `final position`) and the log line time `at(t)`, then the switch edges list.
- Statements: R16 `idle` with TurnKeeper R17's words, limit 50 %, first `REQ` to `END`; two `LOAD`
  lines; check rows and totals 25/37; starter level 2 11/37; TIM2 registers directly; intervals way
  down mirror way up; `run.sh` compiles only `ss_pure.c`; level 2 line moves are requests 4 and 5
  (`line=1`). The loop-without-sleep allowance and the "dearest accepted design" sentence are gone;
  R15 and the timer say a thread woken by the interrupt is accepted.
- `scenario.yaml`: `idle` added to checks and to level 2's baseline. Level 1 stub comment says the
  steps are made in an interrupt and the processor sleeps between them.
