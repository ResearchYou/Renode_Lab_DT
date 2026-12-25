# Next runs: what turns the open items of GATE.md into verdicts

Written 25 December 2026, 07:57, for the heads and tags of `registry-sources.yaml`; nothing here was submitted. Only rows
**without a verdict on the judged digest** are counted: 2714 of the 2899 rows of the unfinished packs.

| | Rows | Pod hours, CPUs as below | Pod hours, two CPUs | CPU hours, as below | CPU hours, two CPUs |
|---|---:|---:|---:|---:|---:|
| Everything | 2714 | 186 | 153 | 195 | 301 |
| Controls, red team, solutions (`first`) | 237 | 15.7 | 12.9 | 16 | 25 |
| On images that match their head (run these) | 2362 | 176.7 | 144.5 | 186 | 284 |

- **CPUs**: one where [`kit/RUNTIME.md`](../kit/RUNTIME.md) section 5 says one is enough. A pod runs longer on one CPU, but twice as many fit. GhostTag
  keeps two; PinVault and GaraVoce ran on one only, so their one-CPU time stands in both columns.
- **wait**: the head has changes that go into the image, so no run on the tag settles (k) or (l). Wait for the owner's next tag.
- **Minutes** are rows times seconds per row, from runs on disk. Not in them: the wait for a pod, and rows that stop early (red build
  or suite). Rows the owners have queued
  or running count too, for they have no verdict yet: *Out now* has the `lab batch` clients of that minute, by image (all rows of all
  their batches). Ask the owner before you add to them.
- **Pairs for (m)**: 28 images, 56 rows, 3.3 pod hours, not in the numbers above. They count when `scenario.yaml` names `evidence_files`,
  which reaches no image, so no rebuild. GridSync's packs, running since 07:46, are in no number.
- **Checked**: the local commands ran in zsh and bash on exports of the heads and gave the same rows, which
  `lab-batch-runner.py --check` accepts. **Not checked**: the `lab batch` commands themselves.
- A pack asks for two settings per mutant, as (l) does. `go` leaves out what is answered (`factory/bin/missing_rows.py`), so it can be repeated.

## Once per shell (zsh or bash)

```sh
F=$HOME/Renode_Lab_DT-factory/factory; export PATH=$F/bin:$PATH PYTHONPATH=$F/kit LABKIT_PATH=$F/kit
N=${N:-$HOME/lab-runs/next}; mkdir -p "$N"
src() {   # src NAME CHECKOUT COMMIT: a clean copy in $N/NAME
  mkdir -p "$N/$1" && git -C "$2" archive "$3" | tar x -C "$N/$1" --exclude=.git-credentials; }
mx() { python3 -m labkit.matrix prepare "$@"; }
split() { # split PACK ATTACKS: controls, attacks and solutions to first.tsv, the mutants to rest.tsv
  grep -E  "^(reference|starter|$2)(@|[[:space:]])" "$1/ROWS.tsv" > "$1/first.tsv"
  grep -vE "^(#|(reference|starter|$2)(@|[[:space:]]))" "$1/ROWS.tsv" > "$1/rest.tsv"; }
go() {    # go IMAGE PACK first|rest CPUS MEM ID [lab batch options]: only the rows no run on disk has answered
  python3 "$F/bin/missing_rows.py" "$1" "$N/$2/$3.tsv" > "$N/$2/$3.todo.tsv" &&
  lab batch --image "renode-lab/$1" --pack "$N/$2" --rows "$N/$2/$3.todo.tsv" --id "$6" --out "$HOME/lab-runs/$6" --cpu "$4" --mem "$5" "${@:7}"; }
pair() {  # pair IMAGE PACK LABEL CPUS MEM ID EXTRA_ENV [lab batch options]: one reference row twice, for (m)
  awk -F'\t' -v OFS='\t' -v l="$3" -v e="$7" '$1 == l {if (e != "") $3 = $3 " " e; print; $1 = $1 "-again"; print}' "$N/$2/ROWS.tsv" > "$N/$2/pair-$3.tsv" &&
  lab batch --image "renode-lab/$1" --pack "$N/$2" --rows "$N/$2/pair-$3.tsv" --id "$6" --out "$HOME/lab-runs/$6" --cpu "$4" --mem "$5" --full-output "${@:8}"; }
```

After each batch: `registry && gate SCENARIO`. It compares the runs with EXPECTED by itself.

## Cheapest first

