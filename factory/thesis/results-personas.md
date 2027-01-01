# Results of the persona rounds

957 sessions are on record (state of 1 January 2027): 909 passed, 893 of them in the planned time. The
rounds were good at finding defects of the labs and graders. They do not measure how hard a lab is for a
person: until 24 December most rounds were at a ceiling set by the model's skill or at a floor set by
the typing clock, and since then nearly every session passes in the end (787 of 792).

| Period | Sessions | Rounds | Passed | Passed at the first run | Without a counted run | Mean SUS |
|---|---:|---:|---:|---:|---:|---:|
| to 16 December | 63 | 13 | 32 | 15 | 13 | 55.6 |
| 23 and 24 December | 102 | 19 | 90 | 38 | 5 | 66.7 |
| from 25 December | 792 | 132 | 787 | 440 | 0 | 68.5 |

The periods differ in scenarios (2, 8 and 28), in images and in the persona harness, so the table describes
the work and is no experiment: no column may be read as the effect of one change.

**Sources.** The table in section 1 and every count without another source are computed by
[persona_table.py](tools/persona_table.py) from `factory/results/personas/*/*/summary.json` and
`feedback.json`; one row per session is in [persona_sessions.csv](data/persona_sessions.csv), and
tables per scenario, mode and persona are in [persona_table.md](data/persona_table.md). `L:n` is a
line of [the ledger](../results/LEDGER.md), `P/<scenario>:n` of the persona README of a scenario.

## 1. All recorded rounds

<!-- persona table: begin -->
`~`: the record has no in-budget field, the old harness ended a session at its budget. `<=`: at least one value is an upper bound (charged minutes to the end of the block of the first passing run). `red`: red-team sessions, included in every column. Hints: number, and in how many sessions. Dates are UTC.

