# Journal of Andrei Ionescu

## Block 1, before run 1 (~min 8)
Skimmed the starter: watch.c is level 1, hooks empty. Problem says level 2 is stack overflow, hang supervision, power-cut ring, silent death, with job ids 10..99 coming only through sw_job_begin/sw_job_end.

My design:
- One packed marker word per worker in store word 65+w: magic 0xA5, 16-bit sequence at job start, job id. Written in sw_job_begin, zeroed in sw_job_end. This costs one 523 us write each way, and gives boot both the unfinished job id and the sequence to compare against.
- Hang: one k_timer per worker, 80 ms one-shot, started at the end of sw_job_begin (after the store write, so the limit from body start is not eaten). Expiry writes kind 4 with the job id and halts CPU. Healthy max 36 ms, so 80 ms has margin below 100 ms even with 9 store writes.
- Stack overflow: reason K_ERR_STACK_CHK_FAIL -> kind 3, job from my RAM active_job[worker], pc/lr/code/context zero, esf may be NULL.
- Illegal/panic: job field now from active_job (actual id) instead of sw_job_current worker number; fallback to sw_job_current for level 1 build where hooks are no-op.
- Boot: scan markers; if active and newest valid seq <= job start seq, write kind 5 into sw_next_slot (torn slot first) before the boot frame. Pump stays off until ack because sequence > user base.

Source for record format/limits: problem.md. Source for Zephyr k_timer: guessed from kernel API, will see if compiler agrees.
Expect: build maybe complains about a timer symbol or enum; otherwise some checks pass, maybe timing needs tuning.
Feeling: confidence 3/5, frustration 2/5 (Zephyr API guessing).
Next: compile with run-twin.

## Block 1, run 1 (~min 22)
Doing: wrote the level 2 hooks, per-worker store marker (0xA5 magic + seq + job id), 80 ms k_timer hang watchdog per worker, overflow branch on K_ERR_STACK_CHK_FAIL, and boot silent-record recovery using sw_next_slot.
Expect: build passes, maybe timer API or timing issue and some checks red.
Result: 36/36, 15/15 checks, all level 2 checks green on seed 1082830551: overflow, supervision, cut, silent-death all pass. 79 typed lines, block charged 22.6 min.
Feeling: confidence 5/5, frustration 1/5. k_timer worked first try, I expected a Zephyr API fight. The store marker packing one word per worker is neat and the 80 ms timeout has clear margin over 36 ms healthy jobs and under 100 ms.
Next: none, run passed everything on the first try. Would mention in feedback that guessing Zephyr APIs without devicetree/Kconfig docs is the annoying part, not the C logic.

BLOCK DONE