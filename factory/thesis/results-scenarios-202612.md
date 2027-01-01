# Results per scenario, as of 24 December 2026 (history)

> Kept for what it says about the first ten graders and how they were found wanting. The lab as it stands is in
> [results-scenarios.md](results-scenarios.md).

State of the records on 24 December 2026, 23:14 (last ledger entry). Tasks still running then
(`ps11`, `qd09`, `sp12`, `vg05`) are not included. In short: nine of ten scenarios have a
reference that passed every check on its last completed set of runs, HALO's last sweep is owed.
Only YubiKey has a matrix without a survivor and with every row measured on the final tree. Every other matrix has a survivor, an unmeasured part, or does not exist.

**Sources.** `L:n` is a line of [the ledger](../results/LEDGER.md), `S:n` of
[STATUS](../plans/archive/STATUS-202612.md), `P/<scenario>:n` of the persona README, `R/<name>` a worker report
in `~/lab-reports/20261224/` on the lab host (outside this repository). "What it teaches" is
condensed from `learning_goals` in `scenario.yaml` at the commit named. *Size* is `task_lines`
in [task_size.csv](data/task_size.csv): non-blank changed lines from starter to reference,
without tests. *Starter* is the number of checks the untouched starter passes.

| Scenario | Commit, image | Size | Reference | Starter | Matrix |
|---|---|---:|---|---|---|
| AquaLine | e217f1d, `aql15` | 189 | 27/27 at 26 phases | 18/27 | 25 mutants, 1 survives; 54 mutant-phase runs owed |
| VanGate | 00a96fc, `vg04-l1`/`-l2` | 1,012 (level 2) | 12/12 and 13/13 at five reviewer pairs | 1/12, 1/13 | 35 mutants, mostly one seed/phase pair |
| UnderDeck | d929465, `qd08` | 448 | 14/14 in 129 evaluations | 4/14 | 27: 21 killed, 5 survive, 1 host suite only |
| VoltChain | 4af235c, `bms11` | 709 | 15/15 at 20 phases | 3/15 | 16 of 16 killed on `bms10`; 9 of 48 rows on `bms11` |
| HALO | 337f882, `hc14` | 226 (at 7ac2526) | 11/11 before `hc14`; sweep owed | 9/11, 7/11 (`hc08`) | 19 rows, not collected on `hc14` |
| PressGuard | 1e0a184, `ps10` | 1,087 | 15/15 on 16 seeds | 2/15 | 32: 31 killed on `ps09b`; 22 rows measured on `ps10` |
| GhostTag | c7ca7df, `gt20` | 441 | 10/10 on 17 draws | 1/10 | 17: 16 killed at two sectors, 1 survives |
| YubiKey | 22c6f64, `yk12` | 77 | 31/31 | 28/31 | 22 of 22 killed |
| QuakeNet | 09be3d5, `qn07` | 279 | 6/6 | 1/6 | none; one reviewer mutant, killed |
| SkyPatch | b4f9adc, no lab image | no starter | 11/11 at seven cut settings | none | 16 run: 11 killed, 1 equivalent, 4 depend on the cut |

> **Later than this chapter.** On 25 December owner lanes audited nine graders and found that several of the
> images named here can be passed without the work (method.md, rows 29 to 34). Read "passes" as "passes that image's
> grader". The nine GhostTag attack rows behind "16 killed" had run the starter; rerun with their own trees they
> fail (row 34). The current candidate trees and their gate state are in
> [method.md](method.md), section 8.

## 1. AquaLine: a Modbus water plant

**Teaches** level hysteresis, a PI dose controller with anti-windup and fail-safe, a latched
interlock and an alarm word, on a given Modbus RTU master. Difficulty 2, novice 150 minutes.

**Grader.** The reference passes 27 of 27 at the worker's 20 phases (R/aql15, goal check b) and at
six more of the reviewer's (L:2498-2499). One mutant survives, `level_no_hysteresis`: four pump
starts against a limit of 6 (R/aql15, line 17).

