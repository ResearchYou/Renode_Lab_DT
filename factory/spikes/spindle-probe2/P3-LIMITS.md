# P3: limits and prediction, committed before the flight (the flight's plans are `plans/`)

Limits (constants of `../../plans/steadycut/motor.py`, derivations in its SPEC.md): wrong pattern
200 us; speed band 10 %; overshoot 8 %; stop 20 ms; peak 9.0 A; above 4 A at most 20 ms in any
100 ms; stall trip 150 ms; Hall trip 5 ms; restart 50 ms. None moves after this flight.

Host prediction, level 2, seeds 11..20 (`motor.py`'s policy; worst values): reference passes 10/10
(band 0.5 %, overshoot 0.3 %, peak 6.8 A, over 8.7 ms); off-until-next-look at 200 us passes 10/10
(peak 4.2 A, over 2.5 ms); the over-current line passes 10/10 (band 7.6 %, peak 4.1 A);
off-until-next-look at 1 ms fails 10/10 (band, overshoot, over time, hall trip); bang-bang fails
10/10 (band 11.6 %, over time 37 ms).
