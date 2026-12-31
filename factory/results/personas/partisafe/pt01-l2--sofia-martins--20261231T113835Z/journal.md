# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and renode/README.md carefully. This is level 2 of PartiSafe.
Undefined/unclear abbreviations I noted: MPU (Memory Protection Unit, from problem),
MMFAR (faulting address register), RTOS not used here, "toctou" (time-of-check-to-time-of-use,
I guessed from the job description: result changes after the signal), "kobj" (kernel object),
"QUAR" (quarantine status). "PartiBench" is described in renode README.

Maths I wrote down for `ps_after_fault`:
A fault at time t counts with the two previous faults since the last release.
Quarantine when (third time) - (first of the last three times) <= 1000 ms.
So I keep the last two fault times in `h->at_ms[0]`, `h->at_ms[1]`, and `h->n`.
If n >= 2 and now - at_ms[0] <= 1000 -> return PS_QUARANTINE.
Otherwise shift: at_ms[0] = at_ms[1], at_ms[1] = now (or fill first slots).
Wait otherwise: choose 100 ms, inside 40..200 ms.
`ps_release` sets n = 0 (forgets previous faults).

The other pure functions look already implemented; I checked examples E1-E4 and E6 by hand.

Next: edit only ps_after_fault and ps_release, then run `check`.

## Block 1, after check (~min 18)
Doing: implemented ps_after_fault with last two times and 100 ms wait, ps_release resets n.
Expect: all host sample tests green.
Result: 37 cases, 37 passed, 0 failed. check exit code 0. Typing 16/60 lines this block.
Feeling: confidence 4/5, frustration 1/5. The pure part matches my equations.
Next block: supervisor.c for the level 2 TODOs (release/quarantine, deadline, range).
BLOCK DONE

## Block 2, before first twin run (~min 26)
Doing: edited supervisor.c. Added `quarantined` flag. Release job: ps_release, clear quarantine,
answer OK with the held command (keeps valve unchanged). Quarantined jobs answer QUAR without
starting plugin. Plugin wait is K_MSEC(70) deadline; on timeout abort and answer TIMEOUT.
Fault or timeout call ps_after_fault; if PS_QUARANTINE set flag, else sleep wait. Result outside
0..1000 answers REJECT without changing held command. Otherwise apply checked cmd and answer OK.
Expect: build, host-tests, unprivileged, honest, wall-write/read, report, held, backoff, deadline,
range, object, quarantine, once, heartbeat mostly green; uncertain about copy (toctou) and any
timing details.
Feeling: confidence 3/5, frustration 2/5; the C/threads plumbing is still new to me.
Next: run-twin.

## Block 2, after run-01 (~min 30)
Result: all 18 checks passed, 39/39 points, verdict pass. I was surprised the toctou/copy
check passed too: aborting the plugin thread before reading box->cmd and then range-checking
the single read value kept the changed 1800 off the valve.
Feeling: confidence 5/5, frustration 1/5. Relieved the plumbing worked first time.
Next: session done; write feedback.
BLOCK DONE