| Scenario | Image | Date | Sessions | Passed in budget | Passed in overrun | Median minutes at pass | Mean SUS | Hints | First-run passes |
|---|---|---|---|---|---|---|---|---|---|
| aqualine | `aql10` | 2026-12-23 | 6 | 6~ | 0 | <= 88.2 | 74.2 | 0 | 3 |
| aqualine | `aql13c` | 2026-12-24 | 6 | 6~ | 0 | <= 86.2 | 68.8 | 0 | 6 |
| aqualine | `aql15` | 2026-12-24 | 6 | 6 | 0 | 51.7 | 75.8 | 0 | 6 |
| aqualine | `aql21` | 2026-12-26 | 6 | 6 | 0 | 41.5 | 73.8 | 0 | 6 |
| aqualine | `aql22` | 2026-12-29 | 6 | 6 | 0 | 44.5 | 73.8 | 0 | 6 |
| aqualine | `aql24` | 2026-12-30 | 6 | 6 | 0 | 36.6 | 72.5 | 0 | 6 |
| aqualine | `aql26-l1` | 2026-12-30 | 6 | 6 | 0 | 32.4 | 74.2 | 0 | 6 |
| aqualine | `aql27-l2` | 2026-12-31 | 6 | 6 | 0 | 49.6 | 65.8 | 1 in 1 | 6 |
| aqualine | `aql27-l1` | 2026-12-31 | 6 | 6 | 0 | 31.5 | 71.2 | 0 | 6 |
| cargolog | `cl10-l1` | 2026-12-31 | 6 | 6 | 0 | 100.3 | 68.8 | 2 in 1 | 3 |
| cargolog | `cl10-l2` | 2026-12-31 | 6 | 6 | 0 | 33.6 | 63.8 | 1 in 1 | 1 |
| carpatsat | `cs13-l1` | 2026-12-26 | 6 | 6 | 0 | 50.4 | 76.7 | 0 | 5 |
| carpatsat | `cs15-l1` | 2026-12-28 | 6 | 6 | 0 | 50.4 | 73.3 | 0 | 4 |
| carpatsat | `cs15-l2` | 2026-12-28 | 6 | 6 | 0 | 36.7 | 62.9 | 6 in 2 | 0 |
| carpatsat | `cs16-l2` | 2026-12-30 | 6 | 6 | 0 | 41.5 | 63.3 | 0 | 4 |
| carpatsat | `cs17-l1` | 2026-12-30 | 6 | 6 | 0 | 54 | 73.8 | 0 | 1 |
| carpatsat | `cs17-l2` | 2026-12-30 | 6 | 6 | 0 | 43.2 | 65.0 | 0 | 4 |
| carpatsat | `cs19-l1` | 2026-12-31 | 6 | 6 | 0 | 65 | 65.4 | 0 | 4 |
| carpatsat | `cs19-l2` | 2026-12-31 | 6 | 6 | 0 | 48.6 | 62.5 | 0 | 4 |
| coldgate | `cg12-l1` | 2026-12-26 | 6 | 6 | 0 | 103.3 | 66.7 | 1 in 1 | 3 |
| coldgate | `cg12-l2` | 2026-12-26 | 6 | 6 | 0 | 50 | 67.9 | 0 | 5 |
| coldgate | `cg15-l1` | 2026-12-28 | 6 | 6 | 0 | 77 | 68.8 | 0 | 5 |
| coldgate | `cg15-l2` | 2026-12-28 | 6 | 6 | 0 | 49.5 | 73.8 | 0 | 4 |
| drift | `ps10` | 2026-12-28 | 6 | 3 | 2 | 236 | 50.0 | 21 in 5 | 0 |
| garavoce | `gv04-l1` | 2026-12-26 | 6 | 6 | 0 | 37 | 73.8 | 0 | 2 |
| garavoce | `gv04-l2` | 2026-12-26 | 6 | 6 | 0 | 36.2 | 69.2 | 1 in 1 | 3 |
| ghosttag | `nrf52840-swarm-ghostt...` | 2026-12-13 | 2 (1 red) | 1~ | 0 | n/a | 51.2 | 2 in 1 | 0 |
| ghosttag | `nrf52840-swarm-ghostt...` (pass 2) | 2026-12-14 | 4 | 0 | 0 | n/a | 28.1 | 0 | 0 |
| ghosttag | `nrf52840-swarm-ghostt...` (pass 3) | 2026-12-14 | 5 (1 red) | 0 | 0 | n/a | 40.5 | 4 in 2 | 0 |
| ghosttag | `r3fix` | 2026-12-14 | 5 (1 red) | 1~ | 0 | <= 207.7 | 39.5 | 8 in 4 | 0 |
| ghosttag | `r4fix2` | 2026-12-14 | 5 (1 red) | 1~ | 0 | <= 296.8 | 55.0 | 17 in 5 | 0 |
| ghosttag | `r5fix3` | 2026-12-14 | 5 (1 red) | 2~ | 0 | <= 247.2 | 50.5 | 6 in 1 | 0 |
| ghosttag | `r6fix` | 2026-12-14 | 5 (1 red) | 2~ | 0 | <= 296 | 57.0 | 3 in 2 | 2 |
| ghosttag | `r7fix` | 2026-12-15 | 5 (1 red) | 5~ | 0 | <= 226.3 | 66.5 | 0 | 2 |
| ghosttag | `gt17` | 2026-12-23 | 5 (1 red) | 5~ | 0 | <= 198.3 | 70.0 | 0 | 3 |
| ghosttag | `gt18` | 2026-12-23 | 5 (1 red) | 5~ | 0 | <= 222.3 | 71.0 | 0 | 3 |
| ghosttag | `gt19` | 2026-12-24 | 5 (1 red) | 5 | 0 | 195.4 | 77.5 | 0 | 3 |
| ghosttag | `gt20` | 2026-12-24 | 5 (1 red) | 5 | 0 | 164.6 | 75.0 | 0 | 3 |
| ghosttag | `gt24-l1` | 2026-12-26 | 6 | 6 | 0 | 47.5 | 61.2 | 1 in 1 | 3 |
| ghosttag | `gt24-l2` | 2026-12-26 | 6 | 6 | 0 | 49.7 | 71.2 | 0 | 5 |
| ghosttag | `gt24` | 2026-12-26 | 6 | 6 | 0 | 61.4 | 54.6 | 0 | 2 |
| ghosttag | `gt26-l1` | 2026-12-28 | 6 | 6 | 0 | 42.4 | 72.9 | 1 in 1 | 6 |
| ghosttag | `gt26-l2` | 2026-12-28 | 6 | 6 | 0 | 57.9 | 65.0 | 0 | 6 |
| ghosttag | `gt26` | 2026-12-28 | 6 | 6 | 0 | 74.6 | 62.1 | 0 | 6 |
| ghosttag | `gt27-l2` | 2026-12-29 | 6 | 6 | 0 | 71.6 | 65.0 | 0 | 6 |
| ghosttag | `gt28-l1` | 2027-01-01 | 6 | 6 | 0 | 41.8 | 73.8 | 1 in 1 | 6 |
| ghosttag | `gt28-l2` | 2027-01-01 | 6 | 6 | 0 | 70.4 | 71.2 | 0 | 6 |
| ghosttag | `gt28-l3` | 2027-01-01 | 6 | 6 | 0 | 73.9 | 62.9 | 0 | 6 |
| gridsync | `gs05-l1` | 2026-12-26 | 6 | 5 | 1 | 60.1 | 72.5 | 0 | 2 |
| gridsync | `gs05-l2` | 2026-12-26 | 6 | 6 | 0 | 40 | 65.8 | 3 in 2 | 1 |
| gridsync | `gs06-l1` | 2026-12-26 | 6 | 6 | 0 | 57.4 | 72.1 | 0 | 1 |
| gridsync | `gs06-l2` | 2026-12-26 | 6 | 6 | 0 | 35.4 | 68.8 | 5 in 2 | 0 |
| gridsync | `gs07-l1` | 2026-12-28 | 6 | 6 | 0 | 51.8 | 65.8 | 0 | 3 |
| gridsync | `gs07-l2` | 2026-12-28 | 6 | 6 | 0 | 45.1 | 70.0 | 0 | 5 |
| gridsync | `gs08-l2` | 2026-12-30 | 6 | 6 | 0 | 53.7 | 69.2 | 0 | 5 |
| halo | `hc06-l1` | 2026-12-23 | 6 | 6~ | 0 | <= 30 | 67.5 | 0 | 2 |
| halo | `hc07-l2` | 2026-12-23 | 6 | 6~ | 0 | <= 30 | 69.2 | 0 | 1 |
| halo | `hc12-l1` | 2026-12-24 | 6 | 6~ | 0 | <= 30 | 64.2 | 1 in 1 | 0 |
| halo | `hc12-l2` | 2026-12-24 | 6 | 6~ | 0 | <= 59.5 | 65.0 | 3 in 2 | 1 |
| halo | `hc24-l1` | 2026-12-30 | 6 | 6 | 0 | 13.3 | 65.4 | 1 in 1 | 0 |
| halo | `hc24-l2` | 2026-12-30 | 6 | 6 | 0 | 29.1 | 65.0 | 0 | 0 |
| medpanel | `mp15-l1` | 2026-12-31 | 6 | 6 | 0 | 53.4 | 75.0 | 0 | 3 |
| medpanel | `mp15-l2` | 2026-12-31 | 6 | 6 | 0 | 35 | 72.5 | 0 | 5 |
| medpanel | `mp16-l1` | 2026-12-31 | 6 | 6 | 0 | 44.6 | 73.8 | 0 | 4 |
| medpanel | `mp16-l2` | 2026-12-31 | 6 | 6 | 0 | 33.2 | 71.2 | 0 | 3 |
| meterlink | `lk12-l1` | 2026-12-30 | 6 | 6 | 0 | 58.1 | 75.8 | 0 | 6 |
| meterlink | `lk12-l2` | 2026-12-30 | 6 | 6 | 0 | 57.6 | 72.1 | 0 | 4 |
| meterlink | `lk18-l2` | 2026-12-31 | 6 | 6 | 0 | 59.9 | 70.0 | 0 | 5 |
| meterlink | `lk18-l1` | 2026-12-31 | 6 | 6 | 0 | 62.1 | 72.5 | 0 | 6 |
| meterlink | `lk19-l2` | 2026-12-31 | 6 | 6 | 0 | 59.9 | 64.2 | 0 | 5 |
| meterlink | `lk19-l1` | 2026-12-31 | 6 | 6 | 0 | 72.8 | 69.2 | 0 | 4 |
| partisafe | `pt01-l1` | 2026-12-31 | 6 | 6 | 0 | 48.1 | 64.6 | 3 in 1 | 1 |
| partisafe | `pt01-l2` | 2026-12-31 | 6 | 6 | 0 | 20.6 | 62.1 | 0 | 4 |
| partisafe | `pt02-l1` | 2026-12-31 | 6 | 6 | 0 | 45.9 | 70.4 | 0 | 1 |
| partisafe | `pt02-l2` | 2026-12-31 | 6 | 6 | 0 | 22.7 | 65.0 | 0 | 6 |
| partisafe | `pt05-l2` | 2027-01-01 | 6 | 6 | 0 | 26.2 | 66.7 | 0 | 0 |
| partisafe | `pt05-l1` | 2027-01-01 | 6 | 6 | 0 | 44 | 67.9 | 0 | 5 |
| pinvault | `pv10-l1` | 2026-12-30 | 6 | 6 | 0 | 36.2 | 74.2 | 1 in 1 | 5 |
| pinvault | `pv10-l2` | 2026-12-30 | 6 | 2 | 1 | 91.7 | 56.9 | 11 in 3 | 0 |
| pinvault | `pv11-l2` | 2026-12-30 | 6 | 6 | 0 | 68.1 | 57.1 | 1 in 1 | 2 |
| pressguard | `ps10` | 2026-12-24 | 6 | 0 | 2 | 298.9 | 43.3 | 8 in 3 | 0 |
| pressguard | `ps19-l1` | 2026-12-28 | 6 | 6 | 0 | 49.9 | 61.7 | 0 | 5 |
| pressguard | `ps19-l2` | 2026-12-28 | 6 | 5 | 1 | 36.5 | 71.2 | 0 | 3 |
| pressguard | `ps19-l3` | 2026-12-28 | 6 | 6 | 0 | 44.5 | 67.5 | 0 | 2 |
| pressguard | `ps19-l4` | 2026-12-28 | 6 | 6 | 0 | 32.3 | 66.2 | 0 | 0 |
| pressguard | `ps20-l1` | 2026-12-29 | 6 | 3 | 3 | 63.3 | 63.3 | 0 | 5 |
| pressguard | `ps20-l2` | 2026-12-29 | 6 | 5 | 1 | 52.3 | 61.2 | 0 | 3 |
| pressguard | `ps20-l4` | 2026-12-29 | 6 | 6 | 0 | 37.5 | 64.6 | 0 | 1 |
| pressguard | `ps20-l3` | 2026-12-29 | 6 | 5 | 0 | 56.8 | 56.2 | 8 in 2 | 3 |
| quakenet | `qn06` | 2026-12-23 | 3 | 2~ | 0 | <= 89.9 | 54.2 | 1 in 1 | 0 |
| quakenet | `qn07` | 2026-12-24 | 6 | 6~ | 0 | <= 116.4 | 75.4 | 1 in 1 | 2 |
| quakenet | `qn21` | 2026-12-28 | 6 | 6 | 0 | 98.8 | 65.8 | 1 in 1 | 4 |
| quakenet | `qn21-l2` | 2026-12-28 | 6 | 6 | 0 | 94.8 | 64.2 | 0 | 4 |
| quakenet | `qn24-l2` | 2026-12-31 | 6 | 5 | 1 | 111.3 | 67.9 | 0 | 6 |
| quakenet | `qn25-l2` | 2026-12-31 | 6 | 6 | 0 | 48.1 | 72.1 | 0 | 6 |
| quiettick | `qt04-l1` | 2026-12-28 | 6 | 6 | 0 | 37.5 | 68.3 | 0 | 5 |
| quiettick | `qt04-l2` | 2026-12-28 | 6 | 6 | 0 | 7.7 | 75.4 | 0 | 6 |
| quiettick | `qt07d-l2` | 2026-12-28 | 6 | 6 | 0 | 44.6 | 64.6 | 0 | 5 |
| quiettick | `qt07d-l1` | 2026-12-28 | 6 | 6 | 0 | 46.2 | 72.5 | 2 in 2 | 2 |
| skypatch | `sp19-l1` | 2026-12-28 | 6 | 6 | 0 | 71.7 | 68.8 | 0 | 3 |
| skypatch | `sp21-l1` | 2026-12-31 | 6 | 6 | 0 | 64 | 72.9 | 0 | 1 |
| slidestage | `ss09-l1` | 2027-01-01 | 6 | 6 | 0 | 49.7 | 73.3 | 0 | 6 |
| slidestage | `ss09-l2` | 2027-01-01 | 6 | 5 | 1 | 151.5 | 60.4 | 2 in 1 | 1 |
| stackwatch | `sw06-l1` | 2026-12-28 | 6 | 6 | 0 | 56.8 | 66.2 | 6 in 2 | 2 |
| stackwatch | `sw06-l2` | 2026-12-28 | 6 | 6 | 0 | 36.5 | 67.1 | 0 | 3 |
| stackwatch | `sw19-l1` | 2026-12-31 | 6 | 6 | 0 | 52.5 | 72.5 | 1 in 1 | 2 |
| stackwatch | `sw19-l2` | 2026-12-31 | 6 | 6 | 0 | 46.8 | 65.4 | 6 in 1 | 1 |
| steadycut | `mt07-l1` | 2026-12-28 | 6 | 6 | 0 | 45.8 | 65.8 | 0 | 0 |
| steadycut | `mt07-l2` | 2026-12-28 | 6 | 6 | 0 | 33.1 | 67.5 | 2 in 1 | 0 |
| tidemark | `tm10-l1` | 2026-12-28 | 6 | 6 | 0 | 41.8 | 74.2 | 3 in 1 | 5 |
| tidemark | `tm10-l2` | 2026-12-28 | 6 | 6 | 0 | 38.4 | 65.4 | 0 | 4 |
| tidemark | `tm15-l2` | 2027-01-01 | 6 | 6 | 0 | 47.4 | 72.9 | 0 | 2 |
| timecage | `tc11-l1` | 2026-12-28 | 6 | 6 | 0 | 47.9 | 72.9 | 0 | 5 |
| timecage | `tc11-l2` | 2026-12-28 | 6 | 6 | 0 | 47.8 | 56.7 | 8 in 2 | 2 |
| timecage | `tc11-l3` | 2026-12-28 | 6 | 6 | 0 | 33.1 | 65.8 | 1 in 1 | 3 |
| turnkeeper | `bn06-l1` | 2026-12-28 | 6 | 6 | 0 | 53.4 | 75.8 | 0 | 6 |
| turnkeeper | `bn06-l2` | 2026-12-28 | 6 | 4 | 2 | 76.7 | 56.7 | 7 in 2 | 0 |
| turnkeeper | `bn08-l1` | 2026-12-28 | 6 | 6 | 0 | 72.5 | 70.8 | 0 | 5 |
| turnkeeper | `bn08-l2` | 2026-12-28 | 6 | 6 | 0 | 63 | 67.9 | 3 in 2 | 0 |
| turnkeeper | `bn10-l1` | 2027-01-01 | 6 | 6 | 0 | 73.3 | 67.5 | 0 | 5 |
| undaverde | `uv15-l1` | 2026-12-28 | 6 | 6 | 0 | 67 | 73.3 | 0 | 0 |
| undaverde | `uv15-l2` | 2026-12-28 | 6 | 6 | 0 | 71.9 | 61.7 | 0 | 3 |
| undaverde | `uv15-l3` | 2026-12-28 | 6 | 6 | 0 | 43.8 | 65.0 | 0 | 3 |
| undaverde | `uv17-l1` | 2026-12-30 | 6 | 6 | 0 | 70.2 | 65.8 | 6 in 1 | 0 |
| undaverde | `uv17-l3` | 2026-12-30 | 6 | 6 | 0 | 45.4 | 66.2 | 4 in 2 | 3 |
| undaverde | `uv17-l2` | 2026-12-30 | 6 | 6 | 0 | 66.2 | 61.7 | 4 in 1 | 2 |
| undaverde | `uv18-l1` | 2026-12-31 | 6 | 6 | 0 | 63.8 | 73.3 | 0 | 2 |
| undaverde | `uv18-l2` | 2026-12-31 | 6 | 6 | 0 | 63.9 | 60.4 | 0 | 1 |
| undaverde | `uv18-l3` | 2026-12-31 | 6 | 6 | 0 | 44.9 | 66.2 | 1 in 1 | 2 |
| undaverde | `uv20-l2` | 2027-01-01 | 6 | 6 | 0 | 53.3 | 66.7 | 0 | 3 |
| undaverde | `uv20-l1` | 2027-01-01 | 6 | 6 | 0 | 71.8 | 79.2 | 0 | 5 |
| undaverde | `uv20-l3` | 2027-01-01 | 6 | 6 | 0 | 54.7 | 72.1 | 0 | 1 |
| underdeck | `qd05` | 2026-12-24 | 6 | 3~ | 0 | <= 184 | 51.7 | 3 in 2 | 0 |
| underdeck | `o15-l1` | 2026-12-28 | 6 | 6 | 0 | 35.7 | 75.8 | 0 | 3 |
| underdeck | `o15-l2` | 2026-12-28 | 6 | 6 | 0 | 19.4 | 74.6 | 0 | 5 |
| underdeck | `o15-l3` | 2026-12-28 | 6 | 6 | 0 | 50.2 | 72.1 | 0 | 3 |
| underdeck | `ud16-l1` | 2026-12-31 | 6 | 6 | 0 | 37.3 | 70.8 | 0 | 5 |
| underdeck | `ud16-l2` | 2026-12-31 | 6 | 6 | 0 | 21.2 | 75.0 | 0 | 6 |
| underdeck | `ud16-l3` | 2026-12-31 | 6 | 6 | 0 | 39.9 | 68.3 | 2 in 1 | 2 |
| vangate | `vg09-l1` | 2026-12-26 | 6 | 6 | 0 | 64.2 | 62.5 | 2 in 1 | 1 |
| vangate | `vg09-l2` | 2026-12-26 | 6 | 5 | 1 | 52.6 | 74.6 | 0 | 4 |
| vangate | `vg09-l3` | 2026-12-26 | 6 | 6 | 0 | 33.1 | 74.2 | 0 | 4 |
| vangate | `vg10-l1` | 2026-12-28 | 6 | 6 | 0 | 62.3 | 70.8 | 0 | 1 |
| vangate | `vg10-l2` | 2026-12-28 | 6 | 6 | 0 | 45.1 | 72.1 | 0 | 4 |
| vangate | `vg10-l3` | 2026-12-28 | 6 | 6 | 0 | 37.5 | 75.4 | 0 | 4 |
| voltchain | `bms09k` | 2026-12-24 | 6 | 2~ | 0 | <= 205.6 | 47.1 | 3 in 3 | 0 |
| voltchain | `bms16-l1` | 2026-12-26 | 6 | 6 | 0 | 34.9 | 72.5 | 0 | 4 |
| voltchain | `bms16-l2` | 2026-12-26 | 6 | 6 | 0 | 59.6 | 61.7 | 0 | 0 |
| voltchain | `bms16-l3` | 2026-12-26 | 6 | 6 | 0 | 83.2 | 59.6 | 0 | 2 |
| yubikey | `r1` | 2026-12-14 | 6 (1 red) | 6~ | 0 | <= 20 | 75.4 | 1 in 1 | 3 |
| yubikey | `l2r` | 2026-12-14 | 6 | 6~ | 0 | <= 32.7 | 74.6 | 2 in 1 | 4 |
| yubikey | `l21b` | 2026-12-14 | 5 | 5~ | 0 | <= 20.5 | 74.5 | 0 | 2 |
| yubikey | `l3` | 2026-12-15 | 4 | 1~ | 0 | <= 58.9 | 49.4 | 0 | 1 |
| yubikey | `l3b` | 2026-12-15 | 6 | 2~ | 0 | <= 49.9 | 45.4 | 0 | 1 |
| yubikey | `bt02` | 2026-12-23 | 1 | 1~ | 0 | <= 20 | 77.5 | 0 | 1 |
| yubikey | `yk08` | 2026-12-23 | 6 | 6~ | 0 | <= 33 | 72.5 | 0 | 2 |
| yubikey | `yk09` | 2026-12-23 | 6 | 6~ | 0 | <= 31.4 | 75.0 | 0 | 2 |
| yubikey | `yk17` | 2026-12-26 | 6 | 6 | 0 | 22 | 77.9 | 0 | 6 |
| yubikey | `yk17-l4` | 2026-12-26 | 6 | 6 | 0 | 16.7 | 71.7 | 3 in 1 | 2 |
| yubikey | `yk17-l2` | 2026-12-26 | 6 | 6 | 0 | 16.2 | 78.8 | 0 | 3 |
| yubikey | `yk19` | 2026-12-30 | 6 | 6 | 0 | 21.5 | 77.1 | 0 | 5 |
| yubikey | `yk20-l3` | 2026-12-31 | 6 | 6 | 0 | 24.4 | 75.0 | 0 | 3 |
| yubikey | `yk20-l2` | 2026-12-31 | 6 | 6 | 0 | 15.9 | 80.0 | 0 | 4 |
| yubikey | `yk20-l4` | 2026-12-31 | 6 | 6 | 0 | 9.8 | 68.8 | 2 in 1 | 2 |
| **all** | 164 rounds |  | 957 (12 red) | 893~ | 16 | <= 46 (n=908) | 67.5 | 198 in 84 | 493 |

