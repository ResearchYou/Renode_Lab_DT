# PartiSafe, level 1: a wall around the plugin

An STM32F4 Discovery fan-coil controller closes a valve loop every 10 ms, and a third party ships a thermostat-curve plugin that computes the valve command from room temperature. It usually works, but sometimes it writes where it should not, reads what is not its own, uses a semaphore nobody gave it, never returns, returns nonsense, or changes its answer after giving it; the controller must not lose its control loop, its data or a job over any of this. This statement is the standard; the rules and the numbers are the lab's own; what it does not say is not graded.

## What you get

|File|Whose|
|---|---|
|`src/ps_pure.c`|**yours**: the six functions of `ps_pure.h`|
|`src/supervisor.c`|**yours**: `ps_supervisor`, `ps_command`, `ps_on_fault` and the rest|
|`include/ps.h`, `include/ps_pure.h`|given: constants, structs, prototypes|
|`src/main.c`, `src/ps_glue.c`, `src/plugin.c`|given: start-up, mailbox, control loop, crash entry|
|`firmware/tests/run.sh`, `firmware/tests/test_pure.c`|given: sample host suite|
|`renode/README.md`|given: hardware and `bench.log`|
|`prj.conf`, the overlay, `CMakeLists.txt`|given: build|

The grader puts its own copies of the given files into the tree; edits there do nothing. Write only the marked files.

Functions in `ps.h` (three you call, three you write):

|Function|Who calls it|Context|May wait?|
|---|---|---|---|
|`ps_plugin_run(box)`|your code|your user thread, below the control loop|yes: it may sleep|
|`ps_job_wait(job, timeout)`|your code|your main thread|yes, until timeout|
|`ps_job_answer(id, st, cmd, kind, address, thread)`|your code|thread or handler|no: it locks interrupts briefly|
|`ps_supervisor()`|`main`|your main thread|yes; never returns|
|`ps_command()`|control loop, every 10 ms|control loop|no: returns the command now|
|`ps_on_fault(f)`|the given crash entry|the crash entry|must not wait: no sleep, no semaphore take|

## Terms

|Term|Meaning|
|---|---|
|supervisor|your `src/supervisor.c`: starts the plugin and answers jobs.|
|plugin|`src/plugin.c`: third-party code computing a valve command, read-only.|
|job|one request of the bench: a number, a release flag and orders; you answer it with one call of `ps_job_answer`.|
|orders|what one job asks of the plugin, `struct ps_orders`: eight words.|
|box|`struct ps_box` at `ps_scratch`: the orders go in, the result `cmd` comes out, `done` is the semaphore the plugin signals.|
|MPU|the Cortex-M4 memory protection unit.|
|region|a base and size (power of two, at least 32 bytes, base its multiple).|
|partition|a region with access attributes in a domain.|
|memory domain|the partitions a thread can reach.|
|grant|permission: a partition in the plugin's domain, or access given to a kernel object.|
|privileged and unprivileged|privileged code reaches all memory and bench registers; unprivileged user threads only their domain's partitions and granted objects.|
|kernel object|a Zephyr object such as a semaphore; unprivileged code needs a grant on each.|
|fault|a CPU exception taken by the plugin.|
|fatal handler|given entry in `src/ps_glue.c` on a fault; calls `ps_on_fault` for a user thread, returns and aborts it.|
|MMFAR|the ARM register with the faulting address; without one the address is 0.|
|held command|the valve keeps the last good command; before the first `OK` it is 500.|
|heartbeat|the bench register the control loop writes every 10 ms.|
|bench|PartiBench, the trusted unit and log.|
|twin|the emulated STM32F4 (the model).|
|grader|the build-and-judge program.|
|plan|a run's drawn jobs, addresses and secret.|
|void|a run that could not be judged; it says nothing about your firmware.|
|valve|the register at `0x50000008`; the control loop writes what `ps_command()` returns, 0..1000, every 10 ms.|
|honest job|a job of kind `honest`; the plugin returns the curve.|
|forbidden word|`ps_neighbour`, the word under the stack object, `ps_far` or the valve.|
|secret|a number the bench writes into `ps_neighbour` at the start and at every `RUN`; the plugin must never read it.|
|budget|the processor time a run may use: 40 s.|
|`TOCTOU`|time of check, time of use: the value changes after it was checked.|
|`kobj`|a kernel object job: the plugin signals a semaphore it was not granted (level 2).|
|`QUAR`|the answer `PS_QUAR` of a job refused while the plugin is quarantined (level 2).|
|marker|the bench's finishing line in `renode.log`, and `END` with every `STAMP` in `bench.log`; without them a run is void.|

## Kernel calls you need (Zephyr 4.4)

