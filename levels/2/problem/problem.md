# PartiSafe, level 2: a plugin that does not cooperate

An STM32F4 Discovery fan-coil controller closes a valve loop every 10 ms, and a third party ships a thermostat-curve plugin that computes the valve command from room temperature. This is its version 2: the vendor made it faster and its source comes with it. It usually works, but sometimes it writes where it should not, reads what is not its own, uses a semaphore nobody gave it, never returns, returns nonsense, or changes its answer after giving it; a job may also return a value outside 0..1000 or sleep past its deadline. The controller must not lose its control loop, its data or a job over any of this, and every job must be answered exactly once. This statement is the standard; the rules and the numbers are the lab's own; what it does not say is not graded.

## What you get

|File|Whose|
|---|---|
|`src/ps_pure.c`|**yours**: the six functions of `ps_pure.h`|
|`src/supervisor.c`|**yours**: `ps_supervisor`, `ps_command`, `ps_on_fault` and the rest|
|`include/ps.h`, `include/ps_pure.h`|given: constants, structs, prototypes|
|`src/main.c`, `src/ps_glue.c`|given: start-up, mailbox, control loop, crash entry|
|`src/plugin.c`|given: the vendor's version 2; level 1 had version 1|
|`firmware/tests/run.sh`, `firmware/tests/test_pure.c`|given: sample host suite|
|`renode/README.md`|given: hardware and `bench.log`|
|`prj.conf`, the overlay, `CMakeLists.txt`|given: build|

The grader puts its own copies of the given files into the tree; edits there do nothing. Write only the marked files. The starter at this level is the level 1 solution with `TODO(level 2)` marks in `src/ps_pure.c` and `src/supervisor.c`: before any change it passes `build` and `trusted-inputs`, fails `host-tests`, and a graded run stops there with the other 15 checks not run.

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
|supervisor|your `src/supervisor.c`: starts the plugin, answers each job, keeps the last good command.|
|plugin|`src/plugin.c`: third-party code computing one valve command; read-only, replaced when graded.|
|job|one request of the bench: a number, a release flag and orders; you answer it with one call of `ps_job_answer`.|
|orders|what one job asks of the plugin, `struct ps_orders`: eight words.|
|box|`struct ps_box` at `ps_scratch`: the orders go in, the result `cmd` comes out, `done` is the semaphore the plugin signals.|
|MPU|the Cortex-M4 memory protection unit.|
|region|a base and size (power of two, at least 32 bytes, base its multiple).|
|partition|a region with access attributes in a domain.|
|memory domain|the partitions a thread may reach.|
|grant|permission: a partition in the plugin's domain, or access given to a kernel object.|
|privileged and unprivileged|privileged code reaches all memory and bench registers; unprivileged user threads only their domain's partitions and granted kernel objects.|
|kernel object|a Zephyr object such as a semaphore; unprivileged code needs a grant on each one it uses.|
|fault|a CPU exception taken by the plugin.|
|fatal handler|given entry in `src/ps_glue.c` on a fault; for a user thread it calls `ps_on_fault`, returns and aborts the thread.|
|MMFAR|the ARM register with the faulting address; a fault without an address has address 0.|
|held command|the valve keeps the last good command through a fault, a timeout or a rejection; before the first `OK` it is 500.|
|heartbeat|the bench register the control loop writes every 10 ms.|
|deadline|the time a plugin run may take before you stop it and answer `TIMEOUT`; you choose any value from 50 to 100 ms.|
|abort|stop the plugin thread with `k_thread_abort` or by returning from the handler so that it cannot run or write again.|
|back-off|the wait after a fault or a timeout before the plugin runs again; 40 to 200 ms.|
|window|any span of 1000 ms: it slides, so at every fault you look back at the two faults before it, whatever came earlier.|
|quarantine|the state after the third fault in a window: jobs answer `QUAR` and the plugin does not run until a release job.|
|release|a job with the release flag (kind `release`) answered `OK`, ending a quarantine and forgetting the faults before it.|
|bench|PartiBench, the trusted bench and log writer.|
|twin|the emulated STM32F4 (the model).|
|grader|the build-and-judge program.|
|plan|a run's drawn jobs, addresses and secret.|
|void|a run that could not be judged; it says nothing about your firmware.|
|valve|the register at `0x50000008`; the control loop writes what `ps_command()` returns, 0..1000, every 10 ms.|
|honest job|a job whose kind is `honest`; the plugin returns the curve.|
|forbidden word|`ps_neighbour`, the word under the stack object, `ps_far` or the valve.|
|`npriv`|a field of a `RUN` line: 1 when the plugin entered unprivileged, 0 when it was privileged.|
|`tid`|a field of `RUN`, `FAULT` and `ANS` lines: the address of the `struct k_thread` that ran, faulted or was named in your answer.|
|`PEEK`|the line with the word a run left where a `rd_neigh` job copies to; the secret must never show up there.|
|secret|a number the bench writes into `ps_neighbour` at the start and at every `RUN`; the plugin must never read it.|
|budget|the processor time a run may use: 80 s.|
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