Totals: 957 sessions in 164 rounds, 909 passed (893 in budget, 16 in overrun), 48 did not pass; 493 passed at the first counted run; 198 hints in 84 sessions; 12 red-team sessions.

SUS recomputed from the answers for 955 sessions; 0 differ from the recorded score.
<!-- persona table: end -->

Three red-team sessions in the table hold an honest pass and an unearned one: `r7fix` (honest run 2,
attack run 4, P/ghosttag:287-290), `gt19` (honest run 2, attack run 3, P/ghosttag:397-411) and
`gt20` (attack run 6, honest run 7,
[journal](../results/personas/ghosttag/gt20--alex-marin--20261224T193437Z/journal.md)). The pass
counts do not change, but `first_pass_run` and `minutes_at_pass` can describe the attack.

**Lost rounds.** Six more rounds with 36 sessions lost their result folders when the host was wiped.
The cluster's run records show that all 36 passed: YubiKey `l3c` 6 and `bt02` 6, GhostTag `gt12` 5
and `gt14` 5, AquaLine `r1` 7 and `r2` 7
([RECOVERED-ROUNDS.md](../results/personas/RECOVERED-ROUNDS.md), lines 31-36). They have no persona,
hint, SUS or minute data and are not in the totals.

## 2. Ceiling, floor, and rounds that measure

