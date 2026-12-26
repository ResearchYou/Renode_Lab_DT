# cs12: the chosen plant and limits

Decision after `docs/cs12-plant.md` (commit 457cd7bf): the chosen plant meets h, a, b, c and d
on 2000 draws (`~/lab-scratch/cs12/study_chosen.json`):

- array power in sun 4.2 to 4.8 W (was 4.7 to 5.3), battery capacity 7.6 to 8.4 Wh (was 9.2 to
  10.0), orbit 4050 s of sun and 1650 s of eclipse (bench 36.818 s and 15.000 s, was 32.454 s
  and 19.363 s), payload load 4.0 W (was 3.2), heater load 0.7 W (was 1.2); the starting charge,
  SAFE trip at 40.0 %, leave at 55.0 %, 110:1 compression and level 1 rules stay.
- statement floor 46 % true charge (was 50 %: it is 6 points above the 40.0 % SAFE trip), check
  floor F = 44 % (2 points of tolerance for the 1-point gauge bias and the 0.5-point report
  step), share limit S = 30 % of the best schedule (was 50 %).
- reference reserve 20 points of reported charge above floor + one eclipse; `gate_planner`
  (fixed threshold, the accepted/ tree) reserve 10 points (fixed threshold reserves 2 to 10 also
  pass both limits; 10 is the accepted one because its transients are judged under R14's 23-point
  margin).

The numbers behind the decision are in `docs/cs12-plant.md`; condition h gives 58.697 % never-on
bottom (12.697 points above 46 %), a gives 30.8 % and 38.9 % reference margins, b holds for gate 10
and predictive reserves 18 to 24 on all 2000 draws, c kills `planner_no_eclipse` on 996 of 1000
draws and the others on 1000 of 1000 and the three lazy planners pass 0 of 1000, d keeps one SAFE trip before the first
NOMINAL and the NOMINAL times within 4.6 % of today.

Independent of the plant: the `bus-discipline` 0x200 keepalive limit becomes 700 ms (the message
is sent every 500 ms; 700 leaves 29 %), with an accepted computer whose timer is serviced up to
20 ms late (500 + 20 = 520 ms) and a `pass` row in EXPECTED. The study model follows the run to
the fixed level 2 end 108.836 s; that is why the 55 % planner survives 4 of 1000 draws (the 4
seeds are 2, 277, 478 and 647).