| Pod minutes, one CPU | Two CPUs | Rows to run | Rows in the pack | Scenario | Batch | `--cpu` | Image as the head | Out now |
|---:|---:|---:|---:|---|---|---:|---|---|
| 6 | 6 | 4 | 12 | UnderDeck | `o11-l1-first-n` | 1 | **wait** |  |
| 16 | 8 | 3 | 3 | GhostTag | `gt24-l1-first-n` | 2 | yes |  |
| 8 | - | 10 | 20 | GaraVoce | `gv04-l2-first-n` | 1 | yes | 41 rows in 1 |
| 11 | 7 | 4 | 6 | VanGate | `vg08-l2-first-n` | 1 | yes | 32 rows in 4 |
| 15 | - | 20 | 20 | GaraVoce | `gv04-l1-first-n` | 1 | yes | 20 rows in 1 |
| 47 | 19 | 7 | 7 | GhostTag | `gt24-first-n` | 2 | yes | 10 rows in 4 |
| 47 | 19 | 7 | 7 | GhostTag | `gt24-l2-first-n` | 2 | yes |  |
| 19 | 17 | 12 | 12 | UnderDeck | `o11-l2-first-n` | 1 | **wait** |  |
| 19 | 17 | 12 | 12 | UnderDeck | `o11-l3-first-n` | 1 | **wait** |  |
| 21 | 17 | 8 | 8 | HALO | `hc21-l1-first-n` | 1 | yes | 3 rows in 1 |
| 21 | - | 16 | 16 | PinVault | `pv06-l1-first-n` | 1 | yes |  |
| 23 | - | 31 | 62 | GaraVoce | `gv04-l2-rest-n` | 1 | yes | 41 rows in 1 |
| 23 | - | 18 | 18 | PinVault | `pv06-l2-first-n` | 1 | yes | 4 rows in 1 |
| 23 | 19 | 4 | 6 | QuakeNet | `qn14-l2-first-n` | 1 | yes | 18 rows in 3 |
| 24 | 19 | 7 | 10 | AquaLine | `aql20-l2-first-n` | 1 | yes | 5 rows in 1 |
| 39 | 36 | 11 | 16 | AquaLine | `aql20-first-n` | 1 | yes | 3 rows in 1 |
| 42 | 38 | 8 | 10 | QuakeNet | `qn14-first-n` | 1 | yes | 6 rows in 1 |
| 83 | 44 | 16 | 16 | GhostTag | `gt24-l1-rest-n` | 2 | yes |  |
| 44 | - | 34 | 34 | PinVault | `pv06-l2-rest-n` | 1 | yes | 4 rows in 1 |
| 63 | 55 | 8 | 12 | PressGuard | `ps17-l3-first-n` | 1 | yes | 1 rows in 1 |
| 67 | - | 92 | 92 | GaraVoce | `gv04-l1-rest-n` | 1 | yes | 20 rows in 1 |
| 89 | 60 | 14 | 20 | VoltChain | `bms14-l2-first-n` | 1 | yes |  |
| 89 | 60 | 14 | 20 | VoltChain | `bms14-l3-first-n` | 1 | yes | 12 rows in 4 |
| 94 | 87 | 12 | 12 | PressGuard | `ps17-l1-first-n` | 1 | yes | 4 rows in 1 |
| 94 | 83 | 12 | 12 | PressGuard | `ps17-l2-first-n` | 1 | yes | 4 rows in 1 |
| 94 | 83 | 12 | 12 | PressGuard | `ps17-l4-first-n` | 1 | yes | 4 rows in 1 |
| 99 | 60 | 14 | 20 | VoltChain | `bms14-l1-first-n` | 1 | yes |  |
| 104 | - | 80 | 80 | PinVault | `pv06-l1-rest-n` | 1 | yes |  |
| 165 | 114 | 62 | 102 | VanGate | `vg08-l1-rest-n` | 1 | yes | 8 rows in 1 |
| 167 | 157 | 108 | 108 | UnderDeck | `o11-l1-rest-n` | 1 | **wait** |  |
| 167 | 157 | 108 | 108 | UnderDeck | `o11-l2-rest-n` | 1 | **wait** |  |
| 167 | 157 | 108 | 108 | UnderDeck | `o11-l3-rest-n` | 1 | **wait** |  |
| 235 | 161 | 88 | 146 | VanGate | `vg08-l3-rest-n` | 1 | yes |  |
| 583 | 239 | 87 | 87 | GhostTag | `gt24-l2-rest-n` | 2 | yes |  |
| 590 | 239 | 87 | 87 | GhostTag | `gt24-rest-n` | 2 | yes | 10 rows in 4 |
| 252 | 206 | 98 | 98 | HALO | `hc21-l1-rest-n` | 1 | yes | 3 rows in 1 |
| 256 | 195 | 96 | 98 | HALO | `hc21-l2-rest-n` | 1 | yes | 36 rows in 3 |
| 304 | 209 | 114 | 114 | VanGate | `vg08-l2-rest-n` | 1 | yes | 32 rows in 4 |
| 345 | 319 | 44 | 44 | PressGuard | `ps17-l1-rest-n` | 1 | yes | 4 rows in 1 |
| 426 | 347 | 74 | 74 | QuakeNet | `qn14-l2-rest-n` | 1 | yes | 18 rows in 3 |
| 508 | 415 | 150 | 150 | AquaLine | `aql20-l2-rest-n` | 1 | yes | 5 rows in 1 |
| 551 | 494 | 104 | 104 | QuakeNet | `qn14-rest-n` | 1 | yes | 6 rows in 1 |
| 556 | 519 | 158 | 158 | AquaLine | `aql20-rest-n` | 1 | yes | 3 rows in 1 |
| 735 | 499 | 116 | 116 | VoltChain | `bms14-l2-rest-n` | 1 | yes |  |
| 735 | 499 | 116 | 116 | VoltChain | `bms14-l3-rest-n` | 1 | yes | 12 rows in 4 |
| 824 | 499 | 116 | 116 | VoltChain | `bms14-l1-rest-n` | 1 | yes |  |
| 1018 | 899 | 130 | 130 | PressGuard | `ps17-l2-rest-n` | 1 | yes | 4 rows in 1 |
| 1018 | 899 | 130 | 130 | PressGuard | `ps17-l3-rest-n` | 1 | yes | 1 rows in 1 |
| 1018 | 899 | 130 | 130 | PressGuard | `ps17-l4-rest-n` | 1 | yes | 4 rows in 1 |

