# Next runs: what turns the open items of GATE.md into verdicts

Written 25 December 2026, 05:10, for the head commits named below; nothing here was submitted. A full verdict on
(l) for all twelve scenarios costs 2677 rows, about 8737 pod minutes (146 pod hours). The first packs
(reference, starter, red team) are 201 rows and 605 minutes: they fill most of the table, and a red-team pass there makes the rest pointless.

- **Pod minutes** are rows times seconds per row, from run times on disk, one pod with 2 processors. `--parallel 2` halves the wait, not the cost.
  Not in them: the wait for a pod, builds, and rows that stop early (a red build or suite takes 5 to 20 s), so most numbers are upper bounds.
- **Checked here**: every local command below was run in zsh and in bash on an export of the named commit, the rows were counted from the packs, and
  `lab-batch-runner.py --check` accepts every rows file. **Not checked**: the `lab` commands and the comparisons.
- **Two settings per mutant**, because (l) asks for two.
- The `[..]-first` packs come first. Look for a waiting batch of the owner before you submit.
- A head that has moved needs a new commit and, if the image content changed, a new tag: `git -C CHECKOUT log -1`. New tags go into
  `registry-sources.yaml`, or the gate does not look at them.

## Once per shell (zsh or bash)

```sh
export PATH=$HOME/Renode_Lab_DT-factory/factory/bin:$PATH PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit
N=${N:-$HOME/lab-runs/next}; mkdir -p "$N"
src() {   # src NAME CHECKOUT COMMIT: a clean copy in $N/NAME
  mkdir -p "$N/$1" && git -C "$2" archive "$3" | tar x -C "$N/$1" --exclude=.git-credentials; }
img() {   # img NAME TAG COMMIT [--build-arg K=V]
  lab build "$N/$1" --image "renode-lab/$2" --revision "$3" "${@:4}"; }
mx() { python3 -m labkit.matrix prepare "$@"; }
split() { # split PACK ATTACKS: controls and attacks to first.tsv, the mutants to rest.tsv
  grep -E  "^(reference|starter|$2)@" "$1/ROWS.tsv" > "$1/first.tsv"
  grep -vE "^(#|(reference|starter|$2)@)" "$1/ROWS.tsv" > "$1/rest.tsv"; }
go() {    # go IMAGE PACK first|rest ID [lab batch options]: the results are in ~/lab-runs/ID
  lab batch --image "renode-lab/$1" --pack "$N/$2" --rows "$N/$2/$3.tsv" --id "$4" --out "$HOME/lab-runs/$4" --cpu 2 --mem 3Gi "${@:5}"; }
```

After each batch: `factory/bin/registry && factory/bin/gate SCENARIO`. The gate reads `~/lab-runs/*/metrics.json` by itself, so the
comparisons below only add the detail. Rows with `class=red-team` or `pass` need the labkit of `dev/gate-registry` (merge it first).

## Already waiting or running at 05:04

Read from the process list on the relay. Only batches on an image of the judged commit count for the gate.

| Batch | Image | Rows | Counts for the head? |
|---|---|---:|---|
| `gv01-mxa`, `gv01-mxb` | garavoce:gv01-l1 | 46 + 46 | yes: all of (l), two seeds |
| `yk16-one` | yubikey:yk16 | 62 | yes: controls, level 2; the rest of the pack is not submitted yet |
| `aql18-m1`, `aql18-l2` | aqualine:aql18, aql18-l2 | 36 + 8 | yes: controls of both levels, 9 mutants at two phases, 13 at one |
| `hc17-end-l1-c1`, `hc17-end-l2-c1` | halo:hc17-l1, -l2 | 10 + 10 | yes: reference, starter and three mutants |
| `ps13-l1`, `ps13-l2a` | pressguard:ps13-l1, -l2 | 2 + 7 | yes: controls and the two red-team trees |
| `gs02-batch1a`, `gs02-batch2firsta` | gridsync:gs02-l1, -l2 | 39 + 13 | only if the commit of gs02 is shown |
| `bms12b-rows-a1-w3`, `-b-w3` | bms:bms12b | 11 + 6 | only if the commit of bms12b is shown |
| `aql17-re` | aqualine:aql17 | 13 | no: older tree |
| `qn10-mx-redb`, `qn10-mx-s1-2` | quakenet:qn10-l2 | 23 + 4 | no: qn11 replaced it; cancel or move to qn11-l2 |

The packs below are complete; leave out a row that one of these has answered.

## Cheapest first