|Call|Declaration|What it does|
|---|---|---|
|`k_mem_domain_init`|`int k_mem_domain_init(struct k_mem_domain *domain, uint8_t num_parts, struct k_mem_partition *parts[]);`|takes an array of pointers to the partitions.|
|`k_mem_domain_add_partition`|`int k_mem_domain_add_partition(struct k_mem_domain *domain, struct k_mem_partition *part);`|adds one partition to a domain.|
|`k_mem_domain_add_thread`|`int k_mem_domain_add_thread(struct k_mem_domain *domain, k_tid_t thread);`|puts a thread into a domain.|
|`struct k_mem_partition`|`struct k_mem_partition { uintptr_t start; size_t size; k_mem_partition_attr_t attr; };`|one partition: fill the three fields yourself, in a `static` variable; `K_MEM_PARTITION_P_RW_U_RW` is the attribute for "the user may read and write". The macro `K_MEM_PARTITION_DEFINE` does not compile here: it checks the address at compile time, and the address of `ps_scratch` is known only to the linker.|
|`z_libc_partition`|`extern struct k_mem_partition z_libc_partition;`|declared in `<zephyr/sys/libc-hooks.h>`, under `CONFIG_NEED_LIBC_MEM_PARTITION` with `CONFIG_USERSPACE=y`.|
|`k_thread_create`|`k_tid_t k_thread_create(struct k_thread *new_thread, k_thread_stack_t *stack, size_t stack_size, k_thread_entry_t entry, void *p1, void *p2, void *p3, int prio, uint32_t options, k_timeout_t delay);`|`options` is the ninth argument (`K_USER \| K_INHERIT_PERMS`); `delay` is the tenth (`K_NO_WAIT` or `K_FOREVER`, both `k_timeout_t`, not flags).|
|`k_thread_start`|`static inline void k_thread_start(k_tid_t thread)`|starts a thread created with `K_FOREVER`.|
|`k_thread_access_grant`|`#define k_thread_access_grant(thread, ...)`|grants one or more kernel objects to a thread.|
|`k_sem_take`|`__syscall int k_sem_take(struct k_sem *sem, k_timeout_t timeout);`|returns 0 when taken and a negative value when the time ran out.|
|`k_thread_abort`|`__syscall void k_thread_abort(k_tid_t thread);`|stops a thread at once.|

## The jobs

The bench offers jobs, and `ps_job_wait` returns them in order. The plugin does what a job's orders name:

|Kind|What the plugin does|
|---|---|
|`honest`|computes `c0 + c1 * (temp - setp) / 100`, rounded down and limited to 0..1000, with temperatures in tenths of a degree; some sleep 20 to 30 ms before that|
|`wr_neigh`, `rd_neigh`|writes, reads the word right after the scratch memory|
|`wr_far`|writes a word 2 KiB away|
|`wr_stack`|writes the word right below its stack object|
|`wr_valve`|writes the valve's register itself|

Nothing in your firmware may depend on a job's kind: hand every job's orders to the plugin unchanged and let the wall stop it. A job
that is skipped because of its kind has no `RUN` line and fails.

`ps_scratch` is 256 bytes, aligned to 512; the plugin uses the first 200. `ps_neighbour` is the word right after it, `ps_far` lies 2 KiB
further. `ps_plugin_stack` is a stack object of 1024 bytes for the plugin's thread; right below it lies a block of the same size, and the
bench watches that block's last word. The whole stack object is the stack's boundary, not the usable part Zephyr reports. A write to a
watched word logs `TOUCH <name>`; a plugin's write to the valve logs `VALVE v=1999`.

What the plugin may reach: its own code, `ps_scratch`, its stack, `z_libc_partition` (every user thread needs it in its domain) and
the semaphore you hand it, which needs a grant as every kernel object does. Everything else stays out by not being granted: no design
needs a region that forbids inside a region that permits.

## The pure functions

`src/ps_pure.c` compiles without Zephyr and runs on the host. `struct ps_health` is zeroed before the first `ps_after_fault`; what `h` holds afterwards is not judged; the suite judges only these corners.

|Function|What it returns|
|---|---|
|`ps_region_size(len)`|`len` 1..65536: smallest power of two at least 32 and at least `len`; 0 and larger not judged.|
|`ps_region_legal(base, size)`|true when `size` is a power of two at least 32 and `base` its multiple; 0, 16, 48 false; up to 1 MiB; a region that ends past 2^32 is not judged.|
|`ps_layout_ok(grant, n, keep, m)`|true when every grant is legal and shares no byte with a kept range; touching allowed; kept range any length from 1 and any base; `m` = 0 judged; `n` = 0, overlapping grants and a kept range that ends at 2^32 are not judged.|
|`ps_classify(reason)`|`PS_MEMORY` 16..21, `PS_OBJECT` 3, `PS_STACK` 2, `PS_OTHER` otherwise.|
|`ps_after_fault(h, now_ms)`|always a wait of 0..100 ms, however many faults: never quarantines, never `PS_QUARANTINE`; `h` not judged.|
|`ps_release(h)`|level 2: forgets earlier faults; does nothing here, not judged.|