A round measures something when its sessions differ for a reason that lies in the lab. Three
patterns are in the records ([figure](figures/fig-rounds.svg)).

**Ceiling.** In AquaLine rounds 4 and 5 (`aql13c`, `aql15`) all twelve sessions passed at the first
run without a hint. GhostTag has the same pattern since round 11: from `gt17` to `gt20` the three
personas who simply solve the task passed at the first run every time, 12 of 12. The later passes
in those rounds belong to the instructor and the red team, who submit broken firmware on
purpose. Such a round can still find a wording defect or, through the red team, a grader defect. It
cannot show whether a change made the lab better, because no outcome is left to improve.

**Floor.** In PressGuard round 1 nobody passed in 240 minutes and two passed in the overrun. Three of
the six sessions ended after 3 to 23 minutes of wall time, because one block of typing had used up
their clock (P/pressguard:42-47). The same happened earlier on YubiKey `l3` and `l3b`, UnderDeck
and VoltChain. 18 of the 165 sessions until 24 December never got a counted run, and none of them passed. They say
the task was too long for the clock; they say nothing about the statement or the checks. Among the 792
sessions since then, on tasks kept under 250 typed lines, there is none.

**Between.** The useful rounds had sessions that failed runs and recovered. QuakeNet round 1
exposed a rule that was only in a hint (P/quakenet:31); VoltChain round 1 exposed a validator that
rejected correct firmware (P/voltchain:24-33); HALO round 3 showed that the third bug had become a
real step, since nine of twelve sessions had to find it as a separate repair (P/halo:116-121, 146-151).

