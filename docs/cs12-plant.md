# cs12: the power plant study (budget.py terms)

Model: a parameterised copy of `factory/plans/carpatsat/budget.py` in
`~/lab-scratch/cs12/plant.py` (the unmodified copy is `budget_param.py`; the hub file was not
edited), run over seeds 1 to 2000 with `full_study.py`; raw results in
`~/lab-scratch/cs12/study_today.json` and `study_chosen.json`. The battery equations, the draws
of the six energy values, the planners (`gate`, `predictive`, `best`) and the latch-up are
budget.py's. One timing detail is added to `fly`: after the 55.0 % report the mode is DETUMBLE
for 4.9 s (rate script 1 starts 2 s later and ten calm reports take 3.2 s, so NOMINAL is
reached 4.9 s after SAFE is left at 55.0 %), and the payload planner acts and R11's charge is
measured only from the first NOMINAL. The run is followed to the fixed level 2 end, `END_MS[2]`
(10.2 s after eclipse 3 begins: 104.471 s for today's plant, 108.836 s for the chosen one), not
past it: the check stops there (`budget.py`'s `fly`/`best` end at t0 + 2 orbits, 2.8 to 5.2 s
later depending on t0). On today's plant this changes no no-payload bottom (52.935 % at seed
1056) or reference worst charge (52.330 % at seed 660), but the reference worst share moves
from 60.0 % (seed 316) to 59.239 % (seed 1067), and the lazy planners' passes change; it
matters most for planners that switch on at 55.0 % and for the NOMINAL-entry floor once the
eclipse trough rises above it.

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
| payload / heater load, W | 3.20 / 1.20 | 4.00 / 0.70 |
| statement floor, % | 50 | 46 |
| check floor F / share limit S, % | 50 / 50 | 44 / 30 |
| reference reserve, points | 4 | 20 |
| no-payload worst bottom after first NOMINAL, % | 52.935 (seed 1056) | 58.697 (seed 1916) |
| reference worst charge, % | 52.330 (seed 660) | 57.538 (seed 559) |
| reference worst payload share, % of best | 59.239 (seed 1067) | 41.667 (seed 1067) |
| gate_planner reserve 4 worst charge / share | 52.651 (1461) / 57.561 (316) | 46.791 (1461) / 84.502 (316) |
| gate_planner reserve 10 worst charge / share | n/a | 52.906 (1106) / 69.318 (1067) |
| wrong planner `planner_no_eclipse` (55 %): draws failing energy-floor / passing both of 1000 | 331 / 669 | 996 / 4 |
| wrong planner `payload_whenever_sun`: failing energy-floor / passing of 1000 | 925 / 75 | 1000 / 0 |
| wrong planner `payload_never`: failing payload-yield / passing of 1000 | 1000 / 0 | 1000 / 0 |
| lazy `never_on` / `always_nominal` / `fixed_timer` passes of 1000 | 0 / 75 / 0 | 0 / 0 / 0 |
| SAFE trip t_safe, bench s (min .. max) | 2.4 .. 6.7 | 2.5 .. 6.8 |
| leave SAFE at 55.0 %, t_exit, bench s | 19.5 .. 26.7 | 18.6 .. 25.7 |
| first NOMINAL after the rate script, t_nom, bench s | 24.4 .. 31.6 | 23.5 .. 30.6 |

(`planner_split` on ARM is the same 55 % planner as `planner_no_eclipse`.)

## Conditions on the chosen plant

- **h. headroom:** with the payload never on, the worst bottom after the first NOMINAL is
  58.697 % (seed 1916), 12.697 points above the statement floor of 46 %. The eclipse trough is
  12.7 points above the floor; a planner that does not spend energy cannot reach it.
- **a. reference margin (2000 draws):** reference reserve 20, F 44, S 30:
  (57.538 - 44) / 44 = 30.8 % and (41.667 - 30) / 30 = 38.9 %, both at least 30 %.
- **b. simpler design and reserve window (2000 draws):** `gate_planner` with reserve 10 passes both
  on all 2000 draws (worst charge 52.906 % >= 44, worst share 69.318 % >= 30; reserves 2, 4, 6, 8
  also pass). Predictive with every integer reserve 18 to 24 passes both on all 2000 draws:

  | Reserve | Worst charge % | Worst share % |
  |---:|---:|---:|
  | 18 | 56.651 | 47.059 |
  | 19 | 57.124 | 44.318 |
  | 20 | 57.538 | 41.667 |
  | 21 | 57.893 | 39.184 |
  | 22 | 58.189 | 36.735 |
  | 23 | 58.603 | 34.286 |
  | 24 | 58.697 | 31.429 |

- **c. wrong and lazy planners (1000 draws):** `planner_no_eclipse` and `planner_split` (ARM)
  fail energy-floor on 996 of 1000 draws (4 pass; 55 % threshold, allowed at most 10 passes);
  `payload_whenever_sun` fails energy-floor on 1000 of 1000; `payload_never` fails payload-yield
  on 1000 of 1000. The three lazy patches of `tests/half_solutions/` pass 0, 0 and 0 of 1000
  draws (their pass means both energy-floor and payload-yield).
- **d. story and timing:** on all 2000 draws for the reference and the never-on tree SAFE is
  entered exactly once before the first NOMINAL and never after it, and the trip is before the
  first sun. The time from the start to leaving SAFE at 55.0 % is 18.6 to 25.7 s against 19.5
  to 26.7 s today (-4.6 % / -3.7 %), and to first NOMINAL 23.5 to 30.6 s against 24.4 to 31.6 s
  (-3.7 % / -3.2 %), so the R7 to R10 timing is kept.