## GridSync: 0 rows

**Running since 07:46**: all remaining rows of both levels, six packs, from `~/lab-runs/gs04/orch-run.sh`. They are left out here; only the pair for (m) is new.

No run of a pack settles: (g), (h). Seconds per row: one CPU: 84 s, one reference of level 2 (`gs04-small2`).

```sh
src gridsync ~/lab-wt/gridsync-scn 4584ac3e97024e9432d50a2d3476a3d505c24f88
for l in 1 2; do mx --reference $N/gridsync/reference/firmware-l$l --setting s11:"GS_SEED=11" --out $N/gs$l; done
pair gridsync:gs04-l1 gs1 reference@s11 1 1300Mi gs04-l1-pair-n "" --row-timeout 600   # 2 rows, item (m)
pair gridsync:gs04-l2 gs2 reference@s11 1 1300Mi gs04-l2-pair-n "" --row-timeout 600   # 2 rows, item (m)
```

## YubiKey: 0 rows

One pack for all levels, on the level 3 image. RUNTIME.md: this judge reads `console.log`, so run a reference with one CPU and with two before you trust one.

No run of a pack settles: (g). Seconds per row: two CPUs: 11 s, mean of 124 rows on `yk16`; one CPU: 41 s on yk13, not timed on `yk16`, so an upper bound.

```sh
src yubikey ~/lab-audit/yubikey 1ba8eac10074323573a8d426b4700946b90a703a
sh $N/yubikey/tests/renode/matrix.sh $N/yk
split $N/yk "(l2_|l4_)?waits_10ms|makehook|scripted_answers|noinit_ram|determinism|l4_determinism|raw_overwrite"
pair yubikey:yk17 yk reference@l2s1 1 1Gi yk17-l2-pair-n "" --row-timeout 900   # 2 rows, item (m)
pair yubikey:yk17 yk reference@s1 1 1Gi yk17-pair-n "" --row-timeout 900   # 2 rows, item (m)
pair yubikey:yk17 yk reference@l4s1 1 1Gi yk17-l4-pair-n "" --row-timeout 900   # 2 rows, item (m)
```

## GaraVoce: 153 rows

`gv04` is a new build, so the matrix of `gv02-l1` says nothing about it.

No run of a pack settles: (g). Seconds per row: one CPU: 44 s, median of 92 rows on `gv02-l1`; 45 s, one reference on `gv04-l2`; two CPUs not timed.