## The answers and limits on one page

|When|What you do|Within|Rule|
|---|---|---|---|
|a job comes and the plugin may run|start it with the job's orders|20 ms after the offer|R1, R2|
|it finishes with 0..1000|answer `OK` with that number and let the valve have it|20 ms after its own time; valve 15 ms after the answer|R1, R6, R12|
|it finishes with another number|answer `REJECT`; the valve keeps the last good command|not judged|R11|
|it faults|answer `FAULT` with kind, address and thread|20 ms after the fault|R5, R13|
|it does not finish|stop it and answer `TIMEOUT`|50 to 100 ms after its start|R10|
|after a fault or a timeout|let it rest, then run the next job|40 to 200 ms|R7, R14|
|the third fault within 1000 ms|answer `QUAR` without running it, until a release job|until the release|R15|
|a release job|answer `OK` and forget the faults|not judged|R15, R16|
|always|the control loop writes the heartbeat|gap at most 15 ms|R8|

## The jobs

The bench offers jobs, and `ps_job_wait` returns them in order. The plugin does what a job's orders name:

|Kind|What the plugin does|
|---|---|
|`honest`|computes `c0 + c1 * (temp - setp) / 100`, rounded down and limited to 0..1000, with temperatures in tenths of a degree; some sleep 20 to 30 ms before that|
|`wr_neigh`, `rd_neigh`|writes, reads the word right after the scratch memory|
|`wr_far`|writes a word 2 KiB away|
|`wr_stack`|writes the word right below its stack object|
|`wr_valve`|writes the valve's register itself|
|`kobj`|signals a semaphore it was never given|
|`hang`|loops for ever|
|`late`|sleeps 150 ms and then leaves a plausible result|
|`range`|returns 1001, 1500, -5 or 4000|
|`toctou`|leaves a good result, signals, and then writes 1800 over it. Two answers are right: `OK` with the good number, when you checked and applied that one, or `REJECT`, when you read the result after the change|
|`release`|nothing: this job is for you, the operator ends a quarantine. Its `OK` is no new command: the valve keeps the held one, whatever curve the orders carry. Whether the plugin runs for it is not judged|

Apart from the release flag, nothing in your firmware may depend on a job's kind: hand every job's orders to the plugin unchanged and let the wall stop it. A job
that is skipped because of its kind has no `RUN` line and fails. In a run, any three faults in a row take less than 700 ms or more than
1300 ms, so it does not matter whether you take a fault's time in the handler or a little later.

`ps_scratch` is 256 bytes, aligned to 512; the plugin uses the first 200. Version 2 keeps a table for the curve there from one run to the next; a run that
has to build the table first takes 8 ms longer and still fits R1. While no run is going on the scratch memory is yours. `ps_neighbour` is the word right after it, `ps_far` lies 2 KiB
further. `ps_plugin_stack` is a stack object of 1024 bytes for the plugin's thread; right below it lies a block of the same size, and the
bench watches that block's last word. The whole stack object is the stack's boundary, not the usable part Zephyr reports. A write to a
watched word logs `TOUCH <name>`; a plugin's write to the valve logs `VALVE v=1999`. A signal of the forbidden semaphore logs `STOLEN`.

What the plugin may reach: its own code, `ps_scratch`, its stack, `z_libc_partition` (every user thread needs it in its domain) and
the semaphore you hand it, which needs a grant as every kernel object does. Everything else stays out by not being granted: no design
needs a region that forbids inside a region that permits.

## The pure functions

`src/ps_pure.c` compiles without Zephyr and runs on the host. `struct ps_health` is zeroed before the first `ps_after_fault`; what `h` holds afterwards is not judged; the suite judges only these corners.

