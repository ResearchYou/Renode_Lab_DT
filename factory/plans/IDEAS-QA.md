# What the QA flow is missing

Written in the night of 24 to 25 December 2026 by lane X1. The first four ideas have working code in
[`factory/qa/`](../qa/README.md) and real output in [`factory/results/qa/`](../results/qa/);
the rest are proposals. No cluster run was used for any number on this page.

**The conclusion.** The flow asks "does this firmware pass?" and pays minutes per answer. It
never asks the grader itself anything. A validator is a function from logs to verdicts, and the
logs of hundreds of runs are on disk: the grader can be tested for the price of a
Python process. Do that before any mutant is written, and use generated mutants to find what the
hand-written matrix did not think of.

## Ranking

Cost to run is per scenario. "Exists" means code with tests on this branch.

| # | Idea | Defect class it finds, with an example the flow missed or found late | Build | Run | Where it fits |
|---|---|---|---|---|---|
| 1 | **Evidence mutation**: change the logs of a passing run, see which verdicts move | A requirement no check judges. Ledger: both stale-mirror mutants passed AquaLine 28 of 28 (aql13c), found by a reviewer's own mutant. Tonight: VoltChain `STATUS` flags, AquaLine poll coverage | exists | 1 to 6 min here | Gate: every row "not noticed" is fixed or carries a reason. No `lab batch` |
| 2 | **Generated mutants, filtered** on the host suite, then on an offline model | A fault the author of the matrix did not think of. Ledger: "fifteen mutants killed only by the forgeable suite are fifteen requirements the run plan does not exercise" (ps09) | exists | 2 to 4 min here, then 3 to 6 min per survivor chosen for the cluster | `--patches` gives one patch per survivor: rows for `lab batch`; survivors enter `EXPECTED` |
| 3 | **A run cut short is void** | The platform's failure reported as the participant's result. Ledger: bms10 turned an infrastructure error into PASSED. Tonight: a VoltChain log cut at 36.9 of 41 s passes 15 of 15 | small: a check of `renode_exit` and of the last trusted timestamp, in labkit | none | Gate: judge the reference's logs cut at 90 % and require exit 3. The `cut` rows of idea 1 test it |
| 4 | **Rejudge the stored runs** after a validator change | A verdict that moves without anybody noticing. Ledger: bms11 replayed five persona firmwares by hand | exists | 1 to 10 min here | Review: before a validator change is merged. Replaces no run when the stimulus changed |
| 5 | **Persona firmwares as a corpus** | A changed image that fails a correct solution or passes a real beginner's bug | small: a rows file from the archives | one run per firmware, 3 to 6 min | `lab batch` rows per new image: the last passing and the last failing firmware of each session |
| 6 | **Coverage of the reference in the run** | A line the stimulus never executes is a requirement no run can judge. Ledger: `timeout_50ms` passed at two phases of three (vg02) because the stimulus never offered the value | medium: a trace switch per scenario, DWARF in the ELF | one slower run | Before the matrix is written: predicts survivors |
| 7 | **Identical evidence** | A mutant that does nothing counted as a survivor, and a flake counted as a verdict. Ledger: `c-mirror3` "was badly built: no evidence either way" | small: a hash of the trusted logs in `metrics.json` | none | `lab batch` prints "same evidence as the reference"; the matrix class "equivalent" gets a proof |
| 8 | **The stimulus offers the nearest wrong value** | A limit judged with a value so far off that a much weaker rule passes. Ledger: `recover_after_one` (vg02). Tonight: AquaLine's CRC fault | none: a table per scenario | none | One column more in the evidence table of the audit: rule, nearest rejected value, event that offers it |
| 9 | **Statement lint** | Terms of a message that the statement does not define; a number in the statement that a header contradicts. Ledger: NO/NC not in the glossary, the fault-clear rule contradicts a header comment (PressGuard round) | medium | seconds | Gate, as warnings |
| 10 | **Where passing solutions differ** | A loose requirement: two correct firmwares do different things and nothing says which is right | medium: `labkit` summaries per event kind | none, on stored logs | Report to the scenario owner after a persona round |
| 11 | **Metamorphic pairs** | A verdict that depends on what must not matter (start phase, module order). Ledger: mutants that pass at one phase and fail at another | small once `lab batch` is in | two to four runs | Gate: reference and one weak mutant at drawn phases |
| 12 | **A language model triages survivors** | Hours of reading: 1,049 host survivors in four scenarios tonight | medium | tokens | After idea 2; its verdict "equivalent" is a guess until idea 7 or a run confirms it |

## One paragraph each

