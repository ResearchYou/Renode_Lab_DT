# Journal of Cristian Neagu

## Block 1, run 1 (~min 3)
Doing: filled in the pure functions from the statement's worked examples (commutation table, rpm = 5e6/max(period,since), simple PI with integral and clamp) and a 1 ms tick that reads the command, runs the law and commutates on Hall edges.
Expect: host tests green, then simulation mostly runs; speed law probably needs tuning.
Result: host suite was all stub before; now rerunning.
Feeling: confidence 3/5, frustration 1/5. Straightforward pattern-match, let's see the report.
Result: host tests all 16 pass and simulation runs; speed, stop, idle, no-start pass. Two red: commutation wrong pattern 1094 us and overshoot 9.04%.
Fix 1: added sc_bridge_off before sc_bridge, bumped Kp to 50 -> overshoot passed on next seed (seed varies), commutation still ~1091 us.
Fix 2: guessed the wrong pattern was the up-to-1 ms bridge-on after a stop command; reduced tick to 100 us and divided control law to still run once per ms. Commutation now passes, but overshoot failed 19% on this seed (maybe different seed / timing change). Introduced divider for 1 ms law; ready to rerun next block.
Feeling: confidence 3/5, frustration 2/5. So close, just overshoot left.
BLOCK DONE

## Block 2 (~min 34)
Doing: kept the 1 ms control divider after the 100 us polling change; stopped resetting the PI integral on a new nonzero command (only reset on stop) to fix the slow raised-command response (speed-band).
Result: speed-band and overshoot passed; commutation failed again on a different seed (1253 us wrong pattern). Looks like a race between the main loop reading sc_hall/commutating and the Hall interrupt firing mid-update.
Fix: wrapped the commutate+sc_bridge update in irq_lock/irq_unlock in both the main loop and the Hall callback.
Result: all 10 checks pass, 16/16 points. Done, leaderboard points secured.
Feeling: confidence 5/5, relief. The loop was quick once the simulator report pointed at the right check; seed-to-seed variation made tuning annoying.