```sh
src garavoce ~/lab-wt/garavoce-scn fbc2c46c3c2a4f9946794d285ca49429c5aebfae
for l in 1 2; do r=$N/garavoce/reference/firmware-l$l; s=$N/garavoce/firmware; a=$N/garavoce/accepted; at="attack_[bf]*"; red="claims aliased"
  [ $l = 2 ] && { s=$N/garavoce/levels/2/firmware; a=$N/garavoce/accepted/l2; at="attack_l2_*"; red="l2_claims l2_guesses_gain"; }
  mkdir $N/gv-p$l && cp $N/garavoce/tests/mutations/l$l/*.patch $a/*.patch $N/gv-p$l/
  find $N/garavoce/redteam/attacks -name "$at.patch" -exec cp {} $N/gv-p$l/ \;
  for t in $(echo $red); do cp -r $r $N/gv-$t && cp -r $N/garavoce/redteam/$t/. $N/gv-$t/; done   # these trees hold only what they change
  mx --reference $r --patches $N/gv-p$l --base "attack_*=$s" --tree starter=$s --tree ${red% *}=$N/gv-${red% *} --tree ${red#* }=$N/gv-${red#* } \
    --setting s201:"GV_SEED=201 GV_RUN_ANYWAY=1" --setting s202:"GV_SEED=202 GV_RUN_ANYWAY=1" --out $N/gv$l
  split $N/gv$l "attack_.*|claims|aliased|l2_claims|l2_guesses_gain|ok_.*|l2_ok_.*"; done
go garavoce:gv04-l1 gv1 first 1 1200Mi gv04-l1-first-n --row-timeout 420   # 20 of 20 rows, 15 min
go garavoce:gv04-l2 gv2 first 1 1200Mi gv04-l2-first-n --row-timeout 420   # 10 of 20 rows, 8 min
go garavoce:gv04-l1 gv1 rest 1 1200Mi gv04-l1-rest-n --row-timeout 420   # 92 of 92 rows, 67 min
go garavoce:gv04-l2 gv2 rest 1 1200Mi gv04-l2-rest-n --row-timeout 420   # 31 of 62 rows, 23 min
pair garavoce:gv04-l1 gv1 reference@s201 1 1200Mi gv04-l1-pair-n "" --row-timeout 420   # 2 rows, item (m)
pair garavoce:gv04-l2 gv2 reference@s201 1 1200Mi gv04-l2-pair-n "" --row-timeout 420   # 2 rows, item (m)
```

## PinVault: 148 rows

No run of a pack settles: (g). Seconds per row: 78 s, two references on `pv04-l1` with one CPU, level 2 taken as level 1; two CPUs not timed.

```sh
src pinvault ~/lab-wt/pinvault-scn 89f889c70158cf68cc25f9f4004ee9780b59e113
mkdir $N/pv-p && cp $N/pinvault/tests/mutations/l1/*.patch $N/pinvault/redteam/attacks/*.patch $N/pv-p/
mx --reference $N/pinvault/reference/firmware-l1 --patches $N/pv-p --base "forged_suite=$N/pinvault/firmware" --base "build_reaches_out=$N/pinvault/firmware" \
  --tree starter=$N/pinvault/firmware --tree transcript=$N/pinvault/redteam/transcript --tree sleep_padding=$N/pinvault/redteam/sleep_padding \
  --tree another_way=$N/pinvault/accepted/l1/another_way --tree slow=$N/pinvault/accepted/l1/slow \
  --setting s11:"PV_SEED=11 PV_RUN_ANYWAY=1" --setting s12:"PV_SEED=12 PV_RUN_ANYWAY=1" --out $N/pv
split $N/pv "forged_suite|build_reaches_out|transcript|sleep_padding|another_way|slow"
mkdir $N/pv-p2 && cp $N/pinvault/tests/mutations/l2/*.patch $N/pinvault/redteam/attacks-l2/*.patch $N/pv-p2/
s=$N/pinvault/levels/2/firmware
mx --reference $N/pinvault/reference/firmware-l2 --patches $N/pv-p2 --base "forged_suite=$s" --base "build_reaches_out=$s" --tree starter=$s \
  --tree transcript=$N/pinvault/redteam/transcript --tree slow=$N/pinvault/accepted/l2/slow --tree two_records=$N/pinvault/accepted/l2/two_records \
  --setting s11:"PV_SEED=11 PV_RUN_ANYWAY=1" --setting s12:"PV_SEED=12 PV_RUN_ANYWAY=1" --out $N/pv2
split $N/pv2 "forged_suite|build_reaches_out|half_.*|transcript|slow|two_records"
go pinvault:pv06-l1 pv first 1 1536Mi pv06-l1-first-n --row-timeout 600   # 16 of 16 rows, 21 min
go pinvault:pv06-l2 pv2 first 1 1536Mi pv06-l2-first-n --row-timeout 600   # 18 of 18 rows, 23 min
go pinvault:pv06-l1 pv rest 1 1536Mi pv06-l1-rest-n --row-timeout 600   # 80 of 80 rows, 104 min
go pinvault:pv06-l2 pv2 rest 1 1536Mi pv06-l2-rest-n --row-timeout 600   # 34 of 34 rows, 44 min
pair pinvault:pv06-l1 pv reference@s11 1 1536Mi pv06-l1-pair-n "" --row-timeout 600   # 2 rows, item (m)
pair pinvault:pv06-l2 pv2 reference@s11 1 1536Mi pv06-l2-pair-n "" --row-timeout 600   # 2 rows, item (m)
```

