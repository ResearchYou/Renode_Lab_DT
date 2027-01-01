# Orchestrator status

What a check-in needs, and nothing else. **Rewritten at every check-in** (every 2 hours, T3 scheduled task
"Thesis factory check-in"), kept under 120 lines. What happened and why goes to `../results/LEDGER.md`,
scenario plans to `ROADMAP.md`, images of record to `../results/REGISTRY.md`, the gate to `../results/GATE.md`.
The log this file had grown into by 30 December is `archive/STATUS-202612.md`.

Last update: 2027-01-01 05:16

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
| `factory-flights` | matrices in the order of `~/lab-runs/flights.tsv` (`factory/bin/flight-queue`), each as soon as it fits beside everything started; `.reserve` is "2800 2", "4200 4" while a persona round runs (memory, CPU, beside what the workers hold already). Running: GhostTag `gt28` (packs `packb`, `6bff4cc4`, 213 rows, about 20 pod hours, from 00:47; level 1 flown) and VoltChain `bms17` (`fd08f3f5`, 432 rows, about 36 pod hours, from 03:35). UndaVerde `uv20` (`c0f46ef1`) is clean and waits for the 18 other seeds of its margins. Waiting, in this order: UndaVerde `uv20s` (those seeds), PressGuard `ps23` (`31162ad4`), GridSync `gs09` (`afcb7793`, 182 rows), AquaLine `aql29` (`306d0fda`, 383 rows), PinVault `pv13` (`80a21a57`, 210 rows; margins with `tests/margins.py --runs`, five draws), ColdGate `cg18` (`79f42684`, 133 rows of 2 to 5 minutes; margins with `tests/margins.py`), TimeCage `tc14` (`d67e2b1d`, 252 rows; when recorded, its entry in `pack-commands.yaml` becomes `trusted/tools/pack_rows.py --level {level} --out {out}`; `docs/margins.json` is still `tc12`), SteadyCut `mt10` (`12d14077`, 162 rows, one pack for everything: `tests/pack_rows.py --level {level} --part record --out {out}`, margins `tests/margins.py OUT COMMIT mt10`; when recorded, its supplementary packs leave `pack-commands.yaml`) | |
| `ud19`, `kt20`, `rl01`, `sk23` | DeepSeek workers since 04:45 on briefs `w329` (UnderDeck on labkit 1.9.0), `w333` (labkit 1.10.0), `w334` (RailLock, specification and host model), `w336` (SkyPatch on labkit 1.9.0). When `ud19` is accepted, `w330` goes out in the same tree | 09:30, 10:30, 10:30, 10:00 |
| `factory-rounds` | persona rounds from `~/lab-sessions/logs/rounds-1231b.tsv`: CargoLog `cl10` is done (12 of 12 passed), SlideStage `ss09` runs (level 1: five of six done, all at the first run; level 2: two of six done), then PartiSafe `pt05` (level 2 with hints `partisafe-pt04-l2.md`, then level 1), TideMark `tm15` level 2 (R8 was reworded), TurnKeeper `bn10` level 1 (R4 was reworded). Two sessions at most (`sessions.max`), and none with less than 1,700 MiB available (`mem.min`); unit `hold-sessions` keeps `sessions.max` at 0 until 04:50 (restart of the engine); log `chain.log`. | 1 Jan 11:15 |

Briefs `~/lab-reports/20261226/briefs/` (next number `w338`; `w337`, SlideStage's check `idle`, goes out when a worker is back, best after `kt20`; `w336` is SkyPatch on labkit 1.9.0, for after the repeats; `w331`, UnderDeck's statement and rows for the third flight, is written after `w330` is done), reports `~/lab-reports/20261226/<id>.md`.
Relay memory: a persona session costs 0.45 GB, a delegate about 0.2 GB; keep 2.5 GB available. One pytest at a time, no builds here. **No search
over a transcript or any file above 50 MB** (LEDGER 05:42). The cluster's limit is the namespace's memory (22 GiB): eight flight pods, four
persona runs and one worker pod fill it.

