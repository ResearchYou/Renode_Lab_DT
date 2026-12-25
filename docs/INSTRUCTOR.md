# AquaLine for the instructor

What the grader looks at, who can write it, how far each limit is from a correct solution, and what
to expect from a class. Rules are in [the statement](../ide/problem/problem.md), the plant and the fault plan in
[SCENARIO.md](SCENARIO.md), wrong solutions in [the mutants](../trusted/mutations/README.md) and
[the red team trees](../redteam/README.md).

Every number here comes from the host twin (`tests/host_twin`), which compiles the same C as the
image. **No Renode run of this grader exists yet.**

## Evidence: who writes it

The PLC is node n0. n1 to n5 are trusted machines: each has its own copy of the plant and its own
log. The PLC has one wire to them, the bus, and cannot write their logs or memory.

| Check | Evidence | Can the participant's code write or alter it? |
|---|---|---|
| `native-tests` | answers of `modbus.c` to `trusted/native_test/suite.py`, judged by the kit's hostjudge against the suite's own Modbus model; some cases are drawn per run | No. Their code gives answers, never the verdict; its exit code and output count for nothing |
| `build` | exit code of `west build`, the ELF fetched out of the sandbox | No. No ELF, no pass; the ELF is only loaded by Renode |
| `trusted-inputs` | SHA-256 of harness, scripts and field node before and after | No. The build runs as another user without write access |
| `run-completes` | `renode.json` (how Renode ended, processor seconds, end marker with a random word), last own `STATE` line of n1 to n5 | No. It can end the run early, and fails then |
| `crc-valid`, `frame-gap`, `bus-utilization` | n5 `FRAME` lines: every byte on the bus with its time | Only by what it really sends |
| `poll-coverage`, `poll-period`, `response-timeout`, `noise-resync` | n5 `FRAME`, sender from n1..n5 `SENT` | Only by what it really sends |
| `register-map` | the same; a frame that no node logged as sent and that is no request fails the check | No. A forged answer is what it finds |
| `hmi-heartbeat`, `offline-detected`, `alarm-word` | n5 `APPLY`: the words the HMI took; truth is n1 `STATE` | It writes the words, that is the task; it cannot write the truth they are compared with |
| `scada-mirror` | n5 `APPLY` against the answers that n1..n4 logged as sent, and n1 `STATE` | The same |
| `corrupt-frame-rejected`, `busy-retry` | n1 and n2 `SENT` and `FAULT` lines, n5 `FRAME` | Only by what it really sends |
| `level-band`, `chlorine-band`, `pump-cycling`, `pump-overtemp`, `level-invalid-hold` | n1 `STATE`: tank, true chlorine, pump | Only through the actuators, which is the task |
| `level-hysteresis` | n1 `STATE` and the VFD's own `APPLY` lines | The same |
| `turbidity-interlock`, `interlock-invalid` | valve writes the plant applied (n3), n1 `STATE` | The same |
| `failsafe-dose`, `dose-response`, `dose-clamp`, `dose-antiwindup` | dose writes on the bus (n5) and the dose in n1 `STATE` | The same |

**Forgeable checks: 0 of 30.** In image `aql15` three were, and one hole reached all of them:

- `native-tests` believed the exit code of a program linked with the participant's code. Now the suite
  runs outside it.
- `scada-mirror` and `register-map` took a frame for a device's answer because of its shape
  (`redteam/forged_reply` passed). Now the node must have logged that it sent it.
- Root wrote the host test log into a directory the participant's build could write, so a symlink
  there could aim that write at any file. Now root writes only in its own directory.

What is left, and is no forgery:

- A firmware that crashes Renode itself makes the run **void** (exit 3), never passed: nothing shows
  whose fault it was. Read the source before you repeat a run that is void twice.
- A firmware that floods the bus, stops a node or uses up the processor budget fails `run-completes`.
  The budget is 900 processor seconds of Renode. The reference used 209 to 301 in 31 runs, the persona
  solutions 203 to 280 in 23, so an honest solution has a factor of three.