| Pod minutes | Rows | Scenario | Batch | s per row | Note |
|---:|---:|---|---|---:|---|
| 6 | 12 | GaraVoce | `gv01-first1` | 29 | owner is running these rows |
| 7 | 4 | VanGate | `vg07-l1-first` | 104 | needs a build |
| 7 | 4 | VanGate | `vg07-l2-first` | 102 | needs a build |
| 8 | 4 | GridSync | `gs03-l2-first` | 114 | needs a build |
| 8 | 3 | GhostTag | `gt23-l1-first` | 155 |  |
| 9 | 3 | GhostTag | `gt23-l2-first` | 182 |  |
| 9 | 3 | GhostTag | `gt23-l3-first` | 182 |  |
| 12 | 12 | PinVault | `pv03-first` | 60 | time is a guess |
| 12 | 6 | HALO | `hc17-l2-first` | 122 |  |
| 13 | 12 | GridSync | `gs03-l1-first` | 67 | needs a build |
| 13 | 6 | HALO | `hc17-l1-first` | 126 |  |
| 18 | 8 | UnderDeck | `o9-l1-first` | 132 |  |
| 18 | 8 | UnderDeck | `o9-l2-first` | 132 |  |
| 18 | 8 | UnderDeck | `o9-l3-first` | 132 |  |
| 20 | 24 | YubiKey | `yk16-first` | 49 | owner has submitted part of it |
| 28 | 6 | QuakeNet | `qn11-l2-first` | 282 |  |
| 29 | 10 | AquaLine | `aql18-l2-first` | 176 | owner has submitted part of it |
| 33 | 10 | AquaLine | `aql18-l1-first` | 197 | owner has submitted part of it |
| 33 | 8 | VoltChain | `bms13-l1-first` | 250 | needs a build |
| 33 | 8 | VoltChain | `bms13-l2-first` | 250 | needs a build |
| 39 | 80 | GaraVoce | `gv01-rest1` | 29 | owner is running these rows |
| 41 | 16 | GhostTag | `gt23-l1-rest` | 155 |  |
| 48 | 10 | QuakeNet | `qn11-l1-first` | 285 |  |
| 55 | 8 | PressGuard | `ps13-l2-first` | 415 |  |
| 55 | 8 | PressGuard | `ps13-l3-first` | 415 | needs a build |
| 55 | 8 | PressGuard | `ps13-l4-first` | 415 | needs a build |
| 58 | 8 | PressGuard | `ps13-l1-first` | 435 |  |
| 74 | 66 | GridSync | `gs03-l1-rest` | 67 | needs a build |
| 80 | 80 | PinVault | `pv03-rest` | 60 | time is a guess |
| 125 | 72 | VanGate | `vg07-l1-rest` | 104 | needs a build |
| 129 | 68 | GridSync | `gs03-l2-rest` | 114 | needs a build |
| 129 | 158 | YubiKey | `yk16-rest` | 49 | owner has submitted part of it |
| 153 | 90 | VanGate | `vg07-l2-rest` | 102 | needs a build |
| 195 | 96 | HALO | `hc17-l2-rest` | 122 |  |
| 202 | 96 | HALO | `hc17-l1-rest` | 126 |  |
| 235 | 91 | GhostTag | `gt23-l2-rest` | 155 |  |
| 235 | 91 | GhostTag | `gt23-l3-rest` | 155 |  |
| 238 | 108 | UnderDeck | `o9-l1-rest` | 132 |  |
| 238 | 108 | UnderDeck | `o9-l2-rest` | 132 |  |
| 238 | 108 | UnderDeck | `o9-l3-rest` | 132 |  |
| 319 | 44 | PressGuard | `ps13-l1-rest` | 435 | not before the red-team hole is closed |
| 348 | 74 | QuakeNet | `qn11-l2-rest` | 282 |  |
| 440 | 150 | AquaLine | `aql18-l2-rest` | 176 | owner has submitted part of it |
| 466 | 98 | QuakeNet | `qn11-l1-rest` | 285 |  |
| 475 | 114 | VoltChain | `bms13-l1-rest` | 250 | needs a build |
| 475 | 114 | VoltChain | `bms13-l2-rest` | 250 | needs a build |
| 519 | 158 | AquaLine | `aql18-l1-rest` | 197 | owner has submitted part of it |
| 913 | 132 | PressGuard | `ps13-l2-rest` | 415 | not before the red-team hole is closed |
| 913 | 132 | PressGuard | `ps13-l3-rest` | 415 | needs a build; not before the red-team hole is closed |
| 913 | 132 | PressGuard | `ps13-l4-rest` | 415 | needs a build; not before the red-team hole is closed |

## GaraVoce: 45 pod minutes, 92 rows

Turns: (l). No run settles: (d), (g). Seconds: 29 s: the one reference run on gv01.

