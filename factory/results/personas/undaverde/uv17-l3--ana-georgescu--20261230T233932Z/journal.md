# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the problem and the level 2 code. Plan: implement plan_decode first, then PLAN tacking at the AR_CROSS->G_MAIN boundary with a WAIT_ALIGN onto the new grid, then PREEMPT/RELEASE with a proper yellow/all-red handoff and re-alignment. Noted the given seq_aspects ignores ped_mode in PH_PREEMPT_G; will fix that so a running pedestrian phase is not cut to red. Also noticed seq_aspects lacks an explicit PH_AR_MAIN case (falls to all-red), fine while no ped is active there.

## Block 1, run 1 (~min 28)
Doing: plan_decode implemented; PLAN stored and applied at AR_CROSS->G_MAIN boundary with WAIT_ALIGN onto the new grid; PREEMPT/RELEASE state with CUT_GREEN_MS handoff through yellow/all-red, holding AR_CROSS while ped clearance finishes for MAIN preemption, and re-align after release. Host tests pass 10/10.
Expect: run completes; plan-change and preemption should pass or point at my logic.
Result: passed 39/39 on the first twin run, host tests 85/85. Preemption green in 1541 ms (limit 2500), back on grid in 0.475 of the two cycles. New plan in 0.766 of the two cycles allowed. No hints needed.
Notes for mentors: the starter's seq_aspects ignored ped_mode in PH_PREEMPT_G, so a running pedestrian phase would be cut to red if you naively enter preemption; also PH_AR_MAIN/WAIT_ALIGN fall through to default all-red with PED_R. The realistic hardware caveat: the twin's bus/interrupt timing is very clean; on real nRF52/STM32 with RS-485 the byte-gap reassembly and 1 ms polling loop would need DMA/UART idle-line handling and the lamp port write is not glitch-free unless you use a shadow register. Also the reference CPU time is high (204.9 s of 250 s budget here), mostly the 1 ms busy polling wakeups; students should know that tight a margin.
Feeling: confidence 5/5, frustration 1/5. Clean task, one shot.

BLOCK DONE

