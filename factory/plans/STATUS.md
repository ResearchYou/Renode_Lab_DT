# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2026-12-31 21:27

## Clock

| What | When |
|---|---|
| FEP owner token | valid until **1 Jan 12:17** (`factory/bin/fep-probe.py` prints it); rounds stop starting sessions at 11:15 |
| Workers now | DeepSeek on opencode again (`delegate_task`, `isolation: worktree`), at most six streams with the persona sessions, probe before adding one |
| Daily restart of the FEP engine | 04:00; no launch in hours 03 and 04, a worker ends before 03:00 |

## Running

Long scripts are user units: `systemctl --user list-units 'factory-*'`, started with `factory/bin/keep`.

| Unit or worker | What | Limit |
|---|---|---|
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`), each as soon as it fits beside everything started; `.reserve` is "2800 2", "4200 4" while a persona round runs (memory, CPU, beside what the workers hold already). Running: HALO `hc25` (`1fddf450`, 222 rows, from 19:15), SlideStage `ss09` (`8d88fa7f`, 158 rows, its first full matrix, from 20:28), QuietTick `qt09` (from 21:01). Short ones go first while they fit beside the others. Waiting, in this order: `rep2` (two bare machines, 150 runs an arm: does the number of `RunFor` commands spoil the repetition; `~/lab-runs/rep2/PREDICTION.md`), GaraVoce `gv07`, TideMark `tm14`, TurnKeeper `bn09` (`bf61157c`, 206 rows; when recorded, its entry in `pack-commands.yaml` becomes `tests/pack_rows.py --level {level} --out {out}`, no supplementary list), GhostTag `gt28` (packs `packb`, `6bff4cc4`, 213 rows, about 20 pod hours), UndaVerde `uv20` (`c0f46ef1`, 142 rows), VoltChain `bms17` (`fd08f3f5`, 432 rows, about 36 pod hours), PressGuard `ps23` (`31162ad4`), GridSync `gs09` (`afcb7793`, 182 rows), AquaLine `aql29` (`306d0fda`, 383 rows), PinVault `pv13` (`80a21a57`, 210 rows; margins with `tests/margins.py --runs`, five draws), TideMark `tm14` (`d01bccee`, 176 rows), GaraVoce `gv07` (`2a5f0b5e`, 256 rows), ColdGate `cg18` (`79f42684`, 133 rows of 2 to 5 minutes; margins with `tests/margins.py`), QuietTick `qt09` (`43730f9b`, 206 rows of about 40 s; margins `tests/margins.py --commit --tag`), TimeCage `tc14` (`d67e2b1d`, 252 rows; when recorded, its entry in `pack-commands.yaml` becomes `trusted/tools/pack_rows.py --level {level} --out {out}` with no supplementary list; `docs/margins.json` is still `tc12`) | |
| `factory-carry-qn25`, `factory-carry-vg12` | the judged firmwares of the earlier sessions of QuakeNet (15) and VanGate (33) on the new images, one pod; `~/lab-runs/carry/qn25.log`, `vg12.log`; `carry_round.py report` writes what gate item (g) reads | |
| `pt03` (`w332`) | PartiSafe level 2: version 2 of the plugin keeps a table in the scratch memory (LEDGER, ROADMAP 31 Dec); firmware side and proof first, statement and hints afterwards by a second brief; DeepSeek; `~/lab-wt/partisafe-scn` | 1 Jan 00:30 |
| `mt09` (`w310`, `w321` common, `w323`) | SteadyCut on labkit 1.9.0 (`c1ab8955`), with the untouched starter flown with and without the limit; DeepSeek; `~/lab-wt/steadycut-scn` | 1 Jan 01:30 |
| `factory-rounds` | persona rounds from `~/lab-sessions/logs/rounds-1231b.tsv`, one session at a time (`sessions.max` 1, relay memory); QuakeNet level 2 is done (6 of 6). `factory-round-cl10` adds CargoLog's two lines as soon as the engine answers within 5 s twice; log `chain.log` | 1 Jan 11:15 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w335`; `w331`, UnderDeck's statement and rows for the third flight, is written after `w330` is done), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **Next briefs, written, in this order, one for each worker that comes back (engine within 5 s, 2.3 GB available)**: `w329` UnderDeck on the same kit (tree `~/lab-wt/underdeck-third`, `dev/underdeck-third-flight`) and after it, in the same tree, `w330`, the third flight of level 2. Their sentence about a budget stop follows `w310` as corrected at 14:27. **labkit 1.9.0** is merged (`eaea26e9`), has its base image (`kit1.9.0`) and its first user, UndaVerde (`91e620cf`): the busy limit catches a spinning loop at the first mark; a `k_yield()` loop reaches no mark (1.1 virtual s in 230 s), so a budget stop without any mark and before half of the plan must stay a failure (the kit does that, own graders have to).
   After those two: **`w333`** (`kt20`), labkit 1.10.0 in `~/lab-wt/kit-late` (`dev/kit-late-loops`): a firmware that starts to loop late is told so from the processor time between pace marks, and a red build shows its first error whole. Then **`w334`** (`rl01`), specification and host model of RailLock, the 28th scenario, in `~/lab-wt/raillock-spec` (`dev/raillock-spec`; no cluster needed).
2. **Flights as they end**: `hc25` (then HALO's entry in `pack-commands.yaml`, draft in `~/lab-reports/20261226/pk-halo.md`), `gt28` (compare with `tests/mutations/run_mutations.sh compare`: two EXPECTED files), `ps23` the same. 
   Look for: the sentence about half a plan only where a trusted log has stamps during the run, all 256 KiB filled at a reset, no old copy of the kit in the tree, `end_marker` instead of an own echo.
3. **SlideStage `ss09`** (level 1 clean, level 2 flying; `ss09s` flies the untouched stubs at the second seed): tables of `docs/INSTRUCTOR.md` with `~/lab-scratch/ss_tables.py LEVEL RUNS`, `tests/margins.py --commit --tag RUNS`, registry entry (as CargoLog's; three parts of a pack), gate, surfaces, IDE check, round. The evidence table and both hint files (`slidestage-ss09-l1/-l2.md`) are written.
4. **Rounds**: CargoLog `cl10`, both levels, its first (unit `factory-round-cl10` adds the lines when the engine answers within 5 s; `sessions.max` is 1 because of the relay's memory); then SlideStage. Add lines to `rounds-1231b.tsv` while the queue runs.
5. Sentences for the next images: MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch (last field may be short, the uid), YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
6. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
7. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage; UI details; CPU governor (sudo card); reboot.
