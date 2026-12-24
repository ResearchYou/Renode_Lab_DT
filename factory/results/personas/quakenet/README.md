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
| A novice who has never written C spends 35 minutes on pointers and `int64` before the task, gets one run in four hours and stops at 2 of 6. | Darius | That one run failed on the same false PICK and on skipped heartbeats. | The prerequisites in `scenario.yaml` say C; no change. The false PICK cost the session: with the rule in the statement the first run would have been a different one. |

Not verified, kept as opinions: "let the terminal run the native tests like a normal IDE",
"show failing check numbers next to the file", "split each block's work smaller".

### What the round says about the method

Three personas with three different detectors hit the same wall at the same second. A
mutation matrix does not find this kind of defect (the reference passes, a mutant with a
short confirmation fails as it should); it takes someone who has only the statement.

## Round 2: `qn07` (2026-12-24 11:42Z to 12:45Z, branch `quakenet/recovered` 09be3d5)

Six of six passed, mean SUS 75.4 (round 1 stopped at three sessions). Table from
`factory/personas/round_table.py factory/results/personas/quakenet`; the first two sessions
ran on the harness before ph01 and have no recorded minute of the pass (their curves give
53 and 58 minutes), the other four passed inside the 240 planned minutes.

| Persona | Minutes at pass | Checks per run | Lines per block | Hints | SUS |
|---|---|---|---|---|---|
| Ana Georgescu | (53) | 6/6 | 213 | 0 | 90 |
| Andrei Ionescu | (58) | 5/6, 6/6 | 204, 4 | 0 | 77.5 |
| Cristian Neagu | 80 | 5/6, platform, platform, 6/6 | 112, 88, 0 | 0 | 72.5 |
| Darius Stan | 207 | 5/6, 6/6 | 207 | 0 | 70 |
| Ioana Popescu | 144.5 | 6/6 | 39, 37, 61, 41, 4 | 0 | 77.5 |
| Sofia Martins | 152 | 4/6, 6/6 | 38, 40, 45, 32, 48 | 1 | 65 |

### Findings (to check against the scenario before any is repaired)

1. The flat sensor of S5 is the lab's one real trap, and it works: four of six had a first run
   that failed on it (`no-false-pick` for Cristian, Darius, Sofia; `sensor-health` for Andrei)
   with the host suite green. Two of them ask that the statement say outright that a station
   whose `health.ok` is false must not send a PICK. Decide whether that sentence gives the
   trap away; if it stays out, the host suite should have a case for it.
2. `sensor-health` words its rule as "S5 bit0=0 within 10 s" and fails a firmware at the 2 s
   heartbeat when the flag waits for the full 5 s window (Andrei, 12 minutes). The message
   and the rule do not agree: a check defect.
3. The evidence of a false pick (`ratio_at_trigger=2.66`, `consecutive_ge_4.0=0`) names fields
   the statement never explains (Sofia needed hint 4; Cristian asks which sample caused it).
4. The detector's confirmation rule `n - 1 - pending_n >= QN_STA_SAMPLES` does not say whether
   `n` counts the current sample (Ana, Ioana, Darius: 3 to 20 minutes each). One worked index
   example would settle it.
5. The comment on `drift_ppm_x1000` mixes ns/s, ppm and ppm x 1000 (Ana, Cristian, Ioana).
6. The twin did not start twice in a row for Cristian ("exit 255 after two minutes each").
   That is the platform: runs released together took each other's room in the namespace
   (repaired in `lab-remote` at 15:00 the same day). The harness did not charge those runs.
7. Realism, for the instructor notes: the radio hub delivers bytes at once while air time is
   charged at 9,600 baud (Ana, Andrei). Ana also reports that `pending_sf` in `struct qn_retx`
   is 8 bits wide and wraps after 51.2 s of superframes: check that claim.
8. "Error messages" is rated 2 of 5 by four of six; "learning" 4 or 5 by all six.

Twin waits after persona runs were given priority in the queue (14:10): 31 to 318 s per
session, against 1,065 to 1,924 s per run before it.
