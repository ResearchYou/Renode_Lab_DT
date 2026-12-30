# mp03 prediction, written 2026-12-30 06:07 +0200 before the first pod

`panel.fly(plan, name)` judged by `panel.evaluate(lines, plan)`, from the hub's
`factory/plans/medpanel/panel.py` (unchanged). `plain` is `name="reference"`. Failed checks:

| Variant | L | s1 | s2 | s3 | s4 | s5 |
|---|---:|---|---|---|---|---|
| plain | 1 | none | none | none | none | none |
| plain | 2 | none | none | none | none | none |
| `raw_irq` | 2 | none | none | none | none | none |
| `raw_poll` | 2 | none | none | none | none | none |
| `edge_a_rising` | 2 | encoder | encoder | encoder | encoder | encoder |
| `key_edge_nodeb` | 2 | encoder step | encoder step | encoder step | encoder step | encoder step |
| `key_poll_nodeb` | 2 | none | none | encoder step | none | encoder step |
| `no_hysteresis` | 2 | priority hysteresis ack buzzer (same all five) | same | same | same | same |

`prediction.json` in `~/lab-scratch/mp03/` holds the machine output; this file and its copy
`~/lab-reports/20261226/mp03-prediction.md` are not edited after the first pod.