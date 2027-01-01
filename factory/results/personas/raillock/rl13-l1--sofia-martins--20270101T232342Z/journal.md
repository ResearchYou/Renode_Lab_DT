# Journal of Sofia Martins

## Block 1, minute 0 — first look at the statement
Read problem.md and renode/README.md. Wrote out what the eight routes own as bit masks, the
same arithmetic I would do for the transfer function before coding:
- 1 (T1,M)=0110=6, 2 (T1,L)=1010=10, 3 (T2,M)=10100=20, 4 (T2,L)=11000=24,
  5/6 (T1,AW)=000011=3, 7/8 (T2,AE)=110000=48.
- Points: P1 normal for 1,5; P1 reverse for 2,6; P2 normal for 3,7; P2 reverse for 4,8.
Abbreviations I looked up: TC=track circuit, DET=detection, SIG=signal, REQ/ANS=request/answer,
LOCKS=panel bits, AW/AE/T1/T2/M/L section names. Not fully defined in the statement:
"SW", "SE", "M1", "L1", "M2", "L2" (they are signal names, only clear from the diagram),
"PFAULT"/"PDROP"/"FLICKER" (mentioned in renode README, never defined), "near miss",
"900 ms after proof allowed under Free" (Free is not a heading I can find).
Doing: first step of "Where to start": the four pure functions in rl_pure.c.
Expect: host tests pass.
Result: 24 passed, 0 failed. Used 31 typed lines, block cost 20.7 min (slightly over the
20-minute pace, the check told me).
Feeling: confidence 4/5, frustration 1/5. The truth table was clear, but the statement has
several abbreviations (SW/SE/M1/L1/M2/L2, PFAULT/PDROP/FLICKER) that it never defines.
Next: read the access structure of rl_scan in raillock.c and write the start of the state
machine: accept/refuse and panel bits first, as the "Where to start" list suggests.

## Block 2, minute 21 — state machine design
Doing: wrote the logic on paper before coding (as usual). State per route r=1..8:
held[r], passed[r] (first section was occupied since request), last_occ[r] (last section
seen occupied), det_seen[r] (needed detection arrived once, stops the 6 s timeout),
driving[r], drive_start[r], req_n[r]. lock_mask = OR of own_mask[r] over held routes.
Order inside one scan: free_mask -> request -> drives/timeouts -> first/last occupancy ->
release -> recompute signals -> write LOCKS if changed.
Formulas: accept iff r valid, admits(r,free_mask), and no held q with conflict(q,r);
green(r) = held[r] && !passed[r] && aspect(...); release if last_occ && tc(last)==1;
failure if drive on && !det_seen && now-drive_start >= 6 000 000 us.
Ambiguity I will watch: "never drive a locked point" (R12) — the reference drives P1 right
after route 1 locks T1, so I read "locked" as locked by *another* route.
This block: tables, state variables, rl_start, scan skeleton with free_mask only.
Expect: not runnable yet (request/drives not written); I will not call run-twin yet.
Result: tables, state variables, rl_start and the free_mask loop are in raillock.c. No run.
Feeling: confidence 3/5. The state logic is clear in equations but I still find C pointer
syntax and the pin/register plumbing fiddly; I keep checking the prototype order in rl.h.
Next: write the request handling (admits/conflict check, accept/refuse, panel bits, start
drive + 6 s timer).

## Block 3, minute 41 — request handling
Doing: inserted the request block in rl_scan after free_mask: ignore an already answered
request id (have_last_ans/last_ans_n), refuse unless route 1..8, admits, no held conflict,
point not being driven for another route, not already held; on accept set held, panel mask,
answer RL_ACCEPTED, and for each needed point either mark det_seen if already detected in
that position or turn the drive on (direction argument n==2) and record drive_start=now.
Expect: still not runnable until drives and release are written.
Ambiguity: the statement says a request is answered "in the look that sees it". I answer
accepted/refused in the same look; the RL_FAILED is a later update of the same request n.
Result: request block written. Typing-left says 45 lines -> this block costs 30 min because
my formatting is long (each brace on its own line). No twin run yet.
Feeling: confidence 3/5, frustration 2/5. The logic feels right but I am not sure about the
"busy point" condition: all routes using the same point share T1 or T2 anyway, so it seems
redundant with conflict.
Next: drives off on detection and the 6 s failure, then signals and release.

## Block 4, minute 71 — point drives and the 6 s timeout
Doing: for each driving route: if the needed detection reads 1, drive off and det_seen=1;
else if the point's track circuit is occupied (0), drive off as a guard against a near miss;
else if now - drive_start >= RL_TIMEOUT_US (6.0 s), drive off, answer RL_FAILED with the same
request number req_n[r], drop held[r], clear its panel bit and turn its signal red.
Expect: no run yet; signals/release still missing.
Equation check: timeout is only from "turn drive on" and only while det_seen==0 (R1), so
once det_seen the failure branch can never trigger.
Result: drive/timeout loop written, 28 typed lines -> 20 min.
Feeling: confidence 3/5, frustration 2/5. I worry about the failure timing window: 6.0 to
6.1 s from DRIVE on, and my scan is every 10 ms so I should land at 6.00-6.01 s. I also
wonder whether a detection loss later should restart the drive (I decided no for now).
Next: first/last section occupancy, release, signals and LOCKS write, then first run.

## Block 5, minute 91 — release and signals
Doing: loop over held routes: if first section occupied -> passed=1 (signal will stay red);
if last section occupied -> last_occ=1; if last_occ && last section free -> release route:
held=0, clear its panel bits, signal red. Then recompute each held route's signal:
want = held && !passed && rl_aspect(route, p1n,p1r,p2n,p2r,free_mask). Write green only on
change. Finally write LOCKS if lock_mask changed.
Expect: now it should compile and answer requests; first run next block.
Doubt I am noting: the statement's "Free: ... up to 900 ms after proof" refers to a section
or list item called "Free" that is not in the statement I was given.
Result: 37 typed lines -> 24.7 min. check (host suite only) still 24/24, exit 0; it does
not seem to compile raillock.c, so the target code is still untested.
Feeling: confidence 3/5, curiosity 4/5. Code is complete enough for a first run.
Next: first run-twin to see build and the report.

## Block 6, minute 115 — first twin run
Doing: run-twin with the complete first version.
Expect: build should pass, host-tests green; answers/lock/aspect/grant/points/release/safety
may show my mistakes.
Feeling: confidence 3/5, nervousness 4/5.
Result: build passed, host-tests 1377/1377, run reached 122.0 s, busy 0.0023, and all run
checks passed: 24 of 24 points, 11/11 checks, verdict pass on the first twin run.
Feeling: confidence 5/5, relief 5/5, surprise 4/5. I had expected at least one failure on
release or timing; the equations carried over directly.
Next: write feedback.json as the harness asks.