# Accepted designs

Right firmware that differs from the reference where the statement leaves room. Each patch applies to
`reference/station_l2`, and `tests/mutations_l2/EXPECTED` has it as `pass`. The statement of level 2
admits two or three second-order high-passes with corners from 0.8 to 1.0 Hz, or one and two leaky
integrators; `draw_run.py` and the host suite take no event on which one of the designs below fails
(`RIGHT_PD` in [replay.py](../trusted/tools/replay.py)).

| Patch | What it does |
|---|---|
| `pd-two-highpasses-0.8`, `-1.0` | one second-order high-pass before each integration and none behind: the least the statement admits, at the ends of its range |
| `pd-leaky-2-0.8`, `-1.0` | one second-order high-pass and two leaky integrators, at the ends of the range |
| `pd-corner-0.7`, `pd-corner-1.0` | the reference's arrangement (a second-order high-pass before, between and behind the integrations); 0.7 Hz is below the range and still right with three |
| `pd-leaky-0.7`, `pd-leaky-1.0` | a fourth-order Butterworth high-pass on the acceleration and two leaky integrators, the same |
| `confirm-106`, `confirm-186` | the detector's confirmation at the ends of what the statement leaves: above the longest burst, and the 1.86 s every P holds the ratio |