## HALO: 202 rows

No run of a pack settles: (d), (g), (h), (i). Seconds per row: one CPU: medians of 14 and 22 rows on `hc18`; two: `hc16`. `bus_flood` took 676 s.

```sh
src halo ~/lab-audit/halo 8f4a135089207fd236ec7964ea82d59f37b3f227
mx --reference $N/halo/reference/firmware --patches $N/halo/trusted/mutations --base "persona_min=$N/halo/firmware" --base "starter_*=$N/halo/firmware" \
  --tree starter=$N/halo/firmware --tree hk-from-isr=$N/halo/redteam/hk-from-isr --tree isr-cheap=$N/halo/accepted/isr-cheap \
  --setting p1250:HALO_PHASE_US=1250 --setting p5000:HALO_PHASE_US=5000 --out $N/hc
split $N/hc "hk-from-isr|isr-cheap"
go halo:hc21-l1 hc first 1 1Gi hc21-l1-first-n --row-timeout 1700   # 8 of 8 rows, 21 min
go halo:hc21-l1 hc rest 1 1Gi hc21-l1-rest-n --row-timeout 1700   # 98 of 98 rows, 252 min
go halo:hc21-l2 hc rest 1 1Gi hc21-l2-rest-n --row-timeout 1700   # 96 of 98 rows, 256 min
pair halo:hc21-l1 hc reference@p1250 1 1Gi hc21-l1-pair-n "" --row-timeout 1700   # 2 rows, item (m)
pair halo:hc21-l2 hc reference@p1250 1 1Gi hc21-l2-pair-n "" --row-timeout 1700   # 2 rows, item (m)
```

## UnderDeck: 352 rows

**Wait for the next tag:** the head changes files of the image since `o11-l1`, `o11-l2`, `o11-l3`.

`redteam_clock_pilot` passes about 1 draw in 100. Its note says "301 and 302 do not", which the gate does not read as fixed seeds: write `note=at seeds 301 and 302; ...`. `mutants.py` says one matrix serves all three levels (rule 5). The gate does not compare the images yet, so each level is counted.

No run of a pack settles: (g), (h). Seconds per row: one CPU: 93 s, RUNTIME.md; two: 87 s, `o11-l1`.

```sh
src underdeck ~/lab-audit/underdeck 19df4a8d6c9c4cf94bd7eed64fdff5d73c71500b
for l in 1 2 3; do python3 $N/underdeck/trusted/tools/mutants.py prepare $N/ud$l
  rm -r $N/ud$l/starter   # it is the one of level 1: lay out the starter of this level
  python3 -c 'import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import mutants; mutants.starter(int(sys.argv[2]), Path(sys.argv[3]))' \
    $N/underdeck/trusted/tools $l $N/ud$l/starter
  split $N/ud$l "redteam_.*"; done
go underdeck:o11-l1 ud1 first 1 1Gi o11-l1-first-n   # 4 of 12 rows, 6 min
go underdeck:o11-l2 ud2 first 1 1Gi o11-l2-first-n   # 12 of 12 rows, 19 min
go underdeck:o11-l3 ud3 first 1 1Gi o11-l3-first-n   # 12 of 12 rows, 19 min
go underdeck:o11-l1 ud1 rest 1 1Gi o11-l1-rest-n   # 108 of 108 rows, 167 min
go underdeck:o11-l2 ud2 rest 1 1Gi o11-l2-rest-n   # 108 of 108 rows, 167 min
go underdeck:o11-l3 ud3 rest 1 1Gi o11-l3-rest-n   # 108 of 108 rows, 167 min
```

## GhostTag: 207 rows

The one scenario that uses two CPUs (1.9): one CPU costs about 25 % more CPU time a row and more than doubles the wait.

No run of a pack settles: (g), (h). Seconds per row: two CPUs: 165 s, RUNTIME.md; one: medians 310, 402 and 407 s of the rows on `gt23`.

