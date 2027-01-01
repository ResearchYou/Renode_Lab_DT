# registry and gate

```bash
factory/bin/reggate                           # all of it after a new image, flight or round, and the thesis tables made from it
factory/bin/registry                          # results/registry.json and REGISTRY.md
factory/bin/gate halo                         # one scenario; exit 1 when an item fails
factory/bin/gate --all --markdown factory/results/GATE.md
factory/bin/gate --of-record halo             # the tree persona rounds run on now
```

Both read git trees at their commit, the persona summaries and the runs and build logs under
`~/lab-runs`; they start nothing on the cluster. The items are defined in
[SCENARIO_CONTRACT.md](../SCENARIO_CONTRACT.md), section 7.

A trial of an image with firmware of your own (a solution from the statement alone, a probe) goes into its
own directory under `~/lab-runs` with a file `NOT_EVIDENCE` in it; its runs are then left out.
`~/lab-runs/carry`, where `carry_round.py` flies old sessions again, carries that file too: the answer is
the pack's `REGRESSION.json` or `carried-<tag>.json`, not a row of the matrix.

## Candidate and record

[results/registry-sources.yaml](../results/registry-sources.yaml) names per scenario

- `record`: worktree and image tags of the last persona round. The persona preflight accepts these
  tags only.
- `candidate`: worktree and tags that are to replace them. The registry and the gate judge the
  candidate where there is one and print its commit and tags.

`images` is `{level: tag}`: one tree with a level per build argument has one image per level
(`{1: aql17, 2: aql17-l2}`), a scenario without levels has `{all: qn09}`, `{1: null, 2: bms12b}` has no image of level 1 yet, and `{}` means nothing is built.

## Promotion

A candidate becomes the record by an edit of the sources file, never by a tool. On disk must be:

1. the candidate's work committed: only HEAD is read;
2. for each level, the record of the last `lab build` of its tag, with its commit (next section):
   item (k) is PASS;
3. a reference run that passed, a starter run that failed exactly as `baseline` says, and the
   mutant matrix, all of that build: item (l) is PASS;
4. `gate <scenario>` without FAIL, and a sentence in the round's README for each UNKNOWN.
5. what a student opens: `session.py extract` for each new tag, then `ide-check --all` without a line for the scenario. It works out
   without docker what the IDE image of each level holds and compares it byte for byte with what the runtime image gives; no
   persona session looks at the IDE.

The commands and pod minutes of the runs that are still missing: [`../results/NEXT-RUNS.md`](../results/NEXT-RUNS.md)
(for the heads it names; `registry` does not refresh it). `missing_rows.py IMAGE:TAG ROWS.tsv` lists the rows of a pack
that no run on disk has answered for that build. Give `--exact` for a ROWS file that holds a part of a matrix (one phase,
one seed): without it a name that has as many verdicts as the file has rows of it is dropped, whatever their settings.

Then replace `record` by the content of `candidate`, delete `candidate`, run `registry` and
`gate --all --markdown factory/results/GATE.md`, and commit the four files together. The preflight
accepts the new tags from then on and refuses the old ones.

## Draws that void a run

`host_case_survey.py [--seconds 25] [TREE...]` draws the host suite of every scenario many times: two cases with one id
or a draw that ends in an error voids a participant's run, once in some thousand, which no matrix is sure to show.

## A persona round on an earlier image

```bash
carry_round.py pack ~/lab-runs/carry/coldgate-cg17-l1 --scenario coldgate --from cg15-l1 --to cg17-l1   # refuses when the surfaces differ
lab batch --image renode-lab/coldgate:cg17-l1 --rows .../ROWS.tsv --pack ~/lab-runs/carry/coldgate-cg17-l1 --out .../runs --id ...
carry_round.py report ~/lab-runs/carry/coldgate-cg17-l1    # writes results/personas/coldgate/carried-cg17-l1.json, read by gate item (g)
```

Both surfaces must be under `~/lab-sessions/surfaces/<image>-<tag>` (`session.py extract`). The rule is in the contract, section 7.
`report ... --repaired 'green-wave=why'` (again for each check) ends a session where a submission passes now that a check had refused wrongly.

When the statement did change, `pack --changed` packs the round for a **regression run**: `report` writes `OUT/REGRESSION.json`, the gate reads
nothing of it. Fly it on every new image whose host suite, checks or statement moved: a firmware of a real session that passed and now fails is a
finding, about the grader or about a rule that became stricter.

## Tag = commit, digest

`lab build` prints one JSON line and keeps it as `~/lab-runs/_builds/<image>-<tag>-<time>.json`:

| Key | Value |
|---|---|
| `digest` | the image; a run's `image_id` in `metrics.json` has the same |
| `revision` | commit of the sources: found by itself in a git checkout, else `--revision` |
| `dirty` | `true` when a checkout differs from that commit, `null` when nobody could tell |
| `build_args` | `{"LAB_LEVEL": "2"}` |

Building from an unpacked `git archive`, pass the commit: `lab build DIR --image NAME:TAG --revision
SHA`. The gate then reports it as the caller's word. A dirty build is UNKNOWN.

For a build without a recorded commit the gate compares the directory `src/` or `src-<image name>/`
beside the build log with the last commits of the branch. That works when it was unpacked with
`git archive <commit>` before the build and not touched since. An image that has neither is UNKNOWN;
its reference and starter runs do not help.

A batch row that sets another level than its image has (`LAB_LEVEL=4` on YubiKey's level 3 image) counts
for that level, when both images are the judged tree. Reference and starter must run on the image itself.

A build made from an older commit still counts when no file that goes into the image (a `COPY`
source that `.dockerignore` does not name, or the Dockerfile) has changed since.

## A flight

`fly-matrix` builds the images of a commit, flies a pack level by level (reference and starter rows first; a reference that
does not pass stops it) and compares with EXPECTED. The pack comes from the scenario's own `pack.py`:

```bash
python3 tests/pack.py 1 ~/lab-runs/uv17/pack/l1            # one directory per level
factory/bin/keep uv17 ~/lab-runs/uv17/orch.out $PWD/factory/bin/fly-matrix --worktree ~/lab-wt/undaverde-scn --commit HEAD \
    --name undaverde --tag uv17 --arg LAB_LEVEL --levels "1 2 3" --pack ~/lab-runs/uv17/pack --out ~/lab-runs/uv17 --cpu 2
tail ~/lab-runs/uv17/orch.log                              # compare l1 rc=0: MATRIX ... mismatch=0 OK
```

`flight-queue LIST` starts matrices in the order of a list, each when the namespace has room for all its pods (`quota-room.py`) and the one before has taken its own; what
`LIST.reserve` names stays free for workers and persona runs. The list may be changed while it runs: `keep flights LOG $PWD/factory/bin/flight-queue ~/lab-runs/flights.tsv`.

`park-flight DIR TAG "LEVELS" [SUFFIX]` gives a running flight's pods back and keeps the rows that are done: it copies them out of the pods, ends the client, merges
the tables and writes the rows still to fly to `left-l<n>.tsv`. `unpark-flight DIR NAME TAG "LEVELS" PACK EXPECTED MEM PODS ROWTIMEOUT` flies those rows into the next `l<n>-rest<k>` and
compares all directories of a level together. Used for AquaLine `aql27`, parked twice in the night of 31 December for flights that could not wait.

`keep NAME LOG COMMAND...` starts the command as its own systemd user unit `factory-NAME`: a flight, a chain or a queue then
outlives the session that started it. `setsid nohup` does not do that, the process stays in the session's unit and is killed with
it. The command needs absolute paths (it starts in the home directory).