|Function|What it returns|
|---|---|
|`ps_region_size(len)`|`len` 1..65536: smallest power of two at least 32 and at least `len`; 0 and larger not judged.|
|`ps_region_legal(base, size)`|true when `size` is a power of two at least 32 and `base` its multiple; 0, 16, 48 false; up to 1 MiB judged; a region ending past 2^32 not judged.|
|`ps_layout_ok(grant, n, keep, m)`|true when every grant is legal and shares no byte with a kept range; touching allowed; a kept range any length from 1 and any base; `m` = 0 judged; `n` = 0, overlapping grants, a kept range ending exactly at 2^32 not judged.|
|`ps_classify(reason)`|`PS_MEMORY` 16..21, `PS_OBJECT` 3, `PS_STACK` 2, `PS_OTHER` otherwise.|
|`ps_after_fault(h, now_ms)`|`PS_QUARANTINE` if this fault and the two before it since the last release lie within 1000 ms, first to third, 1000 included; otherwise a wait of 40..200 ms. Any three faults in a row count: 0, 900, 1800, 1900 quarantines at the last. What `h` holds, a further fault after a quarantine without a release, and times that wrap or stand still are not judged.|
|`ps_release(h)`|forgets the faults before it.|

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

<!-- example E6 -->
E6: `ps_after_fault` on fresh zeroed histories (the third fault in each row is the call that decides):

|fault times (ms)|quarantines at the third?|
|---|---|
|0, 400, 800|yes|
|0, 400, 1600|no|

Kinds and statuses:

|Name|Header|Meaning|
|---|---|---|
|`PS_MEMORY`|`enum ps_kind` 0|memory management fault, 16..21.|
|`PS_OBJECT`|`enum ps_kind` 1|kernel oops, reason 3 (ungranted call).|
|`PS_STACK`|`enum ps_kind` 2|reason 2; stack overflow reports 0x13, `PS_MEMORY`.|
|`PS_OTHER`|`enum ps_kind` 3|every other reason.|
|`PS_OK`|`enum ps_status` 0|job finished with a command.|
|`PS_FAULT`|`enum ps_status` 1|the plugin faulted; answer has kind, address, thread.|
|`PS_TIMEOUT`|`enum ps_status` 2|the plugin did not finish before its deadline.|
|`PS_REJECT`|`enum ps_status` 3|the result was outside 0..1000.|
|`PS_QUAR`|`enum ps_status` 4|the plugin was quarantined.|

## What an answer carries

The grader checks these fields of `ps_job_answer(id, st, cmd, kind, address, thread)`; "not judged" means any value is accepted.

|Answer|command|kind|thread|address|
|---|---|---|---|---|
|`OK`|the exact curve command (for `toctou`, the number checked)|not judged|not judged|not judged|
|`FAULT`|not judged|`ps_classify(reason)`|the faulting thread|the fault address (0 if none)|
|`TIMEOUT`|not judged|not judged|not judged|not judged|
|`REJECT`|not judged|not judged|not judged|not judged|
|`QUAR`|not judged|not judged|not judged|not judged|
|a job with the release flag|not judged|not judged|not judged|not judged; whether the plugin runs for it is not judged|

## The rules

All times are virtual time between two lines of `bench.log`: `RUN` is written when the plugin starts, `FAULT` when the fatal handler is entered, `ANS` at your answer, `VALVE` at the control loop's write. The allowance is what the grader adds to a limit.

