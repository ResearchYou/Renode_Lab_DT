# cs12: the power plant study (budget.py terms)

Model: a parameterised copy of `factory/plans/carpatsat/budget.py` in
`~/lab-scratch/cs12/plant.py` (the unmodified copy is `budget_param.py`; the hub file was not
edited), run over seeds 1 to 2000 with `full_study.py`; raw results in
`~/lab-scratch/cs12/study_today.json` and `study_chosen.json`. The battery equations, the draws
of the six energy values, the planners (`gate`, `predictive`, `best`) and the latch-up are
budget.py's. One timing detail is added to `fly`: after the 55.0 % report the mode is DETUMBLE
for 4.9 s (rate script 1 starts 2 s later and ten calm reports take 3.2 s, so NOMINAL is
reached 4.9 s after SAFE is left at 55.0 %), and the payload planner acts and R11's charge is
measured only from the first NOMINAL. This changes no no-payload or predictive number of the
present plant (`budget.py` gives the same 52.330 % at seed 660, 52.935 % at seed 1056 and 60.0 %
at seed 316); it matters only for the lazy planners that switch on at 55.0 % and for the
NOMINAL-entry floor once the eclipse trough rises above it.

Grid searched, in the levers allowed (orbit split of the 5700 s orbit, lowest array power with
the 0.6 W width kept, lowest battery with the 0.8 Wh width kept, payload and heater power):
orbit sun 3570 / 3750 / 3900 / 4050 / 4200 / 4350 s (eclipse the rest), array low 4.0 to 5.0 W
in 0.2 W steps, battery low 7.6 to 9.2 Wh in 0.2-0.4 Wh steps, payload 3.6 / 4.0 W, heater 0.2
to 0.7 W; 80 to 400 draws for screening, then 2000 draws for the finalists. Fixed: starting
charge 43.0 to 44.5 %, SAFE below 40.0 % reported, leave SAFE at 55.0 % reported, 110:1
compression and every level 1 rule.

## Today's plant and the chosen plant, 2000 draws

| Quantity | Today | Chosen |
|---|---:|---:|
| array power (sun), W | 4.7 .. 5.3 | 4.2 .. 4.8 |
| battery capacity, Wh | 9.2 .. 10.0 | 7.6 .. 8.4 |
| orbit sun / eclipse, bench s | 32.454 / 19.363 | 36.818 / 15.000 |
| payload / heater load, W | 3.20 / 1.20 | 3.60 / 0.70 |
| statement floor, % | 50 | 46 |
| check floor F / share limit S, % | 50 / 50 | 44 / 35 |
| reference reserve, points | 4 | 18 |
| no-payload worst bottom after first NOMINAL, % | 52.935 (seed 1056) | 58.697 (seed 1916) |
| reference worst charge, % | 52.330 (seed 660) | 57.910 (seed 559) |
| reference worst payload share, % of best | 60.000 (seed 316) | 47.241 (seed 1067) |
| gate_planner reserve 4 worst charge / share | 52.651 (1461) / 57.561 (316) | 46.911 (1461) / 85.443 (316) |
| gate_planner reserve 6 worst charge / share | 52.935 (1056) / 47.317 (316) | 48.561 (1461) / 80.573 (316) |
| wrong planner `planner_no_eclipse` (55 %): draws failing energy-floor / passing both of 1000 | 877 / 123 | 1000 / 0 |
| wrong planner `payload_whenever_sun`: failing energy-floor / passing of 1000 | 1000 / 0 | 1000 / 0 |
| wrong planner `payload_never`: failing payload-yield / passing of 1000 | 1000 / 0 | 1000 / 0 |
| lazy `never_on` / `always_nominal` / `fixed_timer` passes of 1000 | 0 / 0 / 0 | 0 / 0 / 0 |
| SAFE trip t_safe, bench s (min .. max) | 2.4 .. 6.7 | 2.5 .. 6.8 |
| leave SAFE at 55.0 %, t_exit, bench s | 19.5 .. 26.7 | 18.6 .. 25.7 |
| first NOMINAL after the rate script, t_nom, bench s | 24.4 .. 31.6 | 23.5 .. 30.6 |

(`planner_split` on ARM is the same 55 % planner as `planner_no_eclipse`.)

## Conditions on the chosen plant

- **h. headroom:** with the payload never on, the worst bottom after the first NOMINAL is
  58.697 % (seed 1916), 12.697 points above the statement floor of 46 %. The eclipse trough is
  12.7 points above the floor; a planner that does not spend energy cannot reach it.
- **a. reference margin (2000 draws):** reference reserve 18, F 44, S 35:
  (57.910 - 44) / 44 = 31.6 % and (47.241 - 35) / 35 = 35.0 %, both at least 30 %.
- **b. simpler design and reserve window (2000 draws):** `gate_planner` with reserve 6 passes both
  on all 2000 draws (worst charge 48.561 % >= 44, worst share 80.573 % >= 35; reserves 4 and 8
  also pass). Predictive with every integer reserve 16 to 22 passes both on all 2000 draws:

  | Reserve | Worst charge % | Worst share % |
  |---:|---:|---:|
  | 16 | 56.255 | 52.414 |
  | 17 | 57.294 | 50.000 |
  | 18 | 57.910 | 47.241 |
  | 19 | 58.173 | 44.828 |
  | 20 | 58.612 | 42.069 |
  | 21 | 58.697 | 39.483 |
  | 22 | 58.697 | 36.900 |

- **c. wrong and lazy planners (1000 draws):** `planner_no_eclipse` and `planner_split` (ARM)
  fail energy-floor on 1000 of 1000 draws (bottom below 44 on every draw; 55 % threshold);
  `payload_whenever_sun` fails energy-floor on 1000 of 1000; `payload_never` fails payload-yield
  on 1000 of 1000. The three lazy patches of `tests/half_solutions/` pass 0, 0 and 0 of 1000
  draws (their pass means both energy-floor and payload-yield).
- **d. story and timing:** on all 2000 draws for the reference and the never-on tree SAFE is
  entered exactly once before the first NOMINAL and never after it, and the trip is before the
  first sun. The time from the start to leaving SAFE at 55.0 % is 18.6 to 25.7 s against 19.5
  to 26.7 s today (-4.6 % / -3.7 %), and to first NOMINAL 23.5 to 30.6 s against 24.4 to 31.6 s
  (-3.7 % / -3.2 %), so the R7 to R10 timing is kept.

