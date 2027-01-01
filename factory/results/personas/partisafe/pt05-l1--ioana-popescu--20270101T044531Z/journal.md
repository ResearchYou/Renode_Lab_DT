# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read the problem statement and the starter files. I know C pointers/arrays and bit ops, so the pure functions look doable; I used a while loop to round up to power of two and masks for alignment. For the supervisor I recognized k_thread_create, domain/partitions and k_sem from the problem's kernel-calls table (source: problem.md "Kernel calls you need"). Added ps_scratch(256), ps_plugin_stack(1024), z_libc_partition and granted the semaphore; the plugin runs unprivileged in its own thread. On fault I record the report and wake the main thread. Expect build/host-tests green; not sure about the libc partition and whether the stack region is accepted. Feeling: nervous, confidence 3/5.
Run 1: all 12 checks green, 25/25, 106/106 host cases. I was surprised it worked on the first try — the domain/partition setup and the semaphore grant from the kernel-calls table were enough. The fault handler waking the supervisor worked for report and restart, and held command stayed at the last OK because ps_command just returns the saved value. Feeling: relieved, confidence 5/5.
BLOCK DONE