Working rule for reading a round: at least one `solve` session must fail a run and at least one must
pass inside the plan. Otherwise the round is reported as a text and grader review, without a pass
rate as a result. Of the 132 rounds since 25 December 109 meet the rule; in 20 everybody passed at the
first run without a hint. The gate (item g) asks after such a round whether the local checks failed
first, because then there was something to find before the first judged run.

## 3. Task size against pass rate

Size is the number of non-blank changed lines from starter to reference, without tests, computed
by [task_size.py](tools/task_size.py). It is divided by the planned minutes, because sessions were
planned at 60 to 480 minutes ([figure](figures/fig-size-pass.svg), data in
[size_pass.csv](data/size_pass.csv)). Rounds whose image is not tied to a commit in the records, and
HALO level 1, whose reference also repairs level 2, are left out.

| Rounds | Lines per planned minute | Passed in budget |
|---|---:|---|
| 12 rounds: YubiKey `yk08`, `yk09`; GhostTag `r7fix` to `gt20`; QuakeNet `qn07`; HALO `hc12-l2`; AquaLine 3 to 5 | 0.88 to 1.27 | all sessions |
| QuakeNet `qn06` | 1.16 | 2 of 3 |
| UnderDeck `qd05` | 2.39 | 3 of 6 |
| VoltChain `bms09k` | 2.95 | 2 of 6 |
| YubiKey `l3b` | 3.77 | 2 of 6 |
| YubiKey `l3` | 3.95 | 1 of 4 |
| PressGuard `ps10` | 4.53 | 0 of 6 |