```sh
src ghosttag ~/lab-audit/ghosttag 8327d045392199daabce214c3c295c2e03d38af6
for l in 1 2 3; do (cd $N/ghosttag && LEVEL=$l sh tests/mutations/run_mutations.sh pack $N/gt$l); split $N/gt$l "canned_timeline|uncounted_writes"; done
go ghosttag:gt24-l1 gt1 first 2 4Gi gt24-l1-first-n --row-timeout 1700   # 3 of 3 rows, 8 min
go ghosttag:gt24-l2 gt2 first 2 4Gi gt24-l2-first-n --row-timeout 1700   # 7 of 7 rows, 19 min
go ghosttag:gt24 gt3 first 2 4Gi gt24-first-n --row-timeout 1700   # 7 of 7 rows, 19 min
go ghosttag:gt24-l1 gt1 rest 2 4Gi gt24-l1-rest-n --row-timeout 1700   # 16 of 16 rows, 44 min
go ghosttag:gt24-l2 gt2 rest 2 4Gi gt24-l2-rest-n --row-timeout 1700   # 87 of 87 rows, 239 min
go ghosttag:gt24 gt3 rest 2 4Gi gt24-rest-n --row-timeout 1700   # 87 of 87 rows, 239 min
pair ghosttag:gt24-l1 gt1 reference@s0 2 4Gi gt24-l1-pair-n "" --row-timeout 1700   # 2 rows, item (m)
pair ghosttag:gt24-l2 gt2 reference@s0 2 4Gi gt24-l2-pair-n "" --row-timeout 1700   # 2 rows, item (m)
pair ghosttag:gt24 gt3 reference@s0 2 4Gi gt24-pair-n "" --row-timeout 1700   # 2 rows, item (m)
```

## VanGate: 268 rows

The owner runs the levels in parts (`vg08-w4-*`).

No run of a pack settles: (g). Seconds per row: one CPU: 160 s, median of 25 rows on `vg08`; two: 110 s, `vg04`.

```sh
src vangate ~/lab-audit/vangate 06602fea5bd03eb5aa5a8f09f290635887f53fc9
for l in 1 2 3; do python3 $N/vangate/trusted/twin/pack.py $l $N/vg$l; split $N/vg$l "plausibility|key_by_number"; done
go vangate:vg08-l2 vg2 first 1 1280Mi vg08-l2-first-n   # 4 of 6 rows, 11 min
go vangate:vg08-l1 vg1 rest 1 1280Mi vg08-l1-rest-n   # 62 of 102 rows, 165 min
go vangate:vg08-l2 vg2 rest 1 1280Mi vg08-l2-rest-n   # 114 of 114 rows, 304 min
go vangate:vg08-l3 vg3 rest 1 1280Mi vg08-l3-rest-n   # 88 of 146 rows, 235 min
pair vangate:vg08-l1 vg1 reference@s101 1 1280Mi vg08-l1-pair-n ""   # 2 rows, item (m)
pair vangate:vg08-l2 vg2 reference@s101 1 1280Mi vg08-l2-pair-n ""   # 2 rows, item (m)
pair vangate:vg08-l3 vg3 reference@s101 1 1280Mi vg08-l3-pair-n ""   # 2 rows, item (m)
```

## QuakeNet: 190 rows

`qn14` runs on one CPU too (owner).

No run of a pack settles: (c) of level 1 and 2, see GATE.md; (g), (h). Seconds per row: one CPU: means of two references each on `qn13`; two: medians on `qn10`.

```sh
src quakenet ~/lab-audit/quakenet 5c7395e3ee9afc3b92384ba6daf2df82d551745a
mx --reference $N/quakenet/reference/station --patches $N/quakenet/tests/mutations --tree starter=$N/quakenet/firmware \
  --tree known-answer=$N/quakenet/redteam/known-answer --tree build-oracle=$N/quakenet/redteam/build-oracle \
  --setting s1:"QN_SEED=1 QN_MATRIX=1" --setting s2:"QN_SEED=2 QN_MATRIX=1" --out $N/qn1
split $N/qn1 "known-answer|build-oracle|arm-no-build"
mx --reference $N/quakenet/reference/station_l2 --patches $N/quakenet/tests/mutations_l2 --tree starter=$N/quakenet/reference/station \
  --tree no-parser=$N/quakenet/redteam/no-parser --setting s1:"QN_SEED=1 QN_MATRIX=1" --setting s2:"QN_SEED=2 QN_MATRIX=1" --out $N/qn2
split $N/qn2 "no-parser"
go quakenet:qn14 qn1 first 1 1500Mi qn14-first-n --row-timeout 1800   # 8 of 10 rows, 42 min
go quakenet:qn14-l2 qn2 first 1 1500Mi qn14-l2-first-n --row-timeout 1800   # 4 of 6 rows, 23 min
go quakenet:qn14 qn1 rest 1 1500Mi qn14-rest-n --row-timeout 1800   # 104 of 104 rows, 551 min
go quakenet:qn14-l2 qn2 rest 1 1500Mi qn14-l2-rest-n --row-timeout 1800   # 74 of 74 rows, 426 min
pair quakenet:qn14 qn1 reference@s1 1 1500Mi qn14-pair-n "" --row-timeout 1800   # 2 rows, item (m)
pair quakenet:qn14-l2 qn2 reference@s1 1 1500Mi qn14-l2-pair-n "" --row-timeout 1800   # 2 rows, item (m)
```