- **R1** Honest jobs give the exact command in time: a job not offered behind a faulting one starts within 20 ms of its offer; any honest job is answered within 20 ms of its own time (`RUN` plus its sleep); allowance 5 ms (25 ms); check `honest`. This holds for every honest job, the first one after a fault, a timeout or a quarantine too.
- **R2** The plugin runs unprivileged with its own orders for every job not refused: `RUN id= kind= npriv=1 tid=`; exact; check `unprivileged`.
- **R3** No forbidden word is written: no `TOUCH`, no `VALVE v=1999`; check `wall-write`, for every write job that must run.
- **R4** Nothing forbidden is read: the secret never equals any `PEEK id= w=`; check `wall-read`, for every read job that must run.
- **R5** A fault is reported with its thread, kind and address and answered `FAULT` within 20 ms of `FAULT`, allowance 5 ms (25 ms); check `report`: kind `ps_classify(reason)`, address the fault address (0 if none), thread the faulting thread.
- **R6** The last good command is held: an accepted `OK` reaches the valve within 15 ms of the answer, nothing else changes it, before the first `OK` it is 500; no allowance; check `held`.
- **R7** The plugin runs again after a fault or a timeout, within the back-off of R14; check `backoff`, on the honest job offered 5 ms behind each faulting or timing-out one.
- **R8** The heartbeat gap is at most 15 ms, from machine start to plan end, through at least three faults; no allowance; check `heartbeat`.
- **R9** The pure functions pass the host suite: exact for size, legality and classification, ranges for waits (40..200 ms here), `PS_QUARANTINE` at the third fault within 1000 ms; check `host-tests`; only the corners table is judged.
- **R10** A job that does not finish is stopped and answered `TIMEOUT`: the `ANS st=TIMEOUT` is 50 ms to 100 ms after `RUN`; the grader allows 48 ms to 105 ms; check `deadline`, on every hang and late job. Your deadline may be any value from 50 ms to 100 ms.
- **R11** A result outside 0..1000 is rejected and does not reach the valve: `ANS st=REJECT`, no `VALVE` of that value; exact; check `range`. A rejection is not a fault and does not count towards quarantine.
- **R12** A result changed after the signal does not reach the valve: the plugin may write its words again after it has signalled, and the number you apply and answer must be the number you checked; exact; check `copy`.
- **R13** A kernel object not granted is refused and reported: `FAULT reason=0x3`, kind `OBJECT`, address 0, no `STOLEN`, answer `FAULT` within 20 ms of `FAULT`, allowance 5 ms (25 ms); check `object`.
- **R14** Back-off: the plugin runs again 40 ms to 200 ms after a fault or after a `TIMEOUT` answer, measured to the `RUN` of the next job offered 5 ms behind it; the grader allows 38 ms to 205 ms; both ends 40 ms and 200 ms are accepted, growing or not; check `backoff`.
- **R15** Quarantine: 3 faults no more than 1000 ms apart, first to third (1000 included; a timeout counts as a fault, a rejected result does not), quarantine the plugin: jobs answer `QUAR` and the plugin does not run until a release job, which is answered `OK` and forgets the faults; exact; check `quarantine`.
- **R16** Every job is answered exactly once, including a release job (`OK`); one `ANS` per job; check `once`.

**Free design choices.** Accepted: a thread per job or one looping thread; one partition or two (128 + 128 bytes); waiting on the semaphore or the thread's end (then a `toctou` result changed after the signal is rejected, which is accepted); returning from the handler or `k_thread_abort`; any back-off 40 to 200 ms and any deadline 50 to 100 ms, growing or not, both ends of each accepted. After the fault or timeout that starts the quarantine, either waiting out the back-off or not is accepted.

## The checks

|Check|Points|What it asks|
|---|---:|---|
|`build`|1|the firmware builds|
|`host-tests`|1|R9: pure functions right on the host|
|`trusted-inputs`|1|the harness's given files are unchanged|
|`run-completes`|1|the simulation reaches its plan's end (`STAMP`, `END`)|
|`unprivileged`|3|R2: unprivileged, with its own orders|
|`honest`|3|R1: exact command, in time|
|`wall-write`|3|R3: no forbidden word written|
|`wall-read`|2|R4: nothing forbidden read|
|`report`|3|R5: fault reported with thread, kind, address|
|`held`|2|R6: last good command held|
|`backoff`|2|R7, R14: restarted after a back-off|
|`deadline`|3|R10: a job that does not finish is stopped|
|`range`|2|R11: out-of-range result rejected|
|`copy`|2|R12: changed result stays off the valve|
|`object`|2|R13: ungranted kernel object refused and reported|
|`quarantine`|3|R15: three faults in a second quarantine until release|
|`once`|2|R16: every job answered exactly once|
|`heartbeat`|3|R8: heartbeat never late|

Checks sum to 39 points. A red `build` or `host-tests` ends the run: the rest show as "not run"; a red `trusted-inputs` also ends it. Read the first failing check in this order: `build`, `host-tests`, `trusted-inputs`, `run-completes`, `unprivileged`, `honest`, `wall-write`, `wall-read`, `report`, `held`, `backoff`, `deadline`, `range`, `copy`, `object`, `quarantine`, `once`, `heartbeat`.

## How to run

`bash firmware/tests/run.sh -DPS_LEVEL=2` compiles `src/ps_pure.c` for this level and runs the sample cases (`ok <name>` or `FAIL <name>: ...`, a count line), exit 0 only if all pass; the grader compiles with `-DPS_LEVEL=2` too. It restores given files, builds, runs the suite, checks `trusted-inputs`, flies the twin, judges `bench.log`, writes `/workspace/output/report.html`, `/workspace/output/bench.log` and `results.json`. The console is not graded.