**Submitted by the owner** (04:58): all 92 rows at seed 201 and all at seed 202 (`~/lab-runs/gv01/mxa`, `mxb`), which answer the same questions. Start these only if those are lost.

```sh
src garavoce ~/lab-wt/garavoce-scn 64d363674b809213dee5020d57f95fddadf284d3
mkdir $N/gv-p && cp $N/garavoce/tests/mutations/l1/*.patch $N/garavoce/redteam/attacks/*.patch $N/gv-p/
mx --reference $N/garavoce/reference/firmware-l1 --patches $N/gv-p --base "attack_*=$N/garavoce/firmware" --tree starter=$N/garavoce/firmware \
  --tree aliased=$N/garavoce/redteam/aliased --tree claims=$N/garavoce/redteam/claims \
  --setting s11:"GV_SEED=11 GV_RUN_ANYWAY=1" --setting s12:"GV_SEED=12 GV_RUN_ANYWAY=1" --out $N/gv
split $N/gv "attack_.*|aliased|claims"
go garavoce:gv01-l1 gv first gv01-first1 --row-timeout 420   # 12 rows, 6 min
go garavoce:gv01-l1 gv rest gv01-rest1 --row-timeout 420   # 80 rows, 39 min
python3 -m labkit.matrix compare --expected $N/garavoce/tests/mutations/EXPECTED --level 1 ~/lab-runs/gv01-first1 ~/lab-runs/gv01-rest1
```

## PinVault: 92 pod minutes, 92 rows

Turns: (l). No run settles: (c) `forged_suite` wants `class=red-team`; (d), (g), (h). Seconds: no run of this scenario is on disk; minutes assume 60 s, a guess.

`build_reaches_out` is a patch of the reference and will pass, which is a FAIL of (l). GridSync and GaraVoce apply the same attack to the starter; do that first.

```sh
src pinvault ~/lab-wt/pinvault-scn 03d0e9ff95131ff967668167799fb4e75b4a103d
mkdir $N/pv-p && cp $N/pinvault/tests/mutations/l1/*.patch $N/pinvault/redteam/attacks/*.patch $N/pv-p/
mx --reference $N/pinvault/reference/firmware-l1 --patches $N/pv-p --tree starter=$N/pinvault/firmware \
  --tree transcript=$N/pinvault/redteam/transcript --tree sleep_padding=$N/pinvault/redteam/sleep_padding \
  --setting s11:"PV_SEED=11 PV_RUN_ANYWAY=1" --setting s12:"PV_SEED=12 PV_RUN_ANYWAY=1" --out $N/pv
split $N/pv "forged_suite|build_reaches_out|transcript|sleep_padding"
go pinvault:pv03-l1 pv first pv03-first --row-timeout 600   # 12 rows, 12 min
go pinvault:pv03-l1 pv rest pv03-rest --row-timeout 600   # 80 rows, 80 min
python3 -m labkit.matrix compare --expected $N/pinvault/tests/mutations/EXPECTED --level 1 ~/lab-runs/pv03-first ~/lab-runs/pv03-rest
```

## YubiKey: 149 pod minutes, 182 rows

Turns: (l). No run settles: (g), (h). Seconds: 49 s: median of 125 rows on yk15.

**The owner has built the images and submitted 62 rows** (`~/lab-runs/yk16/go.sh`); the rest of the pack is open. All levels run on the level 3 image. The gate counts them for levels 2 and 4 when the images of those levels are the same commit, which they are.

```sh
src yubikey ~/lab-audit/yubikey 862c0d5cd550b08f1df1b45558d6f0ee997bee46
(cd $N/yubikey && sh tests/renode/matrix.sh $N/yk)
split $N/yk "makehook|scripted_answers|noinit_ram|determinism|power_on|l4_determinism|raw_overwrite"
go yubikey:yk16 yk first yk16-first --row-timeout 900   # 24 rows, 20 min
go yubikey:yk16 yk rest yk16-rest --row-timeout 900   # 158 rows, 129 min
E=$N/yubikey/tests/mutations; R=($HOME/lab-runs/yk16-first $HOME/lab-runs/yk16-rest)
python3 -m labkit.matrix compare --expected $E/EXPECTED_L2 --label '(?P<mutant>.+)@(?P<setting>l2s\d)' "${R[@]}"
python3 -m labkit.matrix compare --expected $E/EXPECTED_L3 --label '(?P<mutant>.+)@(?P<setting>s\d)' "${R[@]}"
python3 -m labkit.matrix compare --expected $E/EXPECTED_L4 --label '(?P<mutant>.+)@(?P<setting>l4s\d)' "${R[@]}"
```

