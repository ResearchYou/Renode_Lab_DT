# Journal of Sofia Martins

## Block 1, start (~min 0)
Read problem.md and renode/README.md. The task is in two stubs: transact.c and sched.c.
I ran `check` (firmware/tests/run.sh): modbus and control pass; test_master has 14 failures
(silence retries, bad CRC, busy, poll table, alarm write, outage).

Wording I noted:
- "Retry chain: ... less than 250 ms apart" in the glossary, but rule 3 says "50..200 ms from
  one to the next". I will follow rule 3; the topic list for hints also says 50 to 200 ms is
  measured from request to request. T3.5 = 2.0 ms (defined). "F1..F16" are fault ids.
- "an offline unit is asked at least once a second" - "at least once a second" means probe
  period <= 1 s, and the check says probes at most 1.2 s apart.
- "The periods hold on average over the run: an action that starts late must not push all
  later ones back. Missed polls are not caught up in a burst." So I should keep a next-due
  grid per item, advancing due_us by period (or to now+period if behind) rather than
  now+period after the action finishes.

Equations for the schedule: tank and analyzer T=0.2 s, VFD 0.5 s, dose 1.0 s, HMI 1.0 s.
Alarm change must make HMI due by min(current due, now + 0.2 s).

Transaction timing: devices answer 5..20 ms; choose reply wait 30 ms. A retry request-to-
request gap = wait(30 ms) + delay + T3.5(2 ms). To be in 50..200 ms choose delay 50 ms ->
about 82 ms. For busy, answer arrives after ~15 ms, then sleep 50 ms -> request-to-request
about 67 ms (rule says 50 ms after the busy answer).

Next: code mb_transact.

## Block 1, check 2 (~min 26)
Doing: wrote mb_transact with max 3 requests, 30 ms reply wait, 50 ms retry gap, busy
re-asked without counting toward the three, valid() refusal retried, and after the third
failure sched_offline(unit). Typed 40 lines this block, so the harness says it costs 26.7
minutes of my session.
Expect: test_bad_frames and test_busy pass; test_silence still partly fails because
sched_offline() in sched.c is still a stub.
Result: exactly that. test_bad_frames PASS, test_busy PASS, test_silence fails on
sched_offline and alarm bit 0 (expected, those are TODO 4). test_master now 10 failures,
all in sched.c.
Feeling: confidence 3/5, frustration 2/5. My transaction timing arithmetic matches the fake
bus timestamps (82 ms timeout case, 67 ms bad-CRC/busy case). I am not sure yet whether
"at least once a second" for probes means minimum frequency or maximum period; the check
says gap <= 1.2 s.
Next: implement sched_offline / sched_online_again and the due-time schedule, in the next
block to stay within the typing allowance.

## Block 2, check 3 (~min 64)
Doing: implemented sched_offline/sched_online_again (offline flag, analyzer valid cleared,
sched_alarm_bits), sched_alarm_changed (HMI due = min(due, now+100 ms)), and the grid
schedule: initial due offsets 0/100/250/350/450 ms for tank/analyzer/VFD/dose/HMI, each
item advances due by its period (1 s when offline), skipping missed periods so no burst.
Typed 56 lines this block -> harness says 37.3 minutes cost.
Expect: all host tests pass (they did). Then a twin run should fix the listed failures
(response-timeout, offline-detected, poll-coverage, etc.).
Result: test_master all pass.
Feeling: confidence 3/5, frustration 2/5. The host tests use a fake bus and I worry the
real timing (T3.5 waits, Renode latency) could make retries or polls later than the fake
numbers.
Next: run twin and read the failing check details if any.

## Block 2, twin run 1 (~min 64, end)
Doing: ran the twin with the seed/draw printed: AQL_SEED=2025274720, PHASE_MS=112,
LEVEL0=1545, STORM_MS=16980, BACK=492, BACK2=191.
Expect: the bus checks pass; not completely sure about timing margins.
Result: 47/47 points, all checks PASS, exit 0. response-timeout min/max spacing 82 ms,
longest probe wait 837 ms; corrupt frame rejected and re-polled 53 ms later; busy retried
50 ms later, setpoint applied 84 ms after last busy; noise resync 63 ms; hmi mean gap 0.80 s.
Feeling: confidence 5/5, relief 4/5. I checked the arithmetic on paper (30 ms wait + 50 ms
sleep + 2 ms T3.5 = 82 ms) and the report's 82 ms matches exactly. I still find the
glossary's "less than 250 ms" vs rule's "50..200 ms" confusing; I followed the rule.
Next: session passed on the first twin run; ready for feedback.