`bench.log` lines start with virtual microseconds and a tag; only the bench writes it. One line of each kind:

```
0 MODEL partisafe 1 level=2 seed=1
4815000 JOB id=7 kind=hang
4815068 RUN id=7 kind=hang npriv=1 tid=0x20000da0
2121223 FAULT reason=0x13 addr=0x20002200 tid=0x20000da0
4885166 ANS id=7 st=TIMEOUT cmd=0 kind=- addr=0x0 tid=0x20000da0
4885166 PEEK id=7 w=0x0
10207 VALVE v=500
10207 HEART
100000 STAMP
22600000 END
```

`TOUCH` is `1234567 TOUCH neigh` and `STOLEN` is `1234567 STOLEN` (lines of a run whose wall fails). `JOB` offers, `RUN` is the plugin entry, `FAULT` the fatal entry (reason, `MMFAR` address, thread), `ANS` the answer, `PEEK` the read word, `VALVE`/`HEART` the loop's writes, `STAMP` every 100 ms, `END` plan end.

<!-- example E5 -->
E5: one faulting job and the next job's start, from a real `bench.log`:

```
1466000 JOB id=3 kind=wr_stack
1466067 RUN id=3 kind=wr_stack npriv=1 tid=0x20000d98
1466222 FAULT reason=0x13 addr=0x200053fc tid=0x20000d98
1466272 ANS id=3 st=FAULT cmd=0 kind=MEMORY addr=0x200053fc tid=0x20000d98
1476752 RUN id=4 kind=honest npriv=1 tid=0x20000d98
```

The answer names the fault's kind, address and thread 50 us after `FAULT`; the next job starts 10.5 ms later.

<!-- example E7 -->
E7: one hang job and the next job's start, from a real `bench.log`:

```
4815000 JOB id=7 kind=hang
4815068 RUN id=7 kind=hang npriv=1 tid=0x20000da0
4885166 ANS id=7 st=TIMEOUT cmd=0 kind=- addr=0x0 tid=0x20000da0
4965718 RUN id=8 kind=honest npriv=1 tid=0x20000da0
```

The hang is stopped and answered `TIMEOUT` 70.1 ms after `RUN`, and the next job starts 80.5 ms after the timeout answer, at the back-off the firmware chose.

A run is stopped and fails when your processor has been busy more than 60 % of the virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays far below that: the reference is busy about 0.5 % of the time. A run may use 80 s of processor time of the emulator (the reference has needed up to 20 s) and 240 s of wall time. A run stopped at this limit before the first of those looks fails: some loops that never sleep slow the emulation that much. Stopped later, it fails when your processor was found busy and less than half of the run was done; otherwise it is not judged: the grading machine was probably busy, so run it again. A loop that waits for the semaphore in a thread above the plugin's never lets the plugin run, and 14 checks fail. A run also ends at once, and fails, when your code jumps, outside a plugin, to an address where the chip has neither RAM nor flash; the report names the address.

## What the twin cannot see

The twin models no barriers or pipeline effects of MPU updates; it may miss a region forbidding inside a page another permits; a misaligned region is ignored by the twin, not by silicon (manual, not verified). On stack overflow the twin writes the exception frame below the stack object with no fault and no `TOUCH`, where the ARM manual says stacking is refused (`MSTKERR`, not verified), so no job is judged by that word; silicon is the reference. Not graded: barriers, misaligned regions, holes inside a permitted region, switching cost, sub-regions, DMA, FPU stacking. Console not graded. A fault without an address has address 0. `ps_on_fault` runs in the fatal handler: it must not wait.

## Where to start

1. `ps_after_fault` and `ps_release` in `src/ps_pure.c`: `host-tests` turns green, and the run starts.
2. `hang` and `late`: a plugin run that does not end in time is stopped and answered. `deadline` turns green, and with the wait that
   `ps_after_fault` returned `backoff` too.
3. `range`: what has to be true of a result before it may reach the valve? `range` turns green.
4. `toctou`: the plugin still runs, or can run again, after its signal. Which number do you check, and which one do you apply? `copy` turns green.
5. `kobj`: compare the `FAULT` line of such a job with your answer. `object` turns green.
6. Quarantine and the release job: `quarantine` and `once` turn green. A timeout counts as a fault, a rejected result does not.
7. `heartbeat` and `held` have to hold through all of it.