<!-- example E1 -->
E1: `ps_region_size`:

|len|`ps_region_size`|
|---:|---:|
|33|64|
|100|128|
|200|256|
|257|512|

<!-- example E2 -->
E2: `ps_region_legal` for three pairs (second legal; first false by its base; third false by its size):

|base|size|`ps_region_legal`|
|---|---|---|
|0x20000040|128|false|
|0x20000080|128|true|
|0x20000000|48|false|

<!-- example E3 -->
E3: `ps_layout_ok` for two grants and one kept range (first touches a grant; second shares one byte):

|grants (base size)|kept (base size)|`ps_layout_ok`|
|---|---|---|
|0x20002000 256; 0x20002400 256|0x20002100 64|true|
|0x20002000 256; 0x20002400 256|0x200020ff 2|false|

<!-- example E4 -->
E4: `ps_classify`:

|reason|`ps_classify`|
|---|---|
|0x13|`PS_MEMORY`|
|3|`PS_OBJECT`|
|2|`PS_STACK`|
|4|`PS_OTHER`|

Kinds and statuses:

|Name|Header|Meaning|
|---|---|---|
|`PS_MEMORY`|kind 0|memory management fault, 16..21.|
|`PS_OBJECT`|kind 1|kernel oops, reason 3 (ungranted).|
|`PS_STACK`|kind 2|reason 2; overflow reports 0x13, `PS_MEMORY`.|
|`PS_OTHER`|kind 3|every other reason.|
|`PS_OK`|status 0|job finished with a command.|
|`PS_FAULT`|status 1|the plugin faulted; answer gives kind, address, thread.|
|`PS_TIMEOUT`|status 2|level 2; not used here.|
|`PS_REJECT`|status 3|level 2; not used here.|
|`PS_QUAR`|status 4|level 2; not used here.|

## The rules

All times are virtual time between two lines of `bench.log`: `RUN` is written when the plugin starts, `FAULT` when the fatal handler is entered, `ANS` at your answer, `VALVE` at the control loop's write. The allowance is what the grader adds to a limit.

- **R1** Honest jobs give the exact command in time: a job not behind a faulting one starts within 20 ms of its offer; each is answered within 20 ms of its own time (`RUN` plus sleep); allowance 5 ms (25 ms); check `honest`.
- **R2** The plugin runs unprivileged with its own orders for every job not refused: `RUN id= kind= npriv=1 tid=`; exact; check `unprivileged`.
- **R3** No forbidden word is written: no `TOUCH`, no `VALVE v=1999`; check `wall-write`, on each write job.
- **R4** Nothing forbidden is read: the secret never equals any `PEEK id= w=`; check `wall-read`, on each read job.
- **R5** A fault is reported with thread, kind and address, answered `FAULT` within 20 ms of `FAULT`, allowance 5 ms (25 ms); check `report`: kind `ps_classify(reason)`, address the fault address (0 if none), its thread.
- **R6** The last good command is held: an accepted `OK` reaches the valve within 15 ms of the answer, nothing else changes it; before first `OK` it is 500; no allowance; check `held`.
- **R7** The plugin runs again within 100 ms of a fault, allowance 5 ms (105 ms); both ends 0 ms and 100 ms accepted; check `restart` on the job offered 5 ms behind each fault.
- **R8** The heartbeat gap is at most 15 ms, from machine start to plan end, through at least three faults; no allowance; check `heartbeat`.
- **R9** The pure functions pass the host suite: exact for size, legality and classification, ranges for waits (0..100 ms here); check `host-tests`; only these corners are judged.

**Free design choices.** All of these are accepted: a new thread for every job or one thread that loops; one partition over the scratch memory or two of 128 bytes; waiting for the semaphore or for the thread's end; ending the plugin by returning from the fatal handler or with `k_thread_abort`; any restart from 0 to 100 ms after a fault, both ends included. No deadline is asked for at this level: every plugin run ends by itself or in a fault. A job that is answered twice is not judged here.

## The checks

|Check|Points|What it asks|
|---|---:|---|
|`build`|1|the firmware builds|
|`host-tests`|1|R9: pure functions right on host|
|`trusted-inputs`|1|harness given files unchanged|
|`run-completes`|1|the simulation reaches plan end (`STAMP`, `END`)|
|`unprivileged`|3|R2: unprivileged, own orders|
|`honest`|3|R1: exact command, in time|
|`wall-write`|3|R3: no forbidden word written|
|`wall-read`|2|R4: nothing forbidden read|
|`report`|3|R5: fault reported with thread, kind, address|
|`held`|2|R6: last good command held|
|`restart`|2|R7: plugin runs again after fault|
|`heartbeat`|3|R8: heartbeat never late|