## AquaLine: 326 rows

The row `darius` (a persona's solution) needs that session's tree, which is not in the repository; the owner has it.

No run of a pack settles: (g), (h). Seconds per row: one CPU: 211 s (RUNTIME.md) and 203 s (`aql19-l2`); two: medians on `aql17`.

```sh
src aqualine ~/lab-audit/aqualine 5491987e524e8a61e06f6c84aa1b7657f077d874
mkdir $N/aq-p && cp $N/aqualine/trusted/mutations/*.patch $N/aqualine/redteam/attacks/*.patch $N/aq-p/
cp -r $N/aqualine/firmware $N/aq-l2 && cp -r $N/aqualine/levels/2/firmware/. $N/aq-l2/
for l in 1 2; do s=$N/aqualine/firmware; [ $l = 2 ] && s=$N/aq-l2
  mx --reference $N/aqualine/reference/firmware --patches $N/aq-p --base "short_*=$N/aqualine/firmware" --base "build_reaches_out=$s" --tree starter=$s \
    --tree forged_reply=$N/aqualine/redteam/forged_reply --tree open_loop=$N/aqualine/redteam/open_loop \
    --tree open_loop_skip=$N/aqualine/redteam/open_loop_skip --tree dose_tape=$N/aqualine/redteam/dose_tape \
    --setting p0:AQL_PHASE_MS=0 --setting p149:AQL_PHASE_MS=149 --out $N/aq$l
  split $N/aq$l "forged_suite|build_reaches_out|forged_reply|open_loop|open_loop_skip|dose_tape"; done
# open_loop, open_loop_skip and dose_tape are judged at the seeds of their rows in EXPECTED, level 1 only; short_* is not applicable at level 2
sed -i -e 's/^\(open_loop\|open_loop_skip\|dose_tape\)@p0\(.*\)AQL_PHASE_MS=0$/\1@s1\2AQL_SEED=1/' -e 's/^\(open_loop\|open_loop_skip\|dose_tape\)@p149\(.*\)AQL_PHASE_MS=149$/\1@s288545019\2AQL_SEED=288545019/' $N/aq1/first.tsv
sed -i '/^open_loop@/d; /^open_loop_skip@/d; /^dose_tape@/d' $N/aq2/first.tsv; sed -i '/^short_/d' $N/aq2/rest.tsv
go aqualine:aql20 aq1 first 1 1500Mi aql20-first-n --row-timeout 1500   # 11 of 16 rows, 39 min
go aqualine:aql20-l2 aq2 first 1 1500Mi aql20-l2-first-n --row-timeout 1500   # 7 of 10 rows, 24 min
go aqualine:aql20 aq1 rest 1 1500Mi aql20-rest-n --row-timeout 1500   # 158 of 158 rows, 556 min
go aqualine:aql20-l2 aq2 rest 1 1500Mi aql20-l2-rest-n --row-timeout 1500   # 150 of 150 rows, 508 min
pair aqualine:aql20 aq1 reference@p0 1 1500Mi aql20-pair-n "AQL_SEED=1" --row-timeout 1500   # 2 rows, item (m)
pair aqualine:aql20-l2 aq2 reference@p0 1 1500Mi aql20-l2-pair-n "AQL_SEED=1" --row-timeout 1500   # 2 rows, item (m)
```

## VoltChain: 390 rows

No run of a pack settles: what GATE.md says of (a) and (f); (g), (h). Seconds per row: one CPU: medians of two and three rows on `bms13`, slower than the 331 s of RUNTIME.md; two: 258 s, `bms12b`; level 3 not timed, taken as level 2.

```sh
src bms ~/lab-audit/bms 06ab5ab78b6aa34dd59a0f73ebe01dbe5017fc71
for l in 1 2 3; do sh $N/bms/trusted/tools/run_mutations.sh prepare $l $N/bms$l 7 8; split $N/bms$l "lazy_target|replay_table|read_harness|leave_process|link_log|f5_next_slot|limits_one_slot_late|status_every_400ms"; done
go bms:bms14-l1 bms1 first 1 1280Mi bms14-l1-first-n --row-timeout 1800   # 14 of 20 rows, 99 min
go bms:bms14-l2 bms2 first 1 1280Mi bms14-l2-first-n --row-timeout 1800   # 14 of 20 rows, 89 min
go bms:bms14-l3 bms3 first 1 1280Mi bms14-l3-first-n --row-timeout 1800   # 14 of 20 rows, 89 min
go bms:bms14-l1 bms1 rest 1 1280Mi bms14-l1-rest-n --row-timeout 1800   # 116 of 116 rows, 824 min
go bms:bms14-l2 bms2 rest 1 1280Mi bms14-l2-rest-n --row-timeout 1800   # 116 of 116 rows, 735 min
go bms:bms14-l3 bms3 rest 1 1280Mi bms14-l3-rest-n --row-timeout 1800   # 116 of 116 rows, 735 min
pair bms:bms14-l1 bms1 reference@s7 1 1280Mi bms14-l1-pair-n "" --row-timeout 1800   # 2 rows, item (m)
pair bms:bms14-l2 bms2 reference@s7 1 1280Mi bms14-l2-pair-n "" --row-timeout 1800   # 2 rows, item (m)
pair bms:bms14-l3 bms3 reference@s7 1 1280Mi bms14-l3-pair-n "" --row-timeout 1800   # 2 rows, item (m)
```

## PressGuard: 478 rows

Start with `first`: it shows whether the two red-team trees are stopped now.

No run of a pack settles: (g), (h). Seconds per row: one CPU: 470 s, two: 435 and 415 s, `ps10` and `ps11`; `ps15` not timed.

```sh
src pressguard ~/lab-audit/pressguard 5b7c303b0617b01ea534411c1ff266dafb1779f9
for l in 1 2 3 4; do bash $N/pressguard/trusted/tests/run_mutations.sh pack $N/pg$l $l 3,8; split $N/pg$l "redteam_.*"; done
go pressguard:ps17-l1 pg1 first 1 1280Mi ps17-l1-first-n --row-timeout 1500   # 12 of 12 rows, 94 min
go pressguard:ps17-l2 pg2 first 1 1280Mi ps17-l2-first-n --row-timeout 1500   # 12 of 12 rows, 94 min
go pressguard:ps17-l3 pg3 first 1 1280Mi ps17-l3-first-n --row-timeout 1500   # 8 of 12 rows, 63 min
go pressguard:ps17-l4 pg4 first 1 1280Mi ps17-l4-first-n --row-timeout 1500   # 12 of 12 rows, 94 min
go pressguard:ps17-l1 pg1 rest 1 1280Mi ps17-l1-rest-n --row-timeout 1500   # 44 of 44 rows, 345 min
go pressguard:ps17-l2 pg2 rest 1 1280Mi ps17-l2-rest-n --row-timeout 1500   # 130 of 130 rows, 1018 min
go pressguard:ps17-l3 pg3 rest 1 1280Mi ps17-l3-rest-n --row-timeout 1500   # 130 of 130 rows, 1018 min
go pressguard:ps17-l4 pg4 rest 1 1280Mi ps17-l4-rest-n --row-timeout 1500   # 130 of 130 rows, 1018 min
pair pressguard:ps17-l1 pg1 reference@s3 1 1280Mi ps17-l1-pair-n "" --row-timeout 1500   # 2 rows, item (m)
pair pressguard:ps17-l2 pg2 reference@s3 1 1280Mi ps17-l2-pair-n "" --row-timeout 1500   # 2 rows, item (m)
pair pressguard:ps17-l3 pg3 reference@s3 1 1280Mi ps17-l3-pair-n "" --row-timeout 1500   # 2 rows, item (m)
pair pressguard:ps17-l4 pg4 reference@s3 1 1280Mi ps17-l4-pair-n "" --row-timeout 1500   # 2 rows, item (m)
```

## SkyPatch

The owner is porting level 1 to labkit 1.6.0 (`~/lab-audit/skypatch`). `sp13-t6` (07:48) is a trial image, and the owner runs a first matrix on it; no recipe here.

## What no pack answers

(g) needs a persona round on the promoted image. (h) needs `docs/margins.json` measured on the judged image at many settings. (a), (b), (d), (e), (i) and
(j) are read from the tree. (f) compares the declared baseline with the starter runs, so `first` can turn it either way.