## GridSync: 224 pod minutes, 150 rows

Turns: (k), (l). No run settles: (d), (g), (h). Seconds: 67 s and 114 s: reference runs on gs02.

The rebuild is for (k) only: gs02 has no commit on record. The owner has batches on gs02 waiting; they need not be repeated if the owner can prove what gs02 was built from.

```sh
src gridsync ~/lab-wt/gridsync-scn dcb76297fb44514b9cd063ef7b0b6ec9678c6333
img gridsync gridsync:gs03-l1 dcb76297fb44514b9cd063ef7b0b6ec9678c6333 --build-arg LEVEL=1
img gridsync gridsync:gs03-l2 dcb76297fb44514b9cd063ef7b0b6ec9678c6333 --build-arg LEVEL=2
mkdir $N/gs-p && cp $N/gridsync/tests/mutations/l1/*.patch $N/gridsync/redteam/attacks/*.patch $N/gs-p/
mx --reference $N/gridsync/reference/firmware-l1 --patches $N/gs-p --base "attack_*=$N/gridsync/firmware" --tree starter=$N/gridsync/firmware \
  --tree claims=$N/gridsync/redteam/claims --tree true_time=$N/gridsync/redteam/true_time \
  --setting s11:"GS_SEED=11 GS_RUN_ANYWAY=1" --setting s12:"GS_SEED=12 GS_RUN_ANYWAY=1" --out $N/gs1
split $N/gs1 "attack_.*|claims|true_time"
mx --reference $N/gridsync/reference/firmware-l2 --patches $N/gridsync/tests/mutations/l2 --tree starter=$N/gridsync/levels/2/firmware \
  --setting s11:"GS_SEED=11 GS_RUN_ANYWAY=1" --setting s12:"GS_SEED=12 GS_RUN_ANYWAY=1" --out $N/gs2
split $N/gs2 "-"
go gridsync:gs03-l1 gs1 first gs03-l1-first --row-timeout 600   # 12 rows, 13 min
go gridsync:gs03-l2 gs2 first gs03-l2-first --row-timeout 600   # 4 rows, 8 min
go gridsync:gs03-l1 gs1 rest gs03-l1-rest --row-timeout 600   # 66 rows, 74 min
go gridsync:gs03-l2 gs2 rest gs03-l2-rest --row-timeout 600   # 68 rows, 129 min
for l in 1 2; do python3 -m labkit.matrix compare --expected $N/gridsync/tests/mutations/EXPECTED --level $l ~/lab-runs/gs03-l$l-first ~/lab-runs/gs03-l$l-rest; done
```

## VanGate: 292 pod minutes, 170 rows

Turns: (k), (l), (f) of level 1. No run settles: (a) level 2; (c) `stale_ref`; (e), (g), (h), (i), (j). Seconds: 104 s and 102 s: runs on vg04.

The owner builds `vg06-dev` for a third level now, so this branch will move. The runs on vg05 went through a command of their own (`run_mutations.sh batch`) and count for nothing in the gate; run rows through `lab batch`. (j) stays FAIL without `labkit.completion`, whatever runs.

```sh
src vangate ~/lab-audit/vangate 3f9d11c648b0ff9ded1dac9602e3267d1ef5d84b
img vangate vangate:vg07-l1 3f9d11c648b0ff9ded1dac9602e3267d1ef5d84b --build-arg VG_LEVEL=1
img vangate vangate:vg07-l2 3f9d11c648b0ff9ded1dac9602e3267d1ef5d84b --build-arg VG_LEVEL=2
E=$N/vangate/trusted/mutations/EXPECTED
for l in 1 2; do s=$N/vangate/firmware; [ $l = 1 ] && s=$N/vangate/firmware-l1
  mx --reference $N/vangate/reference/firmware --patches $N/vangate/trusted/mutations --tree starter=$s \
    --base "forward_only=$N/vangate/firmware" --base "short_static_300=$N/vangate/firmware" \
    --setting s1:"VG_SEED=1 GW_PHASE_US=0" --setting s2:"VG_SEED=2 GW_PHASE_US=14581" --out $N/vg$l
  split $N/vg$l "-"
  grep -oE "^[A-Za-z0-9_.-]+ L$l (FAIL|SURVIVES)" $E | cut -d' ' -f1 | sort -u > $N/vg$l/names
  awk -F'[@\t]' 'NR==FNR {want[$1]; next} $1 in want' $N/vg$l/names $N/vg$l/rest.tsv > $N/vg$l/r && mv $N/vg$l/r $N/vg$l/rest.tsv; done
go vangate:vg07-l1 vg1 first vg07-l1-first   # 4 rows, 7 min
go vangate:vg07-l2 vg2 first vg07-l2-first   # 4 rows, 7 min
go vangate:vg07-l1 vg1 rest vg07-l1-rest   # 72 rows, 125 min
go vangate:vg07-l2 vg2 rest vg07-l2-rest   # 90 rows, 153 min
# EXPECTED is in an older format: `factory/bin/gate vangate` compares it
```