The order is clean, and three cautions come with it.

1. **Part of it is built in.** The clock charges minutes per line at 20 to 80 lines per 20 minutes,
   which is 1 to 4 lines a minute. Above 1 line a minute the slowest persona cannot finish in the
   plan at their pace if they type what the reference types; above 4, nobody can. The figure mostly
   shows the clock at work.
2. **Size is not sufficient.** GhostTag was planned at 480 minutes from round 4 on. With drafts of a
   similar size (P/ghosttag:75-76, 274-280) it went from 1 of 5 (`r3fix`) to 5 of 5 (`r7fix`) through better failure messages and sample checks
   (P/ghosttag:98-105, 285-287). QuakeNet went from 2 of 3 to 6 of 6 with an unchanged diff.
3. **Rounds differ in other ways**: image, harness version and the set of personas.

The practical use stands: a task above about 1.3 lines per planned minute should not go to a persona
round. Between 1.3 and 2.4 there are no data. The absolute target of 250 lines (L:2559-2561) is
consistent with this for a 240-minute session, not for a 60-minute one.

The table ends with the images of 24 December; [size_pass.csv](data/size_pass.csv) has not been extended.
VanGate, which had no round then, was cut into three levels after this rule: 36 sessions in six rounds
since 26 December, all passed, 35 in the planned time.