- A PLC that plays back a recording by the clock (`redteam/open_loop`) passes about one seed in
  a hundred (10 of 1001 draws on the twin). A second seed settles a doubt.

## Limits and margins

Reference on the host twin, 500 seeds (start level, storm and phase drawn) and all 252 phases. The
margin is the distance from the worst reference run to the limit, as a share of the limit or of the
allowed range. Below 25 % is flagged. In every flagged row the limit follows from numbers in the
statement, so the limit stays and the worst case is the sum of what the statement allows.

| Check | Requirement in the statement | Reference, worst | Margin | |
|---|---|---|---|---|
| `poll-period` p95 | at most 260 ms | 225 / 234 ms (u3 / u4) | 10 % of 260; 43 % of the 60 ms over the period | flag 1 |
| `poll-period` median | 200 ms within 10 % | 200 ms | 100 % of the tolerance | |
| `poll-coverage` | 90 % of the scheduled requests | 95 % | half of the 10 % | |
| `poll-coverage` at the end | units 3 and 4 read in the last 0.5 s | 0.19 s before it | 62 % | |
| `hmi-heartbeat` | mean gap at most 1.15 s | 0.68 s | 41 % | |
| `response-timeout` retries | 50..200 ms | 162 ms | 25 % of the range | |
| `response-timeout` probes | at most 1.2 s | 1.002 s | 16 % | flag 2 |
| `corrupt-frame-rejected` | asked again within 300 ms | 64 ms | 79 % | |
| `offline-detected` set | within 1 s | 871 ms | 13 % | flag 3 |
| `offline-detected` clear | within 1.5 s | 1196 ms | 20 % | flag 4 |
| `busy-retry` | 50 ms later or more | 60 ms | 20 % | flag 5 |
| `busy-retry` applied | within 1.0 s | 95 ms | 90 % | |
| `noise-resync` | within 500 ms | 117 ms | 77 % | |
| `bus-utilization` | less than 50 % | 18.5 % | 63 % | |
| `level-band` | 800..2200 mm | 970..1893 mm | 170 mm and 307 mm of the 400 mm from switch point to limit: 42 %, 77 % | |
| `level-hysteresis` reaction | 1.0 s | 0.5 s | 50 % | |
| `chlorine-band` share | 82 % of the time after 8 s | 87 % | 28 % | share of the time allowed outside |
| `chlorine-band` low | never below 0.20 for more than 2 s | 1.6 s | 20 % | note 8 |
| `chlorine-band` settled | 0.80 within 0.02 | 0.79 and 0.81 | 50 % | |
| `dose-response` | 16 mL/h more in 10 s | 23 mL/h | 43 % | note 7 |
| `dose-antiwindup` | 22 mL/h within 0.7 s | 34 mL/h | 35 %; without anti-windup 10..12 | |
| `turbidity-interlock` | closed within 500 ms | 33 ms | 93 % | |
| `alarm-word` | within 1.0 s | 0.8 s | 20 % | flag 6 |
| `pump-overtemp` | off within 1.0 s | 0.05 s | 95 % | |
| `failsafe-dose` | within 1.0 s | 0.7 s | 30 % | |
| `failsafe-dose` after F10 | 190 + 8 x error within 1 mL/h | 0.48 mL/h (rounding) | 52 % | |
| `pump-cycling` | at most 6 starts | 4 | 33 % | |

1. A poll may wait for up to three exchanges of 20 ms queued before it: 200 + 60 = 260 ms.
2. The statement asks for a probe every 1 s; 1.2 s is that plus one 200 ms poll period.
3. Worst case of a PLC that uses all it is given: 200 ms to the next poll, three requests 200 ms apart,
   200 ms for the alarm write: 1000 ms.