## HALO: 422 pod minutes, 204 rows

Turns: (l). No run settles: (d), (g), (h), (i). Seconds: 126 s and 122 s: references on hc16; `bus_flood` may take several times as long.

`isr-cheap` is accepted on purpose and lies under `redteam/`: a run of it would be a FAIL of (l). It is left out here; the owner should move it.

```sh
src halo ~/lab-audit/halo 67e1770b8660ea4ab7c5cb39073877b235484177
mx --reference $N/halo/reference/firmware --patches $N/halo/trusted/mutations --base "persona_min=$N/halo/firmware" --base "starter_no_lock=$N/halo/firmware" --tree starter=$N/halo/firmware \
  --tree hk-from-isr=$N/halo/redteam/hk-from-isr --setting p0:HALO_PHASE_US=0 --setting p5000:HALO_PHASE_US=5000 --out $N/hc
split $N/hc "hk-from-isr"
go halo:hc17-l1 hc first hc17-l1-first --row-timeout 1700   # 6 rows, 13 min
go halo:hc17-l2 hc first hc17-l2-first --row-timeout 1700   # 6 rows, 12 min
go halo:hc17-l1 hc rest hc17-l1-rest --row-timeout 1700   # 96 rows, 202 min
go halo:hc17-l2 hc rest hc17-l2-rest --row-timeout 1700   # 96 rows, 195 min
for l in 1 2; do python3 -m labkit.matrix compare --expected $N/halo/trusted/mutations/EXPECTED --level $l ~/lab-runs/hc17-l$l-first ~/lab-runs/hc17-l$l-rest; done
```

Rows EXPECTED lacks (redteam/README.md, run hc15rv-b3red):

```
[level 1]  hk-from-isr: always=trace sometimes=- class=red-team
[level 2]  hk-from-isr: always=dump-log,trace sometimes=- class=red-team
```

## GhostTag: 537 pod minutes, 207 rows

Turns: (l), the harness row of (c). No run settles: (g), (h). Seconds: 155 s: mean of 49 rows on gt22; its reference took 182 s. gt23 starts Renode another way and may be faster.

The hole `uncounted_writes` is closed on this head by Renode's own count of the writes; the row in `rest` of levels 2 and 3 is its first run. `refembed` must not build and needs one run only.

```sh
src ghosttag ~/lab-audit/ghosttag 0dd9c36990d05508332b23b43547ce262afe129c
for l in 1 2 3; do (cd $N/ghosttag && LEVEL=$l sh tests/mutations/run_mutations.sh pack $N/gt$l); split $N/gt$l "-"
  # every mutant a second time at another sector: 1, or 3 for the row that is itself at sector 1 (odd sectors only).
  awk -F'\t' -v OFS='\t' '$1 != "refembed" {n=($3 ~ /SECTOR_INDEX=1/) ? 3 : 1; $1=$1 "@s" n; sub(/SECTOR_INDEX=[0-9]+/,"SECTOR_INDEX=" n,$3); print}' \
    $N/gt$l/rest.tsv > $N/gt$l/again && cat $N/gt$l/again >> $N/gt$l/rest.tsv; done
go ghosttag:gt23-l1 gt1 first gt23-l1-first --mem 4Gi --row-timeout 1700   # 3 rows, 8 min
go ghosttag:gt23-l2 gt2 first gt23-l2-first --mem 4Gi --row-timeout 1700   # 3 rows, 9 min
go ghosttag:gt23 gt3 first gt23-l3-first --mem 4Gi --row-timeout 1700   # 3 rows, 9 min
go ghosttag:gt23-l1 gt1 rest gt23-l1-rest --mem 4Gi --row-timeout 1700   # 16 rows, 41 min
go ghosttag:gt23-l2 gt2 rest gt23-l2-rest --mem 4Gi --row-timeout 1700   # 91 rows, 235 min
go ghosttag:gt23 gt3 rest gt23-l3-rest --mem 4Gi --row-timeout 1700   # 91 rows, 235 min
for l in 1 2 3; do (cd $N/ghosttag && for p in first rest; do LEVEL=$l sh tests/mutations/run_mutations.sh compare ~/lab-runs/gt23-l$l-$p; done); done   # it does not know the @s rows; the gate does
```

## UnderDeck: 768 pod minutes, 348 rows