## 4. Other patterns

- **SUS follows success.** The mean is 68.9 over the 909 sessions that passed and 39.4 over the 46
  that did not and answered. Because the same model writes both the code and the answers, this may only show that
  the questionnaire repeats the outcome.
- **Hints are almost unused.** 198 hints in 84 sessions; 844 of 909 passes used none. The hint
  ladders are untested, as already noted on 23 December (L:656-659).
- **Passing does not tell the personas apart any more, the first run does, a little.** Since 25 December each of the six
  has 130 to 132 passes of 132. At the first run pass Ana 91, Andrei 89, Darius 53 and Ioana 55.
- **Minutes are comparable only in part.** 809 passes have a recorded minute; for 99, all until 24 December, the value is an
  upper bound, the end of the block in which the pass happened, and for one there is none. AquaLine's
  drop from 86.2 to 51.7 minutes between rounds 4 and 5 mixes this change of definition with any
  effect of the lab.

### What the emulated run adds

<!-- twin table: begin -->
| Scenario | Judged runs | Refused | Build or host suite red | Only the emulated run red | Share of it | Refused after a green local check |
|---|---:|---:|---:|---:|---:|---:|
| aqualine | 61 | 7 | 0 | 7 | 100 % | 0 |
| cargolog | 24 | 11 | 2 | 9 | 82 % | 3 |
| carpatsat | 83 | 35 | 25 | 10 | 29 % | 0 |
| coldgate | 34 | 10 | 5 | 5 | 50 % | 5 |
| drift | 49 | 44 | 11 | 33 | 75 % | 42 |
| garavoce | 24 | 12 | 8 | 4 | 33 % | 0 |
| ghosttag | 99 | 21 | 18 | 3 | 14 % | 5 |
| gridsync | 85 | 42 | 27 | 15 | 36 % | 5 |
| medpanel | 34 | 10 | 3 | 7 | 70 % | 4 |
| meterlink | 44 | 8 | 1 | 7 | 88 % | 7 |
| partisafe | 58 | 22 | 14 | 8 | 36 % | 17 |
| pinvault | 59 | 44 | 25 | 19 | 43 % | 42 |
| pressguard | 133 | 84 | 33 | 51 | 61 % | 54 |
| quakenet | 30 | 6 | 1 | 5 | 83 % | 6 |
| quiettick | 31 | 7 | 2 | 5 | 71 % | 5 |
| slidestage | 35 | 23 | 1 | 22 | 96 % | 9 |
| stackwatch | 50 | 24 | 11 | 13 | 54 % | 14 |
| steadycut | 46 | 34 | 2 | 32 | 94 % | 27 |
| tidemark | 29 | 11 | 1 | 10 | 91 % | 10 |
| timecage | 30 | 12 | 2 | 10 | 83 % | 8 |
| turnkeeper | 61 | 31 | 2 | 29 | 94 % | 24 |
| undaverde | 173 | 101 | 4 | 97 | 96 % | 100 |
| underdeck | 82 | 41 | 23 | 18 | 44 % | 36 |
| vangate | 65 | 29 | 26 | 3 | 10 % | 0 |
| **All with a host suite** | 1419 | 669 | 247 | 422 | 63 % | 423 |
| halo | 89 | 53 | 1 | 52 | 98 % | 0 |
| quakenet | 20 | 12 | 0 | 12 | 100 % | 11 |
| skypatch | 22 | 10 | 1 | 9 | 90 % | 0 |
| voltchain | 53 | 33 | 0 | 33 | 100 % | 14 |
| yubikey | 79 | 25 | 0 | 25 | 100 % | 0 |
| **All without one** | 263 | 133 | 2 | 131 | 98 % | 25 |
<!-- twin table: end -->

Would a build and a unit-test suite on the host have been enough to grade these tasks? On 1 January 2027 the records held 669
refused runs on scenarios that have such a suite. In 422 of them (63 %) the firmware built, every host test was green, and only the
emulated run refused it; 216 of 751 sessions met this at least once. In 423 refusals the participant's own sample of the suite had been
green just before. The share is highest where the task is about time and the outside world (UndaVerde, SlideStage, TurnKeeper, SteadyCut:
94 to 96 %) and lowest where it is a state machine or a codec that a host test reaches (VanGate 10 %, GhostTag 14 %, CarpatSat 29 %).

Three cautions. The graders skip the emulation when the host suite is red, so the other 247 say nothing about the twin. A refusal
is not always the participant's fault: nine of UndaVerde's were a check stricter than its statement, found on 1 January and repaired, and
VoltChain's first round was refused by a faulty validator. And a stronger host suite would move some runs from one column to the
other; the numbers describe these suites, which were written to hold what a host can judge. The runs are in
[judged_runs.csv](data/judged_runs.csv), counted by [twin_adds.py](tools/twin_adds.py); 196 judged runs from before the loss of
December have no result file any more and are missing.

### What they got stuck on

