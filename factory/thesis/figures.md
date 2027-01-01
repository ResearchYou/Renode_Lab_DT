# Figures and tables for the thesis

Two figures are drawn. matplotlib is not installed in `~/lab-sessions/venv`, so
[figures.py](tools/figures.py) writes SVG with the standard library, from CSV files that stay beside
them. To rebuild everything, from `factory/thesis/tools`:

```bash
python3 persona_table.py                          # data/persona_*.csv, .md, table in results-personas.md
python3 task_size.py --out ../data/task_size.csv  # needs the scenario commits in the repository
python3 figures.py                                # figures/*.svg and data/size_pass.csv
python3 persona_table.py --check                  # exit 1 when the table is out of date
python3 scenario_table.py                         # data/scenario_levels.csv and the tables of results-scenarios.md; factory/bin/reggate runs it
python3 twin_adds.py collect                      # data/judged_runs.csv and its table; only where ~/lab-sessions is
```

| # | Figure or table | Shows | Data | State |
|---|---|---|---|---|
| F1 | [Outcome of every persona round](figures/fig-rounds.svg) | ceiling, floor and the rounds between | [persona_rounds.csv](data/persona_rounds.csv) | drawn |
| F2 | [Size per planned minute against passes](figures/fig-size-pass.svg) | when a task does not fit its session | [size_pass.csv](data/size_pass.csv), from [task_size.csv](data/task_size.csv) | drawn |
| T1 | Incident to rule | how the method grew | [method.md](method.md), section 1 | written |
| T2 | Persona rounds | all rounds with one set of definitions | [persona_table.md](data/persona_table.md) | generated |
| T3 | The lab: scenarios and levels | lines, checks, wrong and right programs, margins, rounds | [scenario_levels.csv](data/scenario_levels.csv) | generated, in [results-scenarios.md](results-scenarios.md) |
| T4 | Disagreements between sources | which number is used and why | results-scenarios-202612.md and results-personas.md, last sections | written |
| T7 | What the emulated run adds | refusals that a host suite would have missed, per scenario | [judged_runs.csv](data/judged_runs.csv) | generated, in results-personas.md section 4 |
| F3 | Mutant classes per scenario | strength of each grader | T3 has the counts; 95 % are refused by the run at every seed, so a figure would be one colour | dropped |
| F4 | Verdict of the reference over seed or phase, one strip per scenario | why one draw is not enough | `results.json` of the sweep runs in `~/lab-runs/` on the lab host; to be exported to CSV | to do |
| F5 | Margin of each UnderDeck check over 129 evaluations, against its limit | a limit without a failure rate | R/qd08 (`~/lab-reports/20261224/qd08.md`), goal check d | to do |
| F6 | Two native builds and one ARM build of the participant's code, with the trust boundary | host/target split | drawing, from method.md section 4 | to do |
| F7 | Progress of checks over charged minutes, one line per session | how sessions recover | `runs[]` in `factory/results/personas/*/*/summary.json`; older records have no minute per run | to do |
| T5 | Points of the untouched starter | why a raw score misleads | ledger, lines 1199-1208 | copy |
| T6 | Evidence audit: check, source, can the participant write it | what a pass proves | exists for GhostTag only (R/gt20) | waits for the other nine |
