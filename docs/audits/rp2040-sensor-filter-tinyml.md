# Audit: rp2040/sensor-filter-tinyml

Worktree branch `audit/tinyml` (from `origin/rp2040/sensor-filter-tinyml`), commit `1a56d41` on
top. Run numbers come from the recorded runs of a previous session.

## Image

| | |
|---|---|
| tag | `renode-lab/tinyml:a1` |
| image id | `sha256:fdc34c2409a930a3f36fd424a0c5a39c3b13afe0344617bf301658eb954d638f` (`a1-tinyml-solved` metrics) |
| build time | not recorded |
| base | Renode 1.15.3 portable (`Renode, version 1.15.3.18516`, `a1-tinyml-solved` line 127), Pico SDK 1.5.1 |
| contents | the shared Dockerfile plus SVD cache, `firmware_seed/`, `problem_seed/` |

The image works: the starter builds, boots and reads all ten samples.

## Runs

| run id | firmware | exit | `cmd_seconds` | `memory_peak_bytes` |
|---|---|---|---|---|
| `a1-tinyml-starter2` | untouched starter | 1 | 20.341 | 1293381632 |
| `a1-tinyml-solved` | solution | 0 | 21.309 | 1315741696 |
| `a1-tinyml-wrong1` | wrong 1 | 1 | 21.600 | 1260072960 |
| `a1-tinyml-wrong2` | wrong 2 | 1 | 21.334 | 1234063360 |

(`a1-tinyml-starter` is an earlier starter run with the same result, exit 1.) Peak memory is
1.2–1.3 GiB; 2 GiB would do. `a1-tinyml-solved` line 127 shows Renode 1.15.3 and no retry lines
in the log.

## Starter

`[PASS] Boot message`, `[PASS] I2C sensor init`, `[PASS] Sensor sample count (10)`,
`[FAIL] Threshold rejects high outlier`, `[FAIL] Threshold rejects low outlier`,
`[FAIL] Model rejects borderline jump`, `[FAIL] Model rejects second borderline jump`,
`[FAIL] Method disagreement count expected=2 actual=0`, `[FAIL] Summary counts`,
`[PASS] Test completion`, `[PASS] report.html written to /workspace/output`,
`>>> SOME CHECKS FAILED - complete the firmware TODOs <<<`, exit 1 (`a1-tinyml-starter2`).

The starter reads and prints all ten samples, then
`SUMMARY threshold_keep=10 threshold_drop=0 model_keep=10 model_drop=0 disagreements=0`, because
both filter TODOs still return `true`/`0`. The build is clean.

## The solution (prose)

Threshold filter: return `false` when the value is outside 350..750 or when the absolute jump from
the last kept value is larger than 220; otherwise `true`.

Model: the score is the bias plus both weighted absolute distances (`abs(value - 500)` and
`abs(value - previous kept)`), the weights being −6 and −10. It is at its largest near the centre
and falls with every step away. `model_filter_should_keep` stores that score in `*score` and keeps
only when it is `>= 0`.

That drops seq=4 (785, too high), seq=6 (340, too low) and, through the model only, seq=2 (612)
and seq=7 (650); both filters disagree exactly on 2 and 7. The result is
`SUMMARY threshold_keep=8 threshold_drop=2 model_keep=6 model_drop=4 disagreements=2`
(`a1-tinyml-solved`, line 287), every check `[PASS]`, exit 0.

This is the workout the task wants: the threshold filter never has to reject a borderline jump
(the largest kept jump, 498→500 at the end, is 2; the largest jump overall is 245, seq 7→8), and
the model has to harden the two cases the range check cannot see.

## Wrong solutions

- `a1-tinyml-wrong1`: threshold correct but with the jump limit loosened to 250 and a hand-copied
  model formula. Only the range outliers are rejected, the model keeps everything. `[PASS]` on
  both outliers and on the disagreement count (2!), `[FAIL]` on both borderline jumps and on the
  summary. Exit 1.