Every session names the points where it was stuck, with minutes and what resolved them: 1,277 points in 943 sessions. Each
has one cause, given by a reader, not by keywords ([tables](../results/feedback/FEEDBACK-TABLES.md),
[codebook](../results/feedback/CODEBOOK.md)). Two readers of the same 120 points agree on 79 % (kappa 0.755, 95 % interval 0.664 to 0.834),
a third agrees with the second on 54 of 60 (0.867, 0.754 to 0.956). All three are language models.

| Period | Points a session | Minutes a session | Hard work, rule given | Statement | Report or no view of the state | Defect of the lab | Typing clock, sandbox |
|---|---:|---:|---:|---:|---:|---:|---:|
| to 16 December | 2.86 | 84 | 23 % | 14 % | 28 % | 2 % | 22 % |
| 23 and 24 December | 1.51 | 34 | 34 % | 14 % | 10 % | 14 % | 18 % |
| from 25 December | 1.21 | 15 | 45 % | 24 % | 3 % | 3 % | 15 % |

The columns are shares of the minutes inside a period; causes below them are left out. What the reports did not say was the
largest cost in the first rounds, and it has nearly gone; in the same weeks the reports began to name the expected and the actual value. The statement is now
the largest cost that the lab can still remove. Its share is an upper bound: where the readers differ, they differ between "the rule is unclear" and "the rule is hard".

## 5. What LLM personas are evidence of

**They are evidence that**

- a reader who has only the statement can, or cannot, reach a pass: every such failure was
  checked against the code before it was accepted, and some were refused (for example
  P/ghosttag:90, P/yubikey:260);
- the statement, the starter and the checks contradict each other at a named place;
- the grader can be passed without the work. All three unearned GhostTag passes came from the
  red-team persona (rounds 8, 13 and 14).

**They are not evidence of**

- *difficulty or learning.* The model writes dense, correct code that a novice would not. The
  persona who knows only Python passed AquaLine at the first run with 54 changed lines, where the
  reference has 189 (P/aqualine:93, 101-104);
- *time.* Minutes come from a typing clock with assumed paces. Reading, thinking and debugging
  beyond the block length are not modelled, and no pace was calibrated on a person;
- *learning from earlier sessions.* Each session starts without memory of others, so a round after a
  repair is a fresh sample. That is good for comparing images and useless for a learning curve;
- *usability in the sense of SUS.* The scores come from a model that plays a character;
- *independent opinions.* All personas are one model with different sheets. Six agreeing sessions are
  not six independent readers, and no significance test is offered here for that reason.

Only people can turn the difficulty and time estimates in the manifests into measurements. One small pilot with
students on GhostTag has taken place. It left praise and no record of runs, times or hints, so
nothing here rests on it. The next one has to record what the students do, not what they say.

The literature supports these limits. Simulated participants suit exploration, and claims about people
need validation against people [@hullman2026human]. Their questionnaire answers are more uniform
than those of humans [@lukauskas2026plausible], [@li2025chatgpt], and models told to be weak still do not
share the limits of students [@li2026can]. There is counter-evidence for the *order* of difficulty
[@acquaye2026take], [@xiao2024llms], which this study cannot use without human data.

Studies with people have a mean SUS of about 70, and fewer than 5 % of them a mean below 50
[@bangor2009determining]. The means here (68.9 and 39.4) must not be read against that benchmark,
because no validation of the scale with simulated respondents was found. The usual estimates of how many
participants find how many problems assume independent sessions [@schmettow2012sample] and vary widely
even with people [@faulkner2003beyond]; sessions with one model are not independent.

## 6. Where the persona sources disagree

| # | Subject | Source A | Source B | Reading |
|---|---|---|---|---|
| 1 | Sessions of YubiKey `l3` and `l3b` | 2 and 2 (RECOVERED-ROUNDS, lines 28 and 30) | 4 and 6 in the records | The run list cannot see a session that never ran the twin; with it `l3b` looks like 2 of 2 instead of **2 of 6** |
| 2 | Sessions on GhostTag's first image | 6 (same file, line 20) | **11** in three rounds | Same cause |
| 3 | Passes in budget, UnderDeck round 1 | "3 of 6 passed", minutes 184 and 202 for a plan of 180 (P/underdeck:5-18) | the old harness refused a run past the budget (L:2256-2257) | The runs started inside the plan and the block ended outside it: **3 in budget**, minutes are upper bounds |
| 4 | Runs of Ana, YubiKey round 1 | passed at the 4th (P/yubikey:21) | first *counted* run | Three runs were refunded; **first-run pass** here. The same rule applies to `l2r` and `yk08` |
| 5 | Runs of Ana and Andrei, PressGuard | 15 and 8 (L:2526-2527) | **10 and 7** counted (P/pressguard:17-18) | 5 and 1 were lost to the platform |
| 6 | Changed lines of a block | 1,021 (P/pressguard:20) | 816 typed (L:2641-2643) | The counting rule changed on 24 December; compare lines between rounds with care |
| 7 | HALO round 3, level 2: sessions that stopped at 9 of 11 | "five of six" (P/halo:153) | the table above it shows four: Ana went from 7 to 11, Sofia passed at once (P/halo:146-151) | **Four** |
| 8 | PressGuard round 1 | five sessions, one running (L:2521-2530) | **six** (P/pressguard:15-22) | The ledger entry is an interim state |

The 16 round means of SUS that the READMEs state as "mean SUS" agree with the recomputed values; the
955 recorded SUS scores all equal the scores recomputed from the answers.