**Found and fixed.** Two bus checks failed a correct controller by phase, and 7 of 18 mutants
passed 22 of 22 (L:1491-1507). `scada-mirror` failed the reference at +45 and +90 ms
(L:1723-1735) and, after a first repair, at 211 ms (L:2201-2205). It now judges a mirrored value
by its allowed age.

**Open.** 54 mutant-phase runs, the survivor, the evidence table (L:2504-2506). The Modbus master
the scenario is named for is given, so the level does not teach it; a second level is proposed
(P/aqualine:101-109).

## 2. VanGate: a CAN gateway for a delivery van

**Teaches** signal packing in two byte orders, end-to-end protection, timeout and recovery, routing
with a latency bound, a firewall and, at level 2, ISO-TP and a UDS server. Difficulty 3.

**Grader.** The reference passes both levels at five reviewer seed/phase pairs (L:2458-2460). The
silent starter passes `build` only (R/vg04, goal check b). At level 1, 27 of 36 mutant rows are
killed at pair 1; the nine others are UDS mutants that level 1 does not exercise and are not level 1
survivors (L:2467-2469). All 15 level 2 rows missing from the worker's matrix are killed by a run
check at pair 1 (L:2508-2510).

**Open.** More than one pair per row, evidence table, host/target split mutants (L:2467-2473). No
persona round yet. At 1,012 lines level 2 is as large as the task no persona finished in time. A
smaller level 1 of 206 lines exists at 67d749e, not reviewed.

## 3. UnderDeck: altitude hold for a quadcopter

**Teaches** sensor fusion, a cascaded controller with anti-windup, arming discipline, and a landing
on failed sensors. Difficulty 4.

**Grader.** 129 of 129 reference evaluations pass 14 of 14 (R/qd08, goal check d). Five mutants
survive: `baro_delay_ignored`, `baro_not_disabled`, `step_every_second`, `failsafe_not_latched`,
`int_not_reset_arm`. The worker argues that the last two are equivalent in flight; the first three are not
(R/qd08, goal check e and OPEN; L:2600-2601).

**Found and fixed.** A controller without integral action passed 14 of 14 (ROADMAP, row 3; review
L:1438-1475). The reference failed 1 of 20 seeds after the plan gained drawn quantities, and mutants missing one
barometer handler passed by luck of the draw (L:2125-2138). Each evaluation now flies both fault
kinds.

**Open.** The accuracy limit of ±0.15 m has no margin (closest 4 mm), so `qd08` is not a persona
image (L:2592-2598). Whether a participant's own sensible tuning can pass is not settled: 10 of 60
gain pairs pass in the offline map (L:2601-2602).

## 4. VoltChain: battery management over a daisy chain

**Teaches** a CRC-protected master protocol, precharge, state-of-charge estimation, protection
that defers opening under load, and balancing. Difficulty 4.

**Grader.** The reference passes 15 of 15 at 20 start phases; the smallest margins are 8 A
(contactor), 10 ms (measurement rate) and 16 ms (precharge) (L:2649-2653). Two checks have never
been failed by a mutant, `chain-crc` and `chain-utilization` (L:1529-1530).

**Found and fixed.** 5 of 16 mutants scored 15 of 15 until the fault plan exercised their rules;
that work exposed three bugs in the reference (L:1024-1046, L:1523-1530). The replay gate failed
correct firmware (L:2392-2400), then turned its own error into a pass (L:2402-2411). Both are
repaired.

**Open.** 39 of 48 matrix rows on the final image (L:2654-2657). The task has 709 lines and needs a
level split (S:875-877).

## 5. HALO: a real-time clinic

**Teaches** diagnosis and repair of priority inversion, a lock-order deadlock, and work done in an
interrupt handler. Difficulty 4, two levels.

**Grader.** This scenario moved most. One repaired bug of three passed level 2 (L:766-775);
deleting the lock or one call passed level 1 (L:1133-1186); a later change removed the effect of bug
B3, and the matrix hid it (L:1838-1858); B3 was then graded at 4 of 8 phases (L:2371-2375); after
another change `ref_plus_b3` failed nothing at phase 0 (L:2480-2481).

