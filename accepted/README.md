# Accepted designs

Right firmware that differs from the reference where the statement leaves room. Each patch applies to
`reference/station_l2`, and `tests/mutations_l2/EXPECTED` has it as `pass`. The statement of level 2
admits corners of Pd's high-passes from 0.7 to 1.0 Hz; `draw_run.py` and the host suite take no event
on which one of these fails, in either arrangement.

| Patch | What it does |
|---|---|
| `pd-corner-0.7`, `pd-corner-1.0` | the reference's arrangement (a second-order high-pass before, between and behind the integrations) at the ends of the range |
| `pd-leaky-0.7`, `pd-leaky-1.0` | a fourth-order high-pass on the acceleration and two leaky integrators, at the ends of the range |
| `confirm-106`, `confirm-186` | the detector's confirmation at the ends of what the statement leaves: above the longest burst, and the 1.86 s every P holds the ratio |
