# QA tools that need no cluster

Validators are Python programs over text logs, and the logic of most reference firmwares is
plain C with a host suite. Both can be tested on this machine. Four tools, all on stored runs
or exported trees; none of them changes a scenario.

| Tool | Question | Output |
|---|---|---|
| `evidence_audit.py` | If the record of a passing run had said something else, would a check fail? | `evidence-<scenario>.md` |
| `mutate.py` | Which small faults in the reference does the trusted host suite not see? | `mutants-<scenario>.md` |
| `flight_filter.py` | Which of those does an offline UnderDeck flight not see either? | `flights-underdeck.md` |
| `rejudge.py` | Which stored verdicts does a changed validator move? | `rejudge-<scenario>.md` |

`adapters.py` holds what the tools must know about a scenario: evidence files, validator command,
names of the events. A new scenario is one entry there, and one `Suite` in `mutate.py`.

```sh
PY=~/lab-sessions/venv/bin/python
git -C ~/lab-wt/voltchain archive <commit> | tar -x -C /some/tree      # never a live worktree
$PY factory/qa/evidence_audit.py voltchain --tree /some/tree --run ~/lab-runs/bms11/p35000 --out factory/results/qa
$PY factory/qa/mutate.py aqualine --tree /some/tree --patches /some/patches --out factory/results/qa
$PY factory/qa/rejudge.py voltchain --tree /some/tree --out /some/out
$PY -m pytest factory/qa/tests
```

How to read the results:

- A change of the evidence nobody notices is a **candidate**. The changed log can be redundant
  (the validator reads the same fact from another line) or impossible (the real plant would have
  reacted). Values inside a hex payload are not changed. Look at the source before calling it a hole.
- A surviving mutant says the **host suite** does not see the fault. A run check may. `--patches`
  writes the survivors as patches for the cluster.
- `rejudge.py` compares verdicts of one image; an older image had another stimulus.
- Checks that need the image (host suite result, a constant drawn at build) are left out.

[`results/qa/patches/`](../results/qa/patches/) holds the mutants proposed for the cluster: apply with
`patch -p1` in the scenario root. Predictions are in the lane's report, none has been run.

The findings and the ranking against other ideas: [IDEAS-QA.md](../plans/IDEAS-QA.md).