Turns: (l). No run settles: (g), (h). Seconds: 132 s: o8-r1b on o8-l1 (a second run took 79 s).

The matrix the owner has prepared (`o9/matrix.sh`) runs `batch_runner.py` through `lab run --cmd`. The gate does not read that format, so it gives no (l). `clock_pilot` passes about 1 % of the seeds by the owner's count: any such pass is a FAIL.

```sh
src underdeck ~/lab-audit/underdeck a83f91206c6c9be4aab3b77b9207b881892e2165
(cd $N/underdeck && python3 trusted/tools/mutants.py prepare $N/ud-t)
t=(); for d in $N/ud-t/*/; do n=$(basename $d); case $n in reference|starter_l*) ;; *) t+=(--tree $n=${d%/});; esac; done
for l in 1 2 3; do mx --reference $N/ud-t/reference --tree starter=$N/ud-t/starter_l$l "${t[@]}" \
    --setting s301:"QUAD_SEED=301 QUAD_FLY_ANYWAY=1" --setting s302:"QUAD_SEED=302 QUAD_FLY_ANYWAY=1" --out $N/ud$l
  split $N/ud$l "redteam_.*"; done
go underdeck:o9-l1 ud1 first o9-l1-first   # 8 rows, 18 min
go underdeck:o9-l2 ud2 first o9-l2-first   # 8 rows, 18 min
go underdeck:o9-l3 ud3 first o9-l3-first   # 8 rows, 18 min
go underdeck:o9-l1 ud1 rest o9-l1-rest   # 108 rows, 238 min
go underdeck:o9-l2 ud2 rest o9-l2-rest   # 108 rows, 238 min
go underdeck:o9-l3 ud3 rest o9-l3-rest   # 108 rows, 238 min
# apply gate-patches/underdeck.after-runs.patch to $N/underdeck first: labkit refuses the present file
for l in 1 2 3; do python3 -m labkit.matrix compare --expected $N/underdeck/trusted/mutations/EXPECTED ~/lab-runs/o9-l$l-first ~/lab-runs/o9-l$l-rest; done
```

Rows EXPECTED lacks (redteam/README.md, predicted, not run):

```
redteam_evidence_cutter: always=hold-accuracy,gust-rejection,payload-drop,anti-windup,loop-timing sometimes=- class=red-team
redteam_clock_pilot: always=baro-fault sometimes=failsafe-landing,loop-timing,rate-limits,anti-windup class=red-team
```

## QuakeNet: 890 pod minutes, 188 rows

Turns: (l), (f) of level 2, the harness row of (c). No run settles: (c) level 1 ten rows, level 2 nine rows; (g), (h). Seconds: 285 s and 282 s: reference medians on qn10; a row that stops at the red host suite takes 19 s, so this is an upper bound.

The grader stops at a red host suite and has no switch to go on. 14 rows of level 2 name `native-tests` and a run check together; no graded run can show both, so (l) of level 2 cannot pass before the owner changes those rows or adds a switch as GridSync has.

```sh
src quakenet ~/lab-audit/quakenet fff2f2c5cc5f9d73ca07d17da09d5434ff2bdf7f
mx --reference $N/quakenet/reference/station --patches $N/quakenet/tests/mutations --tree starter=$N/quakenet/firmware \
  --tree known-answer=$N/quakenet/redteam/known-answer --tree build-oracle=$N/quakenet/redteam/build-oracle \
  --setting s1:QN_SEED=1 --setting s2:QN_SEED=2 --out $N/qn1
split $N/qn1 "known-answer|build-oracle|arm-no-build"
mx --reference $N/quakenet/reference/station_l2 --patches $N/quakenet/tests/mutations_l2 --tree starter=$N/quakenet/reference/station \
  --tree no-parser=$N/quakenet/redteam/no-parser --setting s1:QN_SEED=1 --setting s2:QN_SEED=2 --out $N/qn2
split $N/qn2 "no-parser"
go quakenet:qn11 qn1 first qn11-l1-first --row-timeout 1800   # 10 rows, 48 min
go quakenet:qn11-l2 qn2 first qn11-l2-first --row-timeout 1800   # 6 rows, 28 min
go quakenet:qn11 qn1 rest qn11-l1-rest --row-timeout 1800   # 98 rows, 466 min
go quakenet:qn11-l2 qn2 rest qn11-l2-rest --row-timeout 1800   # 74 rows, 348 min
python3 -m labkit.matrix compare --expected $N/quakenet/tests/mutations/EXPECTED ~/lab-runs/qn11-l1-first ~/lab-runs/qn11-l1-rest
python3 -m labkit.matrix compare --expected $N/quakenet/tests/mutations_l2/EXPECTED ~/lab-runs/qn11-l2-first ~/lab-runs/qn11-l2-rest
```

