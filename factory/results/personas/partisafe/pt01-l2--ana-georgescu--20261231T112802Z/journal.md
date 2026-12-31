# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read the problem once. Starter is level 1 with TODOs in ps_pure.c and supervisor.c. Plan: implement fault history/quarantine (50 ms backoff), then deadline 60 ms with timeout counted as a fault/backoff, range check, release/quarantine handling, keep single-read cmd before abort. Note for mentors: wall_init grants only scratch+libc; trust Zephyr to map the thread's own stack.
Result: check green 37/37; twin run passed 39/39 all 18 checks on first real run. Quarantine, timeout/backoff, range, release and copy all clean.
Mentor notes: task is realistic Zephyr MPU/user-mode material, well specified. Caveats to explain: (1) starter's wall_init works because Zephyr adds the user thread's own stack partition implicitly — students may not know that; (2) TOCTOU abort right after semaphore take can hide the second write on this twin/scheduling, though rejecting after reading 1800 is equally accepted; (3) timeout answered with kind=OTHER whereas sample log shows kind=-; not graded, could confuse; (4) quarantine state after third fault must not sleep the backoff before next QUAR/release, and release must not run plugin or change valve. Time: ~15 min of character time including runs. Confidence 5/5.