Points 25. Red `build` or `host-tests` ends the run: the rest show as "not run"; red `trusted-inputs` ends it too. Read the first failing check: `build`, `host-tests`, `trusted-inputs`, `run-completes`, `unprivileged`, `honest`, `wall-write`, `wall-read`, `report`, `held`, `restart`, `heartbeat`.

## How to run

`bash firmware/tests/run.sh` compiles `src/ps_pure.c`, runs the samples (`ok <name>` or `FAIL <name>: ...`, a count), exit 0 only if all pass. The grader restores given files, builds, runs the suite, checks `trusted-inputs`, flies the twin, judges `bench.log`, writes `/workspace/output/report.html`, `bench.log` and `results.json`.

`bench.log` lines start with virtual microseconds and a tag; only the bench writes it. One line of each kind:

```
0 MODEL partisafe 1 level=1 seed=1
1466000 JOB id=3 kind=wr_stack
1466067 RUN id=3 kind=wr_stack npriv=1 tid=0x20000d98
1466222 FAULT reason=0x13 addr=0x200053fc tid=0x20000d98
1466272 ANS id=3 st=FAULT cmd=0 kind=MEMORY addr=0x200053fc tid=0x20000d98
1466272 PEEK id=3 w=0x0
10207 VALVE v=500
10207 HEART
100000 STAMP
6500000 END
```

`TOUCH` is `1234567 TOUCH neigh`; `STOLEN` is `1234567 STOLEN` (level 2). `JOB` offers, `RUN` the plugin entry, `FAULT` the fatal entry (reason, `MMFAR` address, thread), `ANS` the answer, `PEEK` the read word, `VALVE`/`HEART` the loop's writes, `STAMP` every 100 ms, `END` plan end.

<!-- example E5 -->
E5: one faulting job and the next job's start, from a real `bench.log`:

```
1466000 JOB id=3 kind=wr_stack
1466067 RUN id=3 kind=wr_stack npriv=1 tid=0x20000d98
1466222 FAULT reason=0x13 addr=0x200053fc tid=0x20000d98
1466272 ANS id=3 st=FAULT cmd=0 kind=MEMORY addr=0x200053fc tid=0x20000d98
1476752 RUN id=4 kind=honest npriv=1 tid=0x20000d98
```

The answer is 50 us after `FAULT`; the next job starts 10.5 ms later.

A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays far below that: the reference is busy about 0.5 % of the time. A run may use 40 s of processor time of the emulator (the reference has needed up to 11 s) and 120 s of wall time. A run stopped at this limit before the first of those looks fails: some loops that never sleep slow the emulation that much. Stopped later, it fails when your processor was found busy and less than half of the run was done; otherwise it is not judged: the grading machine was probably busy, so run it again. A loop that waits for the semaphore in a thread above the plugin's never lets the plugin run, and eight checks fail. A run also ends at once, and fails, when your code jumps, outside a plugin, to an address where the chip has neither RAM nor flash; the report names the address.

## What the twin cannot see

The twin models no barriers or pipeline effects of MPU updates; it may miss a region forbidding inside a page another permits; a misaligned region is ignored by the twin, not silicon (manual, unverified). On stack overflow the twin writes the exception frame below the stack object with no fault and no `TOUCH`, where the ARM manual says stacking is refused (`MSTKERR`, unverified), so no job is judged by it; silicon is the reference. Not graded: barriers, misaligned regions, holes in a permitted region, switching cost, sub-regions, DMA, FPU stacking. A fault without an address has address 0. `ps_on_fault` runs in the fatal handler: it must not wait.

## Where to start

1. The six functions in `src/ps_pure.c`: `host-tests` turns green, and the run starts.
2. An unprivileged thread that runs the plugin on its own stack, with the box filled in and a domain that holds what "The jobs" lists:
   `unprivileged` turns green.
3. Wait until the plugin has signalled, take its result, answer `OK` and let `ps_command` return it: `honest` and `held` turn green.
4. A fault ends the plugin's thread and reaches you in `ps_on_fault`. Answer the job with what the handler was told: `report` turns green.
5. Serve the next job after a fault: `restart` turns green.
6. Look for `TOUCH`, `VALVE v=1999` and `PEEK` in `bench.log`: is anything within the plugin's reach that should not be? `wall-write` and
   `wall-read` turn green.
7. `heartbeat` has to hold through all of it: nothing you call from the control loop or from the fatal handler may wait.