**Fixed, not shown.** `hc14` builds a command chain longer than one frame and argues in a host model
that no phase escapes: 40 phases, worst case 9000 with 6 late frames and 4.5 ms (L:2664-2669). The
sweep and the matrix that would confirm it in the emulator were not collected (L:2669-2672).

**Open.** Those runs, and whether 200 no-operation commands in 53 ms are a realistic stimulus
(L:2674-2675). Personas have used `hc12`, where B3 hangs on one frame (L:2491-2492).

## 6. PressGuard: a two-channel press safety controller

**Teaches** a safety protocol over an untrusted channel, two-hand control, discrepancy timers,
muting and cross-monitoring. Difficulty 4.

**Grader.** The reference passes on 16 seeds (L:2181, L:2186-2189). The final XOR of the CRC is
visible to the host suite only (L:1873-1875).

**Found and fixed.** The native suite ran from the participant's own Makefile (L:1063-1068) and was
later forged by a constructor (L:1345-1349); boundary cases moved into the run. The reference
failed on seeds 5, 7, 9 and 11 because a 14 ms stimulus shift never ended (L:1933-1938, L:2176-2180).

**Open.** 10 of 32 rows carry evidence of the previous image (L:2182-2184). The dwell check and the
statement disagree, and one fault depends on the participant's cycle time (P/pressguard:36-41,
53-56). Nobody finished in the planned time; a level of 224 lines (bc80d7e) was being built.

## 7. GhostTag: an offline BLE rescue tag

**Teaches** SipHash, a key ratchet, an authenticated 28-byte packet, and a flash journal that
survives power cuts. Difficulty 5, an 8-hour hackathon.

**Grader.** The reference passes 13 worker draws (R/gt20, goal check f) and four reviewer draws
(L:2615-2616). 16 of 17 mutants are killed at sectors 0 and 8 (L:2620-2624, L:2659).
`arch_rollover_wrong_page` survives, because no journal page fills in a run.

**Found and fixed.** Free points for dead firmware (L:720-739); a pass without a journal (L:2351-2361).

**Open, and newer than the ledger.** The red-team session of round 14 got 10 of 10 on `gt20` with
SipHash answers it had deliberately broken, by rewriting the native suite's counters
([journal](../results/personas/ghosttag/gt20--alex-marin--20261224T193437Z/journal.md) lines 49-82).
The ledger's "the hole is closed" (L:2618) is true of round 13's attack only.

## 8. YubiKey: a token that survives a power cut

**Teaches** persistence of a counter and replay ring in flash, and restoring them at boot.
Difficulty 3.

**Grader.** The only closed matrix: 22 of 22 mutants fail (L:1269-1277). Three checks were never
failed by a mutant; they concern the run, not the firmware (L:1270-1272).

**Found and fixed.** Erasing at every request passed; the `flash_wear` check now counts erases from
a trusted hook (L:667-687).

**Open.** The untouched starter passes 28 of 31 checks, so the score says little (L:1275-1277). A
cut between erase and program is not tested (P/yubikey:256). The matrix predates the seed, phase
and evidence-audit rules.

## 9. QuakeNet: earthquake early warning

**Teaches** clock synchronisation to a radio beacon, filtering and onset detection, and time-slot
scheduling with retransmission. Difficulty 4.

**Grader.** The least tested one with a lab image: no matrix. One reviewer mutant without the
confirmation rule fails two of six checks as it should (L:1418).

**Found and fixed.** The rule that decides a detection was only in a hint; it is now in the
statement (L:1420-1424). In round 1, 2 of 3 sessions passed; in round 2, 6 of 6.

**Open.** Matrix, sweep, evidence table. A run takes 170 to 520 s depending on the node (ROADMAP,
row 17), and the reviewer's reference run took 437 s (L:1416).

## 10. SkyPatch: signed firmware updates over radio

**Teaches** (no manifest yet; from ROADMAP, row 18) resumable updates, signature and
anti-rollback checks, a journal safe against power cuts, trial boot with rollback.

**Grader.** The reference passes 11 of 11 at seven cut settings, two of them the reviewer's
(L:2322-2330). `result_before_record` was not in the worker's matrix; in the reviewer's run it
survives (L:2331). So does `rv_counter_minus_one` (L:2334-2337).