4. 1.2 s to the next probe, 0.2 s for the alarm write, 0.1 s for the exchanges: 1.5 s.
5. A lower bound the statement gives as a number. Waiting longer is free: up to 1.0 s is allowed.
6. 0.5 s to the next poll of unit 1, 0.1 s for the exchanges, 0.2 s for the alarm write: 0.8 s, for a
   PLC that keeps the given poll table.
7. Half the Ki gives 14, so a lower limit would let it pass. The rise follows from the gains, below.

8. The over-report of F7 empties the clearwell of chlorine on purpose; the fail-safe dose of F2 ends it at 9.6 s.
   No reading before that can make a correct PI dose more.

`dose-response` and `dose-antiwindup` follow from the gains the statement gives. Response: the
readings of 0.50, 0.20 and 0.47 mg/L for 1, 2 and 1 s make 12 x 1.83 + 8 x 0.33 = 25 mL/h, and the
check asks for two thirds. A P part alone gives 5, half the Ki gives 14.

The same numbers in Renode, from the 33 passing reference runs of image `aql15` on disk (older stimuli, no
drawn level or storm): p95 230 / 231 ms, retries 162 ms, bit 0 set after 840 ms, busy 60 ms, resync
104 ms, bus 18.2 %, dose rise 22 mL/h, valve 156 ms, settled 0.78. The twin's worst cases are as bad
or worse except for the dose rise (23) and the valve (33 ms).

Tightest limits that a second, independently written level 2 solution still passes: level reaction
0.2 s, overtemp 0.4 s, alarm word 0.6 s, fail-safe 0.3 s.

Checks that still rest on one event of the run: `turbidity-interlock` (one storm, its start
drawn), `level-invalid-hold` (one window), `noise-resync` (one burst), `busy-retry` (one write).
`corrupt-frame-rejected` and `pump-overtemp` have two.

## Size of the task

Changed lines from the starter, code without blank lines and comments in brackets:

| Level | File | Reference | Another solution |
|---|---|---|---|
| 1, control functions | `src/control.c` | +125 / -24 (118) | +72 / -11 (47), a persona's |
| 2, bus master | `src/transact.c`, `src/sched.c` | +267 / -54 (213) | 150 (133), `tests/host_twin/level2_alt` |

Level 1 is at its ceiling: the statement gives the numbers and 47 lines are enough. Use it for a
two-hour lab. Level 2 (`--build-arg LEVEL=2`) gives the control functions and asks for retries,
time-outs, the poll table and offline tracking from the timing rules.

`LAB_LEVEL=core` leaves F1, F3 and F5 out, and `corrupt-frame-rejected`, `busy-retry` and
`noise-resync` with them.

## What the starter fails

- Level 1 (18 of 30 pass): `level-band`, `level-hysteresis`, `level-invalid-hold`, `pump-overtemp`,
  `chlorine-band`, `dose-response`, `dose-clamp`, `dose-antiwindup`, `failsafe-dose`,
  `turbidity-interlock`, `interlock-invalid`, `alarm-word`.
- Level 2 (19 of 30 pass, 20 or 21 on some draws): `poll-coverage`, `poll-period`,
  `response-timeout`, `corrupt-frame-rejected`, `offline-detected`, `scada-mirror`, `chlorine-band`,
  `failsafe-dose`, `alarm-word`; `busy-retry` and `interlock-invalid` depend on the draw.

## Where people lose time

- The integrator starts at 0 instead of 190 mL/h: chlorine dips below 0.50.
- The valve opens on the first reading below 2.00 NTU, or the 2 s run on through invalid readings.
- `out->alarms = 0` drops the scheduler's bits 0, 5 and 6.
- `sched_alarm_changed()` is not called: the alarm arrives with the next 1 s write.

## A run

`AQL_SEED` draws phase, start level, storm and the reading of F16; the entrypoint prints all of them and replays them. The
order is the kit's: trusted build, participant's build and suite in the sandbox, comparison of the
grader's files, draw, Renode, verdict. Exit 0 passed, 1 failed, 3 void: the platform failed and
nothing is said about the firmware. After a red build or suite there is no run and the other checks are
"not run".
