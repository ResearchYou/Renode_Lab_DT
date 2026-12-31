# Journal of Ioana Popescu

## Block 1, start (~min 0)
Read problem statement once top to bottom. It is long and I had to slow down at the MPU and domain parts, but the TODO list at the end tells me where to start. I will do the two pure functions first (ps_after_fault and ps_release), then run check to see host-tests. I am not sure about the exact `struct ps_health` layout but the header shows `at_ms[3]` and `n`, so I will keep the fault times there.
Feeling: anxious 3/5, confidence 2/5.

## Block 1, check 1 (~min 8)
Doing: implemented fault history in ps_after_fault (third fault within 1000 ms returns PS_QUARANTINE, otherwise 80 ms wait) and ps_release resets n (source: problem.md "The pure functions" and test_pure.c). Also filled the supervisor TODOs: release job answers OK and clears quarantine, quarantined jobs answer QUAR without running the plugin, semaphore wait has a 70 ms deadline, timeout counts like a fault, out-of-range result answers REJECT without changing the held command.
Expect: host-tests green; first twin run shows whether the wall/domain catches the bad jobs.
Result: check passed 37/37. I am surprised it worked first try; the hard part is the twin.
Feeling: confidence 3/5, anxiety 3/5.
Next: run-twin to see the bench checks.

## Block 1, run 1 (~min 12)
Result: score 13/39. Almost every honest job answered TIMEOUT 0, and hang answered REJECT. Looking at bench.log, job 1 was answered 37 us after RUN (it had actually finished) and job 7 at 70 ms (it had timed out) but got REJECT. I see my mistake: in Zephyr k_sem_take returns 0 on success and -EAGAIN on timeout, so `!got` was backwards! I thought nonzero meant success.
Doing: changed condition to `own.faulted || got != 0`.
Expect: honest jobs now OK, hang/late TIMEOUT, range REJECT, and quarantine no longer triggered by fake timeouts.
Feeling: embarrassed but relieved, confidence 4/5, frustration 2/5.

## Block 1, run 2 (~min 18)
Result: 39/39 points, all 18 checks green! I did not need any hint. The fix was one character-ish line in the condition. It is a bit scary how one inverted return-value check broke 10 checks at once, and I only understood it by reading bench.log and the timestamps (37 us vs 70 ms).
Feeling: happy and relieved, confidence 4/5, frustration 1/5.
Next: write feedback and finish.

BLOCK DONE

