# Journal of Cristian Neagu

## Block 1, start (~min 0)
2 a.m., pizza, leaderboard. Skimmed problem.md once, not rereading. Opened main.c and quakenet.c, saw the TODOs. Plan: do the short ones first (isr, health, sync), then run to see what the report says. Copying the struct fields and comments is enough to start.

## Block 1, run 1 (~min 12)
Doing: wrote accel_isr (drain COUNT loop, timestamp from sample_index), qn_health_step (5 s window, subtract mean, ok = rms >= 0.05), qn_sync_on_beacon/now (offset + least-squares drift over last 8 beacons). Left detector and serve_slot for next.
Expect: build passes, maybe native-tests still red on detector/retx, report will tell.
Result: build OK, only no-false-pick green, 2/11. First red check: "S1 no HEARTBEAT" — of course, serve_slot is still a stub, so nothing gets sent even if sync works. Logs show only the boot line, no ST lines at all? Hmm, maybe logs truncated or nothing logged. Report says "no HEARTBEAT after sync" so it doesn't even know if sync worked.
Feeling: confidence 3/5, frustration 2/5. Long 3-4 min wait for a predictable fail, dar asta e.
Next: implement serve_slot + retx and the detector, then rerun.
BLOCK DONE

## Block 2, pre-run (~min 35)
Doing: filled in serve_slot (sleep to slot, PICK/retransmit/heartbeat), qn_retx_on_ack/on_sent (pending bit, max 3 retries, same seq), and qn_detector_step (STA/LTA circular windows, ratio 4, confirmation of a few samples so one noisy sample is not enough, pick = trigger - 25).
Expect: heartbeat-rate and sync-accuracy should go green, sensor-health too maybe; pick may be red if detector tuning is off.
Result: `check` native tests 30/30 pass. Twin run: 6/11, 3 checks green (heartbeat, sync max 281us, health) and retransmit PASS too! Only the detector is wrong: early false picks from noise at t=12s (S5 flat) and t=26s (S1), ratio around 3.9 despite 3-sample confirmation. Because real P arrives ~37s and event_picked latches on the first false trigger, S1's real pick is lost.
Feeling: confidence 4/5, frustration 2/5. Good progress, only detector tuning left and it's mostly green. Observatie: 3 samples is too little for correlated band-passed noise.
Next: require a longer consecutive run above 4.0 before confirming (maybe 10 samples), reset pending if it drops below 4. Then check and rerun.
BLOCK DONE

## Block 3, pre-run (~min 80)
Doing: detector confirmation now needs ratio >= 4.0 for 10 consecutive samples; pending resets if ratio drops below 4.0 in that run. Also skip detector on unhealthy sensor (S5) so flat line can never pick.
Expect: no early noise picks, real P trigger still within test window, S5 quiet, pick-accuracy green.
Result: S5 fixed (no pick), but S1 still false-picks at 26.05s with ratio 3.95 held for 10 samples. So the noise fluctuation is longer than 100 ms. Everything else still green 6/11.
Feeling: confidence 4/5, frustration 3/5. Same single red check, S1 false pick steals its real pick.
Next: extend confirmation to 30 samples (0.3 s), check native tests then rerun.

## Block 3, run 5 (~min 90)
Doing: 30 samples still false-picked S1 at 26.05s (ratio held >=4 the whole 0.3 s). Bumped confirmation to 100 samples (1 s).
Expect: false fluctuation dies before 1 s, real P stays above ratio for the full second; pick times still from first crossing so accuracy unchanged. Native tests still pass.
Result: ALL PASS 11/11, 6/6 checks! Pick errors +70, +27, +7, +25, +82 ms all inside 100 ms, sync max 281 us, retransmit intact.
Feeling: confidence 5/5, frustration 0/5. 1 s confirmation was the fix; false noise at S1 lasted over 0.3 s. Leaderboard points secured, no hints needed. Time for pizza.
Next: none, done.
BLOCK DONE

