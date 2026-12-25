# registry and gate

```bash
factory/bin/registry                          # results/registry.json and REGISTRY.md
factory/bin/gate halo                         # one scenario; exit 1 when an item fails
factory/bin/gate --all --markdown factory/results/GATE.md
factory/bin/gate --of-record halo             # the tree persona rounds run on now
```

Both read git trees at their commit, the persona summaries and the runs and build logs under
`~/lab-runs`; they start nothing on the cluster. The items are defined in
[SCENARIO_CONTRACT.md](../SCENARIO_CONTRACT.md), section 7.

## Candidate and record

[results/registry-sources.yaml](../results/registry-sources.yaml) names per scenario

- `record`: worktree and image tags of the last persona round. The persona preflight accepts these
  tags only.
- `candidate`: worktree and tags that are to replace them. The registry and the gate judge the
  candidate where there is one and print its commit and tags.

`images` is `{level: tag}`: one tree with a level per build argument has one image per level
(`{1: aql17, 2: aql17-l2}`), a scenario without levels has `{all: qn09}`, and `{}` means nothing is built.

## Promotion

A candidate becomes the record by an edit of the sources file, never by a tool. On disk must be:

1. the candidate's work committed: only HEAD is read;
2. for each level, the log of the last `lab build` of its tag as `~/lab-runs/<dir>/build*.log`, and
   what it was built from (next section): item (k) is PASS;
3. a reference run that passed, a starter run that failed exactly as `baseline` says, and the
   mutant matrix, all of that build: item (l) is PASS;
4. `gate <scenario>` without FAIL, and a sentence in the round's README for each UNKNOWN.

Then replace `record` by the content of `candidate`, delete `candidate`, run `registry` and
`gate --all --markdown factory/results/GATE.md`, and commit the four files together. The preflight
accepts the new tags from then on and refuses the old ones.

## Tag = commit, digest

The digest comes from the JSON line `lab build` prints, or from a run's `image_id`. The commit comes
from that line too, once `lab build` writes these keys into it:

| Key | Value |
|---|---|
| `revision` | full commit id of the sources |
| `dirty` | `true` when the sources differ from that commit |
| `build_args` | `{"LAB_LEVEL": "2"}` |

Until then the gate compares the directory `src/` beside the build log with the last commits of the
branch. That works when `src/` was unpacked with `git archive <commit>` before the build and not
touched since. An image that has neither is UNKNOWN; its reference and starter runs do not help.

A build made from an older commit still counts when no file that goes into the image (a `COPY`
source that `.dockerignore` does not name, or the Dockerfile) has changed since.
