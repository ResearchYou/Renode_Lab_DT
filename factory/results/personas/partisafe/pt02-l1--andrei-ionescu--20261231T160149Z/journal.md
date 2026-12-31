# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter first. Pure functions are trivial bit twiddling; the supervisor is where the real work is. I'm used to STM32 MPU regions and HAL, not Zephyr memory domains/syscalls, but the problem lists the exact k_ calls. Wrote both files in one go like I normally do: six pure functions, plus a domain with scratch/stack/code/libc, one user thread per job using ps_plugin_stack, a semaphore in the box, fault flag set from ps_on_fault and a 1 ms settle before reading cmd (to catch the after-give write). Clamp/held command: keep last OK in held_cmd, answer before updating.
Expect: host tests green, maybe some compile surprise around Zephyr userspace macros.
Feeling: confidence 4/5, frustration 1/5.
Next: run the twin.

## Block 1, run 1 (~min 27)
Result: 25/25, all 12 checks green on the first run. Build and 107 host cases passed too.
Feeling: confidence 5/5, satisfaction high. Zephyr userspace is less painful than I expected once you copy the exact k_ calls from the statement; the memory-domain API is basically MPU regions with extra bookkeeping. Still think STM32CubeIDE + HAL would have gotten me there with fewer header guesses, but the 1 ms settle trick and the semaphore-in-box worked.
Next: done, nothing to fix.
BLOCK DONE