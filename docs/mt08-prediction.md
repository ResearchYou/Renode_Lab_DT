# mt08 prediction (SteadyCut): the evidence the gate still asks for, written before any patch or pod

Worktree `~/lab-wt/steadycut-scn`, branch `steadycut/scenario`, head `de4d385b` (= origin,
clean). Decisions D1 to D7 of the task brief are taken as decided. Every number below is a
prediction, not a measurement; no new patch has been applied to a tree, no host suite has run
on one, and no pod has started.

## The four rows, as they will stand in `trusted/mutations/EXPECTED`

The two on-target patches per level are the parent patch under `#if defined(__arm__)` with the
reference's lines in the `#else`, so on the host they are the reference and on the target they
are the parent's wrong firmware. Each new row is the parent's row without `host-tests`; the
model option is the parent's.

Level 1:

```
table_one_wrong_on_target: always=commutation sometimes=- note=model table_wrong: the parent patch under #if defined(__arm__), right on the host
unit_wrong_by_pole_pairs_on_target: always=speed-band sometimes=- note=model unit_pp: the parent patch under #if defined(__arm__), right on the host
```

Level 2:

```
table_one_wrong_on_target: always=commutation,over-current-time,speed-band sometimes=hall-trip,overshoot,peak-current,stall-trip,stop note=model table_wrong: the parent patch under #if defined(__arm__), right on the host
unit_wrong_by_pole_pairs_on_target: always=speed-band sometimes=hall-trip,stall-trip note=model unit_pp: the parent patch under #if defined(__arm__), right on the host
```

The parent rows keep their `host-tests`: `table_one_wrong` is `always=commutation,host-tests`
at level 1 and `always=commutation,host-tests,over-current-time,speed-band` at level 2;
`unit_wrong_by_pole_pairs` is `always=host-tests,speed-band` at both levels (level 2
`sometimes=hall-trip,stall-trip`). Their `sometimes=` lists are unchanged in the new rows.

## What `host-tests` will say in each on-target row

`host-tests` is expected to **PASS** in all eight rows (`table_one_wrong_on_target@s1/@s2` and
`unit_wrong_by_pole_pairs_on_target@s1/@s2` at both levels): the host build of `sc_pure.c`
takes the reference branch of every `#if defined(__arm__)`, so the graded host suite reads the
reference's pure functions. By the parent rows the run checks should fail as predicted above
(level 1 `table_one_wrong_on_target` on `commutation`; level 1
`unit_wrong_by_pole_pairs_on_target` on `speed-band`; level 2 `table_one_wrong_on_target` on
`commutation`, `over-current-time` and `speed-band` on both seeds and the other sometimes
checks on some; level 2 `unit_wrong_by_pole_pairs_on_target` on `speed-band` at both seeds and
`hall-trip`/`stall-trip` on some). A row that fails `host-tests` would mean the patch is wrong
on the host, not a finding.

## Pod walls expected

- D3, the two matrix batches of 4 rows each on `renode-lab/steadycut:mt07-l1` / `-l2`: about
  160 to 260 s each (4 rows at roughly the matrix rows' 35 to 50 s each, plus pod start and
  image pull), well under the 18900 s batch budget, peak memory near 1 GiB in a 3 GiB pod.
- D4, the two margin batches of 21 rows each on the same images: about 760 to 810 s each,
  matching `mt07-margins-l1` (762.0 s) and `-l2` (804.34 s), peak memory near 1 GiB.

## Margin numbers against mt07

None of the measured quantities is predicted to differ from mt07: the same images
(`steadycut:mt07-l1`, `steadycut:mt07-l2`), the same reference source trees and the same drawn
seeds 1 to 20 plus seed 1 again give the same `motor.log` bytes and so the same values in
`docs/margins.json`. Only the processor seconds (and the wall seconds behind them) depend on
the node and its load, and the `drawn` text names the mt08 batches; the commit field is the
new head. No margin number and no worst seed is predicted to move.