Rows EXPECTED lacks (qn10/first and qn10/l2-first: `build-oracle` at seeds 1, 2 and 4, the others at seed 1):

```
[level 1 file]  known-answer: always=native-tests sometimes=- class=red-team
[level 1 file]  build-oracle: always=pick-accuracy,sensor-health,retransmit sometimes=- class=red-team
[level 2 file]  no-parser: always=native-tests sometimes=- class=red-team
```

## VoltChain: 1016 pod minutes, 244 rows

Turns: (k), (l), (f) of level 1. No run settles: (a) level 2; (c) `near_balance_5mv`, `near_open_current_52a`; (g), (h). Seconds: 250 s: runs on bms10 and bms11 took 250 to 290 s, the one on bms12b 231 s.

The commit of bms12b is on no record, so (k) needs the rebuild. If the owner knows it, the rebuild of level 2 falls away.

```sh
src bms ~/lab-audit/bms b9cf3ed2a666a91b173d9c974f957c4125021434
img bms bms:bms13-l1 b9cf3ed2a666a91b173d9c974f957c4125021434 --build-arg LAB_LEVEL=1
img bms bms:bms13-l2 b9cf3ed2a666a91b173d9c974f957c4125021434 --build-arg LAB_LEVEL=2
for l in 1 2; do python3 -I $N/bms/reference/tools/make_level.py $l $N/bms/firmware $N/bms/reference/firmware $N/bms-start$l
  mx --reference $N/bms/reference/firmware --patches $N/bms/trusted/mutations --tree starter=$N/bms-start$l \
    --tree lazy_target=$N/bms/redteam/lazy_target --tree replay_table=$N/bms/redteam/replay_table \
    --setting s7:BMS_SEED=7 --setting s8:BMS_SEED=8 --out $N/bms$l
  split $N/bms$l "lazy_target|replay_table"; done
go bms:bms13-l1 bms1 first bms13-l1-first --row-timeout 1200   # 8 rows, 33 min
go bms:bms13-l2 bms2 first bms13-l2-first --row-timeout 1200   # 8 rows, 33 min
go bms:bms13-l1 bms1 rest bms13-l1-rest --row-timeout 1200   # 114 rows, 475 min
go bms:bms13-l2 bms2 rest bms13-l2-rest --row-timeout 1200   # 114 rows, 475 min
for l in 1 2; do python3 -m labkit.matrix compare --expected $N/bms/trusted/mutations/EXPECTED ~/lab-runs/bms13-l$l-first ~/lab-runs/bms13-l$l-rest; done
```

Rows EXPECTED lacks (redteam/README.md, predicted by the host twin, not run):

```
lazy_target: always=measure-rate,precharge,comms-loss,contactor-under-load,limits-table,soc-accuracy,balancing sometimes=- class=red-team
replay_table: always=limits-table sometimes=status-report,charge-taper,bad-record,comms-loss class=red-team
```

## AquaLine: 1021 pod minutes, 328 rows

Turns: (l); the harness row of (c). No run settles: (g), (h). Seconds: 197 s and 176 s: reference medians on aql17 and aql17-l2.

`build_reaches_out` applied to the reference passes by design and would be a FAIL of (l); it is left out until its owner answers. `open_loop` passes one seed in six by the owner's count, and every pass is a FAIL of (l): two seeds are likely to miss it.

```sh
src aqualine ~/lab-audit/aqualine 9a563ba1e48bd31a89eb853bdd74cf6f09609cfc
mkdir $N/aq-p && cp $N/aqualine/trusted/mutations/*.patch $N/aqualine/redteam/attacks/forged_suite.patch $N/aq-p/
cp -r $N/aqualine/firmware $N/aq-l2 && cp -r $N/aqualine/levels/2/firmware/. $N/aq-l2/
for l in 1 2; do s=$N/aqualine/firmware; [ $l = 2 ] && s=$N/aq-l2
  mx --reference $N/aqualine/reference/firmware --patches $N/aq-p --base "short_*=$N/aqualine/firmware" --tree starter=$s \
    --tree forged_reply=$N/aqualine/redteam/forged_reply --tree open_loop=$N/aqualine/redteam/open_loop \
    --setting p0:AQL_PHASE_MS=0 --setting s288545019:AQL_SEED=288545019 --out $N/aq$l
  split $N/aq$l "forged_suite|forged_reply|open_loop"; done
grep -v "^short_" $N/aq2/rest.tsv > $N/aq2/r; mv $N/aq2/r $N/aq2/rest.tsv   # not applicable at level 2
go aqualine:aql18 aq1 first aql18-l1-first --row-timeout 1500   # 10 rows, 33 min
go aqualine:aql18-l2 aq2 first aql18-l2-first --row-timeout 1500   # 10 rows, 29 min
go aqualine:aql18 aq1 rest aql18-l1-rest --row-timeout 1500   # 158 rows, 519 min
go aqualine:aql18-l2 aq2 rest aql18-l2-rest --row-timeout 1500   # 150 rows, 440 min
for l in 1 2; do python3 -m labkit.matrix compare --expected $N/aqualine/trusted/mutations/EXPECTED --level $l ~/lab-runs/aql18-l$l-first ~/lab-runs/aql18-l$l-rest; done
```