**1. Evidence mutation** ([`evidence_audit.py`](../qa/evidence_audit.py)). Take the logs of a run that
passes, change one thing (remove one kind of event, remove it for a tenth of the run, keep one in
three, freeze one field, end early, empty the participant's console) and judge again. When no
verdict moves, the validator would accept a firmware that behaves so, provided the rest of the
world would have looked the same. That proviso is the limit: some rows are redundant (the
validator reads the same fact from the raw frame; values inside a hex payload are not changed)
and some are impossible (without `LIMITS` the VoltChain PDU would have opened the contactors).
Of six scenarios, HALO and VanGate leave 9 and 3 rows, AquaLine 83 and VoltChain 82, most of
them redundant or gap rows. It takes about an hour to read one scenario's rows; the ones worth
acting on are in the lane's report.

**2. Generated mutants** ([`mutate.py`](../qa/mutate.py), [`flight_filter.py`](../qa/flight_filter.py)).
Seven text operators over the pure C modules; compile; drop a mutant whose `-O2` object code is
the reference's or an earlier mutant's (4 to 12 % of them tonight; the idea is Trivial Compiler
Equivalence, Papadakis et al.); run the trusted host suite. The score is 85 % for AquaLine, 70 % for
PressGuard, 57 % for VanGate and 38 % for UnderDeck. The score itself is not a target. The
list is what counts, and within it the lines gcov says the suite never ran. A second filter
is worth having where a scenario ships an offline model. UnderDeck's two flights kill 16 of the
20 hand-written mutants they can reach, and the 4 left are exactly those `EXPECTED` calls
equivalent or not required. Of the 172 generated logic survivors they kill only 22: many of the
150 left set a value that is already zero, and the feedback loop forgives others. So the
second filter shortens the list little here; reading it is the cost. Constants moved by one step are half of UnderDeck's survivors, and often within
the tolerance on purpose: read the logic changes first.

**3. A run cut short is void.** The contract already says it (section 3). HALO, VanGate, UnderDeck and
QuakeNet record Renode's exit code or tolerate 124, and judge what is there. Most checks are "nothing
bad was seen", so a shorter log is easier to pass. One rule in labkit covers all: no verdict
unless Renode ended by itself and the trusted node logged its last scheduled event.

**4. Rejudge** ([`rejudge.py`](../qa/rejudge.py)). Every run that kept its logs is a test case for its
validator. With the validators of tonight, none of the 90 `aql15`, 96 `bms10`/`bms11` or `hc12`
runs moves. The 20 `vg04` level 1 runs that go from pass to fail do so because the new
validator expects requests the old stimulus did not send: compare within one image. It
needs what some scenarios do not keep: SkyPatch runs have no `results.json`, QuakeNet's older
runs lack `truth.json`.

**5. Persona corpus.** `~/lab-sessions` holds 287 firmware archives from 104 sessions with results: 98
passing runs, 170 failing, and 53 sessions that failed before they passed. Those
pairs are real bugs with their real fix. The rows should be the last failing and the last
passing firmware of a session; more of them repeat each other. A new image must pass the
passing one unless the ledger names the requirement that changed.

**6. Coverage in the run.** Renode's documentation describes execution tracing
(`cpu CreateExecutionTracing`) and a converter to line coverage (`renode-retracer coverage`, in
older versions with other options). Which of the two 1.16.1 ships was not checked: there is no Renode
on this host. Compare the lines the run executes with the lines the host suite executes: a line only the
host suite reaches is a requirement only the forgeable suite judges.

**7. Identical evidence.** Runs of one firmware at one draw are byte-identical in the trusted logs
wherever a repeat could be identified on disk (VoltChain eight times, AquaLine four times and more, HALO across images),
so the flake rate of the simulated part is zero in that sample. That turns a hash into a
proof: a mutant with the reference's evidence did not change anything this stimulus can see. It would
have caught `c-mirror3` and `d-flowstale` on the day, and nine `vg04` level 1 mutants
equal the reference in the same way.

**8. Nearest wrong value.** For each rule write down the closest input it must reject and the event
that offers it. AquaLine's `&&` to `||` in the CRC compare accepts a frame when one CRC
byte is right. The one corrupted reply of the run (`010406fde800fa0000bfa2`) has both bytes
wrong, because the fault changes the value and then inverts the low byte: nothing offers a
half-right CRC, and the host suite does not either.

**9. Statement lint.** Collect the names in check messages and in the public headers, and the
numbers next to them; report the ones the statement lacks or gives another value. Not built.
Tonight's example came from reading mutants instead: PressGuard's statement lists
`PG_FAULT_ESTOP` and the reference never raises it.

**10. Where passing solutions differ.** Summarise each passing run per event kind (count, period, value
range) and list the kinds where persona and reference differ. Not built. It answers another
question than idea 1: not "what would the grader miss" but "what did the statement leave open".

**11. Metamorphic pairs.** Shift the start phase, renumber the modules, move a fault by one cycle: the verdict
must stay. The phase knob exists in the newer images; what is missing is the rule that a weak
mutant also runs at several phases.

**12. Triage by a model.** Give it the patch, the statement section and the check list, and ask for the
event that would expose the mutant. Useful as a reading order, not as a verdict.

## What others do

Read as search results and abstracts, not as full papers:

- Student mutation work: Perretta et al., ISSTA 2022 (2,711 submissions): mutation score
  correlates strongly with the detection of seeded faults and moderately with the detection of
  faulty student implementations. <https://khoury.northeastern.edu/home/arjunguha/main/papers/2022-perretta-mut-test-suites.html>.
  So the corpus (idea 5) does not become superfluous through idea 2.
- Equivalent mutants through the compiler: Papadakis et al., ICSE 2015:
  about 7 % equivalent and 21 % duplicated mutants found in C. <https://orbilu.uni.lu/bitstream/10993/20289/1/ICSE15.pdf>
- Mutation analysis of embedded space software, with sampling and compiler equivalence to
  keep simulator time affordable: Cornejo, Pastore, Briand. <https://arxiv.org/pdf/2101.05111v3.pdf>
- Renode: [execution tracing](https://renode.readthedocs.io/en/latest/execution-tracing/execution-tracing.html),
  [coverage report](https://renode.readthedocs.io/en/latest/execution-tracing/coverage-report.html).

## Proposed order

1. Ideas 3 and 7 into labkit and `lab batch`: small, and every scenario gains.
2. Idea 1 as a gate row, first for scenarios with an adapter (six of ten today).
3. Idea 2 once per scenario when its reference is final; idea 4 with every validator change.
4. Idea 6 as one spike, to learn what a traced run costs.
