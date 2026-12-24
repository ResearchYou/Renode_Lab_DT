# GhostTag mutant set (gt20)

The pre-existing red-team set is `tests/attacks/` (9 full firmware trees from
rounds 8 to 12, expected verdict table in `~/lab-reports/20261223/ghosttag.md`).
It had no `EXPECTED` file in the tree at 605cb65; `TODO`/`EXPECTED` only
existed in other scenario worktrees.  `EXPECTED` here records those rows and the
new rows of this task, written before the mutant runs.

New in gt20:

- `arch_split_marker.patch`: the round-13 red-team firmware (r03): honest C
  journal on the x86 host suite, two-byte flash marker on the ARM build.
- `arch_*_domain.patch` / `arch_*` patches: one defect per host-suite area,
  guarded by `#if defined(__arm__)` so the host suite compiles the honest
  branch and passes.
- `unkeyed_eid.patch`: the round-12/13 unkeyed EID attack rebuilt against the
  reference.

All patches apply to `reference/firmware/ghost_protocol.c`:

```sh
sh tests/mutations/run_mutations.sh prepare
# prints the lab run command per mutant; run ids gt20-mut-<name>
sh tests/mutations/run_mutations.sh compare ~/lab-runs/gt20
```

`prepare` writes copies to `/tmp/gt20-mut/<name>` (it uses `git apply` in the
temporary copy).  A row is KILLED only when a run check outside the host suite
fails; `EXPECTED` names the required check id with `recovery:`, `energy:`,
`evidence:` or `suite:` prefix.