**Found and fixed.** 120 virtual seconds cost 730 s, now 191 s (L:1765). The bad test image never
ran the health gate, and a false size let the reference pass (L:2043-2051). The attacks exposed two
defects of the reference (L:2323-2325).

**Open.** The counter boundary, the rule for reporting success, run time under load (361 to 399 s,
L:2338-2339), then starter, statement and lab image. No student or persona has seen it.

## Where sources disagree

The number used in this thesis is in bold.

| # | Subject | Source A | Source B | Reading |
|---|---|---|---|---|
| 1 | GhostTag `gt20` | "the hole is closed" (L:2618) | the round 14 record holds an unearned 10 of 10 | Both true of different attacks; **the grader is open** |
| 2 | Can a failing GhostTag suite pass? | "a forged summary cannot make a failing suite pass" (P/ghosttag:373) | round 14, run 6 did | **It can** |
| 3 | GhostTag round 14 | lane brief: "at the ceiling"; L:2687-2689: three of three ended sessions passed on the first run | record: 5 of 5 passed, **3 of 5 on the first run** | L is an interim state; the other two are the instructor and the red team |
| 4 | Alex, round 13, minute of the pass | README: 134.3 honest, 147.3 attack (P/ghosttag:397) | `summary.json`: 147.34 only | The harness recorded the later, unearned pass |
| 5 | Alex, round 14, pass | `first_pass_run` = 6 (the attack) | `minutes_at_pass` = 114.67 (run 7, the honest one; run 6 is at 115.67) | Two fields of one record describe different runs |
| 6 | UnderDeck size | about 390 (P/underdeck:23); 460 (L:2602) | 565 (S:871-874) | **448** without tests, 553 with; 431 for the persona image. 565 not reproduced |
| 7 | VanGate size | 1,010 (S:871-874) | 1,085 with blank lines (`git diff --numstat`) | **1,012** non-blank |
| 8 | VanGate level 1 size | 644 (S:871-874) | 206 at 67d749e | Different trees: before and after the split |
| 9 | GhostTag size | 441 (S:871-874) | 1,366 if the deleted sample suite is counted | **441** |
| 10 | AquaLine checks | "20" in early rows | 22 (L:480-481 corrects it), 27 since `aql14` | By version |
| 11 | Age of AquaLine's mirror defect | first review: caused by a stimulus added in `aql13` (L:1675-1679) | second review: older (L:1725-1727) | **Older**; persona rounds 1 to 3 ran with it |
| 12 | HALO matrix "9/9" | roadmap wording quoted in L:772-773 | the table listed survivors | Agreement, not kills |
| 13 | HALO reference in the phase sweep | "passes at all phases" (ROADMAP, row 8) | seven of eight on level 2, rerun owed (L:2367-2370) | **Seven of eight measured** |
| 14 | HALO, one of three bugs left in | hc12 review: fails (ROADMAP, row 8) | passes at 4 of 8 phases (L:2371-2375) | Different trees and phases |
| 15 | PressGuard "31 of 32" | R/ps10 repeats it | only 22 rows ran on `ps10` (L:2182-2184) | 31 of 32 is `ps09b`, seed 1 |
| 16 | PressGuard, 15 mutants | worker: seen by the host suite only | reviewer: a run check fails (L:1877-1883) | Worker compared old runs with a table written from them |
| 17 | VoltChain, eight reference runs | "eight seeds" in the worker's report | identical runs, the seed is a label (L:2399-2400) | **One** draw |
| 18 | QuakeNet's false alarm | 3 of 3 personas (P/quakenet:31) | "four of four" (L:1420) | The record holds three sessions of that image |
| 19 | Reference determinism | same firmware, same results on every run (contract, line 67) | seed and phase drawn per run | Holds for a fixed draw; contract not updated |
| 20 | SkyPatch run time | budget 300 s (contract, line 62) | 288 s alone, 361 to 399 s loaded (L:2338-2339) | **Over budget** on a shared node |

Disagreements about persona counts are in [results-personas.md](results-personas.md), section 6.
