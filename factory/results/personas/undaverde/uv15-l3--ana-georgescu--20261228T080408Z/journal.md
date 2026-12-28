# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once and skimmed level 2 control.c/frame.c/seq.c.
Doing: plan_decode first. Requirements: type PLAN, len 12, main < cycle, big-endian cycle/main/offsets, cross = cycle - main - 2*300 - 2*100 = cycle - main - 800.
Notes on starter: control.c is a 1 ms uv_sleep_until_ms loop, not Zephyr timers/k_work, but it is the given level 2 shape and uv_sleep_until_ms presumably blocks. Renode only described, no device tree/boards visible beyond overlay. seq_aspects already has PH_PREEMPT_G and waits/align phases, clearly intended hooks.
Realism: 1 ms software loop for a traffic controller on Zephyr is unusual (I'd use k_timer/k_work or hardware compare); no watchdog mention; bus RX ring 256 bytes may overflow under garbage frames if not drained every ms, but okay at these rates. PREEMPT payload has no direction/vehicle id, only group; fine for lab.
Expect: host test for PLAN passes after plan_decode.
Next: implement plan_decode, run check.
Result: plan_decode written (20 lines), `check` compiles native tests: 10 cases, 0 failed.
Then wrote level 3 control logic in control.c: PLAN pending applied at cycle boundary (AR_CROSS->WAIT_ALIGN, or directly during startup/align/preempt holding); PREEMPT cuts current green only after CUT_GREEN_MS, goes through yellow/all-red, waits for any running pedestrian walk+clearance (holds AR until ped done), enters PH_PREEMPT_G; RELEASE goes through yellow/all-red to WAIT_ALIGN and next grid. Pending pedestrian requests deferred while preempt held. Typing total 112 lines this block (~27.5 min).
Feeling: confident 4/5. Unverified compile/run; likely edge issues around grid timing and ped hold.
Next: block 2 run twin and inspect report.

## Block 2, run 1 (~min 28)
Ran twin seed 2126652695. Build/pure 85/85 pass; all level3 checks pass except pedestrian: controllers 0 and 3 show 3 walks for 4 presses. Score 36/39. Plan-change 0.367 of allowed, preemption green at 1207 ms, recovery 0.469.
Diagnosis: seq_step returns consume=1 when AR_MAIN would go to PH_G_CROSS, but my intercept redirects that transition to WAIT_ALIGN or PH_PREEMPT_G; the following ped-start code then consumes the pending press and sets ped=WALK while seq_aspects for WAIT_ALIGN/PH_PREEMPT_G shows PED_R, so the walk is invisible/counted lost. Fix: clear consume whenever next is redirected, and while holding AR for ped.
Expect: all four presses produce walks; score 39/39.
Next: edit, rerun twin.
Result: run 2 seed 2091008337: all 19 checks PASS, 39/39, 17/17 task checks. Pedestrian walk max delay 0.131 cycles, walk dev 0.80 ms, clearance dev 1.00 ms. Plan change 0.818 of allowed two cycles; preemption green 1105 ms, recovery 0.517 of allowed.
Feeling: satisfied 5/5. Root cause was exactly the consume flag: seq_step's consume edge was fired on a transition I redirected away from G_CROSS, so the pending press was silently "served" on PED_R. Everything else held across a new seed.
Mentor notes for the lab:
- What students will struggle with: sequence/pedestrian consume side effect when adding plan-change or preemption redirections; the PED_R aspect of PH_PREEMPT_G makes it easy to swallow presses. Also holding a running pedestrian clearance across Y/AR and waiting for ped==NONE before PH_PREEMPT_G.
- Realism: 1 ms poll loop via uv_sleep_until_ms is unlike production Zephyr (k_timer/k_work, hardware output compare); SysTick-based sleep is okay for a teaching lab. RS-485 packet framing has no escaping/inter-byte timeout beyond 50 ms, fine here. PREEMPT has only group, no vehicle id/priority or acknowledgment, and no manual/emergency override timeout; fine for the exercise. Good that seq_aspects already reserves PREEMPT_G and WAIT_ALIGN.
- Plan-change boundary locked to old AR_CROSS->MAIN; worst case old cycle + new cycle could exceed "two new cycles" if new cycle is much shorter than old, though on this seed 0.818. The brief's two-cycle rationale assumes comparable cycles.
Next: session passed; write feedback.json.

