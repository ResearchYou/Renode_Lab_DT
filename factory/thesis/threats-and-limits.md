# Threats to validity and limits

State of 1 January 2027. The details and sources are in [method.md](method.md) (row numbers),
[results-scenarios.md](results-scenarios.md) and [results-personas.md](results-personas.md). `L:n` is a line of
[the ledger](../results/LEDGER.md).

## The grader

- **A green gate does not mean a right grader.** Graders with every item of the contract green have been wrong since: UndaVerde refused
  four first runs by 0.2 to 0.7 ms against its own statement, and TurnKeeper told a program that falls into a loop of resets late in the
  run to "run it again", each time. The first was found by reading sessions, the second by flying
  one more wrong program; the gate saw neither. More such faults must be expected.
- **A matrix covers the programs someone thought of.** All 2,156 wrong programs have a verdict on the images of record, but they were written by
  the same kind of model that wrote the references and the graders, and share its blind spots. The deleted lock in HALO (row 6) and the
  off-by-one counter in SkyPatch (row 15) were found by a reviewer after a matrix had been accepted. Nine levels have no
  program that tries to pass without solving the task, four no right program beside the reference.
- **Few flights of the reference bound a failure rate badly.** A level has between 3 and 27 passing flights of its reference. With 3, the true
  failure rate may be as high as 63 %, with 27 about 10 % (95 % confidence, independent draws; method.md, section 5). The contract
  therefore asks for a distance of 25 % from every limit, and the native sweeps of some scenarios (4,800 draws in UnderDeck) carry more weight
  than the flights. Where the noise itself decides, the limit is given in standard deviations.
- **Predictions come from the author of the row.** Failed checks are written down before a row flies, by the same model that wrote the
  row. That a prediction came true says that the author understood the grader, not that the rule is the right one.
- **Platform failures can look like results.** Evictions, a full `/tmp`, an interrupted API server and a busy node each produced missing
  or truncated runs (method.md, rows 24, 25, 35, 36). They are void now and flown again; how many runs of the first ten
  days were lost that way is not known.

## The emulated hardware

- **The twin is not the board.** Differences found and worked around: erased flash reads 0x00 where
  the firmware has not written (L:136), CAN frames sent at once arrive in the order the machines
  were created and not by priority (L:137), firmware clocks drift by 1.14 ms per virtual second with
  the default tickless kernel (L:134), and a wrong system-timer frequency (L:120). Found since: after a reset the processor stands still unless the script
  says where its vectors are, the platform file maps memory the board does not have, and a CAN controller keeps a pending frame over
  a power cut. Others may remain.
- **No result was compared with physical hardware** in the records read for this text.
- **Determinism holds for a fixed seed, phase and emulator version.** On each level of record one pair of flights with equal seeds
  was compared, and all trusted logs are equal to the byte. Polled sensor buses needed
  serial execution for that, at about 47 wall seconds per virtual second (L:138).

## The personas

- **One model plays everyone.** 957 sessions are not 957 independent people, and agreement between
  personas is weak evidence. No statistical test is reported.
- **The rounds are at the ceiling.** 325 of the 330 sessions that count for an image of record passed within their time. A round can still
  show where a statement misleads, it can no longer tell an easy task from a hard one, nor one version of a statement from another.
- **Some rounds were flown on an earlier image.** They count when every judged run, flown again, gets the same verdict, or
  when it had failed only in a check that was wrong. What the participant would have done after another message is not known.
- **Skill does not match the character.** Personas described as beginners write correct, compact
  firmware. Pass rates are therefore an upper bound on what the described person would do when the
  clock is not the limit.
- **Time is modelled.** The typing clock has not been calibrated on people, and it creates part of the
  relation between task size and pass rate.
- **The instrument changed during the study.** Overrun, block allowance and the line count were all
  changed on 24 December, between rounds that one would like to compare.
- **Records are incomplete.** 36 sessions survive only as run counts, and 196 judged runs have lost their result files.

## The process

- The task author, the worker, the persona and often the reviewer are language models. The
  safeguards are predictions written before runs, reviewer draws outside the worker's list, and logs
  kept per run. There was no independent human audit of the findings.
- The rules grew while the scenarios were built. Every image of record passes the thirteen items of the gate as they stand today, but rules for
  new images (a busy limit, what a reset does, a loop that begins late) reach the others only with their next image.
- Worker reports and run logs lie outside the repository. A reader of the thesis can check the ledger
  and the persona records, not the raw runs, unless those are archived with it.

## What would reduce the threats

1. A pilot with students on two scenarios, one small and one large, read from logs of what they did. The one pilot so far
   (GhostTag) left praise and no measurements.
2. Mistakes of students as wrong programs, in place of mistakes a model imagines.
3. One scenario flashed to a real STM32F4 board to compare timing and flash behaviour.
4. Right programs and red-team programs for the levels that have none, written by somebody who has not read the grader.

## Literature on these threats

The main threat is one of construct validity: whether the indicator represents the concept
[@sjoberg2023improving]. A killed mutant, a persona's pass and a questionnaire score are each
indicators of something narrower than a fair grader, a clear statement and a usable lab.

On emulation, fidelity ranges from cycle and register accurate to module level, and peripherals are the
weak point [@wright2021challenges]. Emulation tools fail on most firmware they were not prepared for
[@li2026sok], and teachers report that simulated hardware is more orderly than real hardware
[@koniarik2022experience].

`[CITE: general classification of threats to validity in software engineering experiments]`
