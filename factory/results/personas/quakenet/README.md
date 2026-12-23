# QuakeNet persona rounds

Usability tests of QuakeNet (`stm32f4-multi/quakenet-early-warning`) with DeepSeek personas;
method in `../../../personas/README.md`. One directory per session (`summary.json`,
`feedback.json`, `journal.md`, one `rNN.txt` per twin run).

## Round 1: `qn06` (2026-12-23 13:16Z), three of six sessions so far

Image `renode-lab/quakenet:qn06` (quakenet b69876c, launch mode `hold-plain`). 240-minute
sessions in 30-minute blocks, the scenario's hint ladder, local check `cd
/workspace/firmware/tests && make`, FEP DeepSeek V4.1 Flash from relay. A pass is 6 of 6
checks. Directories `qn06--*`.

The round was launched with six personas. Three finished; the other three were killed at
17:16 local time by the time limit of the shell that launched them, were restarted at 17:17
and were still running when this was written (the engine was saturated, see the ledger).
This section is completed when they end.

| Persona | Clock minutes | Runs (checks of 6) | Hints | Difficulty | SUS | NPS | End |
|---|---|---|---|---|---|---|---|
| Andrei Ionescu | 71 | 3, 4, 5, 6 | hint 4 | 2 | 65.0 | 7 | passed, run 4 |
| Cristian Neagu (novice) | 108 | 1, 4, 4, 4, 6 | 0 | 3 | 67.5 | 8 | passed, run 5 |
| Darius Stan (novice) | 241 | 2 | 0 | 4 | 30.0 | 6 | out of time |

First round today in which a hint was taken and in which a session failed.

### Findings, checked against the scenario (quakenet b69876c)

| Finding | Who | Checked | Verdict |
|---|---|---|---|
| The first detector of every persona sends a false PICK from S1 at about 25.9 to 26 s. Confirmation windows of 3, 5, 10, 20 and 30 samples do not stop it; 100 does. | 3 of 3 | `ide/problem/problem.md` TODO 3 says only "a brief noise fluctuation must not cause a false PICK"; the rule (ratio at or above 4.0 for a full STA window of 50 samples, pick time from the first crossing) is in hint 4 of `docs/hints.md`. | Statement defect: a rule a check depends on is given only in a hint. Task qn07 item 1. |
| A failed detector costs a full run (3 to 9 minutes) per attempt, and the report says only that a PICK was false. | Cristian (worst moment), Andrei, Darius | The trusted side has every station's samples and could replay the specified detector at the offending PICK. | Report gap. qn07 item 3. |
| `heartbeat-rate` failed by 122 us: a queued PICK took S1's slot in a heartbeat superframe and the heartbeat went one superframe late. | Andrei | The statement gives the slot timing but not which frame goes first when both are due. | Statement gap. qn07 item 5. |
| The report embeds a truncated tail of `n7.log`. | Andrei | `trusted/tools/lab_results.py` logs tails only. | qn07 item 6. |
| Terms not understood: STA/LTA energies, group delay, holdover, TDMA superframe, ACK bitmap, biquad, deviation RMS against raw RMS; the HEARTBEAT payload sentence ("network time of the frame's first byte by the station's clock"). | Cristian, Darius, Andrei | The glossary has STA/LTA, holdover and TDMA in one sentence each and does not have group delay, ACK bitmap, biquad or the two RMS values. | qn07 item 4. |
| A novice who has never written C spends 35 minutes on pointers and `int64` before the task, gets one run in four hours and stops at 2 of 6. | Darius | His one run failed on the same false PICK and on skipped heartbeats. | The prerequisites in `scenario.yaml` say C; no change. The false PICK cost him the session: with the rule in the statement his first run would have been a different one. |

Not verified, kept as opinions: "let the terminal run the native tests like a normal IDE",
"show failing check numbers next to the file", "split each block's work smaller".

### What the round says about the method

Three personas with three different detectors hit the same wall at the same second. A
mutation matrix does not find this kind of defect (the reference passes, a mutant with a
short confirmation fails as it should); it takes someone who has only the statement.
