# Threats to validity and limits

State of 24 December 2026. The details and sources are in [method.md](method.md) (row numbers),
[results-scenarios.md](results-scenarios.md) and [results-personas.md](results-personas.md).

## The grader

- **Participant code still shares a process with the native suite.** On the current GhostTag image a
  hostile file scored 10 of 10 (row 23). Where a scenario links participant code into a graded
  native suite, that suite's points are not protected against intent. For the scenarios without an
  evidence audit (nine of ten) it is not known which other checks share the weakness.
- **A matrix covers the mutants someone thought of.** The mutants were written by the same kind of
  model that wrote the references and graders, so they share blind spots. The deleted lock in HALO
  (row 6) and the off-by-one counter in SkyPatch (row 15) were found by a reviewer, after a
  matrix had been accepted.
- **Passing sweeps bound a failure rate, they do not remove it.** With 20 passing draws the true
  failure rate may be as high as 14 %, with 129 about 2.3 % (95 % confidence, independent draws;
  method.md, section 5). Draws chosen on a grid are not random draws.
- **Matrices are unfinished** on AquaLine, VanGate, VoltChain, HALO and PressGuard, and QuakeNet has
  none. The runs waited for cluster memory; missing rows are reported as missing.

## The emulated hardware

- **The twin is not the board.** Differences found and worked around: erased flash reads 0x00 where
  the firmware has not written (L:136), CAN frames sent at once arrive in the order the machines
  were created and not by priority (L:137), firmware clocks drift by 1.14 ms per virtual second with
  the default tickless kernel (L:134), and a wrong system-timer frequency (L:120). Others may remain.
- **No result was compared with physical hardware** in the records read for this text.
- **Determinism holds for a fixed seed, phase and emulator version.** Polled sensor buses needed
  serial execution to be repeatable, at about 47 wall seconds per virtual second (L:138).

`L:n` is a line of [the ledger](../results/LEDGER.md).

## The personas

- **One model plays everyone.** 165 sessions are not 165 independent people, and agreement between
  personas is weak evidence. No statistical test is reported.
- **Skill does not match the character.** Personas described as beginners write correct, compact
  firmware. Pass rates are therefore an upper bound on what the described person would do when the
  clock is not the limit.
- **Time is modelled.** The typing clock has not been calibrated on people, and it creates part of the
  relation between task size and pass rate.
- **The instrument changed during the study.** Overrun, block allowance and the line count were all
  changed on 24 December, between rounds that one would like to compare.
- **Records are incomplete.** 36 sessions survive only as run counts.

## The process

- The task author, the worker, the persona and often the reviewer are language models. The
  safeguards are predictions written before runs, reviewer draws outside the worker's list, and logs
  kept per run. There was no independent human audit of the findings.
- The incident dates cover 15 to 24 December. Rules added on the last day have been applied to one or
  two scenarios, not to all ten.
- Worker reports and run logs lie outside the repository. A reader of the thesis can check the ledger
  and the persona records, not the raw runs, unless those are archived with it.

## What would reduce the threats

1. A pilot with human students on two scenarios, one small and one large, with minutes measured.
2. The evidence audit on all ten scenarios, and native suites run apart from the participant's code.
3. One scenario flashed to a real STM32F4 board to compare timing and flash behaviour.
4. Random draws, enough of them for a stated failure rate, for each reference.

## Literature on these threats

The main threat is one of construct validity: whether the indicator represents the concept
[@sjoberg2023improving]. A killed mutant, a persona's pass and a questionnaire score are each
indicators of something narrower than a fair grader, a clear statement and a usable lab.

On emulation, fidelity ranges from cycle and register accurate to module level, and peripherals are the
weak point [@wright2021challenges]. Emulation tools fail on most firmware they were not prepared for
[@li2026sok], and teachers report that simulated hardware is more orderly than real hardware
[@koniarik2022experience].

`[CITE: general classification of threats to validity in software engineering experiments]`