## Next, in this order

1. **Next briefs, written, in this order, one for each worker that comes back (engine within 5 s, 2.3 GB available)**: `w329` UnderDeck on the same kit (tree `~/lab-wt/underdeck-third`, `dev/underdeck-third-flight`) and after it, in the same tree, `w330`, the third flight of level 2. Their sentence about a budget stop follows `w310` as corrected at 14:27. **labkit 1.9.0** is merged (`eaea26e9`), has its base image (`kit1.9.0`) and its first user, UndaVerde (`91e620cf`): the busy limit catches a spinning loop at the first mark; a `k_yield()` loop reaches no mark (1.1 virtual s in 230 s), so a budget stop without any mark and before half of the plan must stay a failure (the kit does that, own graders have to).
   After those two: **`w333`** (`kt20`, step 2b sharpened at 23:54), labkit 1.10.0 in `~/lab-wt/kit-late` (`dev/kit-late-loops`): a firmware that starts to loop late is told so from the processor time between pace marks, a firmware that was awake and used the budget has failed however far it came (TideMark has this by hand), and a red build shows its first error whole. Then **`w334`** (`rl01`), specification and host model of RailLock, the 28th scenario, in `~/lab-wt/raillock-spec` (`dev/raillock-spec`; no cluster needed).
2. **Flights as they end**: `gt28` (compare with `tests/mutations/run_mutations.sh compare`: two EXPECTED files), `ps23` the same.
   Look for: the sentence about half a plan only where a trusted log has stamps during the run, all 256 KiB filled at a reset, no old copy of the kit in the tree, `end_marker` instead of an own echo.
3. Of record since 1 January: TideMark `tm15`, PartiSafe `pt05`, GaraVoce `gv08`, TurnKeeper `bn10`, all on labkit 1.9.0. GaraVoce's rounds (24 of 24) and TideMark's level 1 (7 of 7) and TurnKeeper's level 2 (23 of 23) count;
   TideMark's level 2, TurnKeeper's level 1 and both levels of PartiSafe need new rounds (in the list). Open is (g) only, for these three. CargoLog passes every item (round done; wishes in its `docs/NEXT-TAG.md`); SlideStage passes with half of its sessions, and its level 1 is looked at again when all six are in (three of three at the first run).
   SkyPatch repeats to the byte (`d3dcc9d0`, report `sk22.md`): next `w336`, labkit 1.9.0 on the same branch, then its matrix `sp22`.
4. **Rounds**: they run by themselves, see `factory-rounds`. Add lines to `rounds-1231b.tsv` while the queue runs.
5. Sentences for the next images: MedPanel's glossary defines "gross edge" and "settle", which the firmware never needs; MeterLink's are in its branch (last field may be short, the uid), YubiKey's (`0f715005`; still open: quieter console lines after a cut) and StackWatch's (`f167196e`) too.
6. Session length of the next rounds: about three times the slowest pass of the last one (PinVault level 1 150 min, HALO
   120, YubiKey level 3 120, MeterLink level 1 150).
7. After every round: `replay_rejected.py` (the chain runs it) before its numbers are used. Older items: `ROADMAP.md`, "Backlog" lines.

## Waiting for the owner (work goes on without these)

- Relay: 2.1 GB of memory in the FreeBSD VM `fbsd144`, about 3.5 GB of other projects' files in `/tmp`, root disk 96 % full.
- Credential rotation, then PR #3; which "global changes" go into the scenario branches (UI PR #4, PR #3, the kit).
- Numbers or logs of the GhostTag student pilot, if any survive.
- Renode findings (STMCAN reset defect, hang on a CPU abort, and the F4 platform file: memory the board lacks, 256 KiB of SRAM, timers at 10 MHz; a clock that slips at the end of a `RunFor`): may they be reported upstream; is there a board for a comparison; is it a thesis chapter.
- Names QuietTick, TurnKeeper, SteadyCut, MeterLink, MedPanel, PartiSafe, CargoLog, SlideStage; UI details; CPU governor (sudo card); reboot.