- `a1-tinyml-wrong2`: jump limit 20 instead of 220, model constant 1200 instead of using the
  header, score comparison `>` instead of `>=`. Five threshold drops, model keeps all ten.
  `threshold_keep=5 threshold_drop=5`, `disagreements=5`. Exit 1.

Both are rejected. The one weakness: the two mostly independent checks (the four decision lines
plus the two count lines) mean a partly right solution still needs only the runner's exit code to
be read as a fail.

## Validator

`docker/scripts/run_test.sh` on this branch checks four named decision lines
(`THRESHOLD seq=4 decision=DROP`, `seq=6`, `MODEL seq=2 decision=DROP`, `seq=7`), two counts
(`DISAGREE seq=`, `SUMMARY threshold_keep=8 …`) and three subject-free lines
(`SAMPLE seq=` count, boot, completion). The counts are checked against the whole file with
`grep -cF`.

Weaknesses:

- **The sample values themselves are never checked.** `SAMPLE seq=` only has to appear ten times;
  the values after `value=` are free. A firmware that prints `SAMPLE seq=n value=0` ten times,
  hard-codes the four decision lines, prints `DISAGREE seq=` twice and the expected SUMMARY after
  a dead loop passes. The sensor and both filters need not work at all.
- **The decision lines are substrings of the output the firmware produces itself.** A participant
  can copy the four `THRESHOLD`/`MODEL` lines from problem.md into the UART and delete the
  filter code.
- `count_check` uses `grep -cF`, which counts matching lines, not matches: two `DISAGREE seq=`
  markers on one line count once.
- The Renode log is never read, so the virtual sensor model (`VirtualSensorStream.cs`) is used
  but never verified.
- The summary is one exact string; a correct run that numbers the samples differently is
  rejected (`a1-tinyml-wrong2` keeps five samples and is judged by counts the task never
  explains).

## problem.md

1. "The target behavior is: … The final summary line is: `SUMMARY …`" — the summary is given in
   full. The filter behaviour behind it has to be reconstructed from it and the hints; a
   participant who computes a different (also defensible) filter sees only "Summary counts
   FAIL".
2. "Use the constants already defined in `firmware/main.c` and `firmware/model_weights.h`." The
   threshold constants are defined above the function, fine; the model constants live in the
   header and the formula is only written in a comment there. "Use the constants" is true but
   does not say the sign or the order of the terms.
3. "TinyML filter also rejects two borderline jump samples" — a label only. Which two (2 and 7)
   and why the model rejects them while the threshold tolerates them is left to the reader; the
   jumps are 106 and 118, well under the 220 the line above calls the limit.
4. "Do not change the UART line formats; the validation harness reads those lines." Correct, but
   the harness also greps `SAMPLE seq=` with a value that it never inspects — an invitation to
   hard-code that was not mentioned.
5. "From the IDE, press **Run** in the side panel. From a shell: `./run.sh up digital-twin`."
   Both are plausible; `run.sh` exists, the service name matches `docker-compose.yml`. No issue.
6. "The starter code boots and reads samples, but the validation fails until the two filter TODOs
   are implemented." True and accurate.
7. Why the model yields exactly the same two drops as a slightly later threshold, and why the
   threshold keeps 612 while the model rejects it, is not explained anywhere. The whole task hangs
   on one magic-number pair (weights −6/−10, threshold 0) versus another (range and 220).

## Verdict

**ready after fixes**

Required before a persona round:

1. Have the validator check the sample values (`SAMPLE seq=n value=v` for the ten known values),
   so a hard-coded UART cannot pass.
2. Switch `count_check` to count matches (`grep -oF … | wc -l`).
3. Add one sentence to problem.md on why the model and not the threshold is the judge of the
   borderline jumps, so the two engines are not arbitrary.

The hint ladder is in `hints/rp2040-sensor-filter-tinyml.md`.