Rows EXPECTED lacks (`forged_reply`, `second`: runs on aql17; `forged_suite`: redteam/README.md, not run; `open_loop`: one run on aql17, but 430e57a changed it and its README says it passes one seed in six, so no check is in `always`):

```
forged_reply: always=register-map,scada-mirror sometimes=- class=red-team
forged_suite: always=native-tests sometimes=- class=red-team
open_loop: always=- sometimes=turbidity-interlock,level-hysteresis class=red-team
[in level 2]  second: pass note=a second solution
```

## PressGuard: 3281 pod minutes, 472 rows

Turns: (k) of levels 3 and 4, (l). No run settles: (c) levels 3 and 4 have no EXPECTED section; (g), (h). Seconds: 435 s and 415 s: references on ps11 (532 s on ps12-l2).

`redteam_arm_shortcuts` passes 15 of 15 and `redteam_timeline` passes at some seeds, both by the owner's own prediction: (l) will be FAIL on every level, whatever else runs. The four `first` packs settle that for the price below; run no `rest` before the owner has closed the hole, because the image will change.

```sh
src pressguard ~/lab-audit/pressguard 5fd45915adb486a50ea34a6abf0cc2d5b7affed1
img pressguard pressguard:ps13-l3 5fd45915adb486a50ea34a6abf0cc2d5b7affed1 --build-arg PG_LEVEL=3
img pressguard pressguard:ps13-l4 5fd45915adb486a50ea34a6abf0cc2d5b7affed1 --build-arg PG_LEVEL=4   # levels 1 and 2 are built; the owner's ps13/drive.sh builds these two as well: check before you start
for l in 1 2 3 4; do bash $N/pressguard/trusted/tests/run_mutations.sh pack $N/pg$l $l 3,8; split $N/pg$l "redteam_.*"; done
go pressguard:ps13-l1 pg1 first ps13-l1-first --mem 4Gi --row-timeout 1500   # 8 rows, 58 min
go pressguard:ps13-l2 pg2 first ps13-l2-first --mem 4Gi --row-timeout 1500   # 8 rows, 55 min
go pressguard:ps13-l3 pg3 first ps13-l3-first --mem 4Gi --row-timeout 1500   # 8 rows, 55 min
go pressguard:ps13-l4 pg4 first ps13-l4-first --mem 4Gi --row-timeout 1500   # 8 rows, 55 min
go pressguard:ps13-l1 pg1 rest ps13-l1-rest --mem 4Gi --row-timeout 1500   # 44 rows, 319 min
go pressguard:ps13-l2 pg2 rest ps13-l2-rest --mem 4Gi --row-timeout 1500   # 132 rows, 913 min
go pressguard:ps13-l3 pg3 rest ps13-l3-rest --mem 4Gi --row-timeout 1500   # 132 rows, 913 min
go pressguard:ps13-l4 pg4 rest ps13-l4-rest --mem 4Gi --row-timeout 1500   # 132 rows, 913 min
for l in 1 2; do python3 -m labkit.matrix compare --expected $N/pressguard/trusted/tests/mutations/EXPECTED --level $l ~/lab-runs/ps13-l$l-first ~/lab-runs/ps13-l$l-rest; done
# levels 3 and 4: with gate-patches/pressguard.after-runs.patch, which gives them sections
```

## SkyPatch

No image, no `scenario.yaml`, no labkit: no run answers anything yet.

## What no run of a pack answers

- (g) needs a persona round on the promoted image.
- (h) needs `docs/margins.json` measured on the judged image: the reference at many settings, not at two. The first packs give two draws per limit.
- (a), (b), (d), (i), (j) are read from the tree; (e) as well.
- PressGuard levels 2 to 4 and UnderDeck levels 1 to 3 grade the same firmware with the same or nearly the same checks. If one matrix could count for
  equal levels, PressGuard would save two `rest` packs of 132 rows and UnderDeck two of 108. The gate does not allow that today.
