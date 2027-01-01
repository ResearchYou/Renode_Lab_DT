# Journal of Andrei Ionescu

## Block 1, start (~min 0)
Read the starter code first (cl_ftl.c, cl_flash.c, cl_pure.c), then skimmed problem.md to fill in the level-2 rules. Starter is a clean append-only log with no collection. Straightforward to me: I need a garbage collector, sector erase with fail-bit retirement, and keep spare sectors so cuts during collection don't lose data. Pure functions look done already.

## Block 1, before run 1 (~min 17)
Wrote level 2 in cl_ftl.c: mount rebuilds live/used counts from the chip; allocator picks any unmarked sector with a blank tail; GC picks the victim with the most stale pages (used-live) that has only decodable live pages, copies live pages with fresh sequence numbers, then erases; erase fail marks the sector; program fail retires the sector and retries; keep RESERVE=32 free pages and collect once per write when below.
Expect: answers/double green, ideally most checks green. I typed ~107 lines this block, over the 70 pace so the block costs more minutes; whatever.
Feeling: confidence 4/5, annoyance 1/5 (Zephyr/renode stuff is new, the flash logic is just FTL like I expected). Next: run-twin and read the report.

## Block 1, after run 1 (~min 23)
Result: 33/33, every check green on the first run. Build, host tests, answers, double, image, retire, erases, answer-time all passed. 802 writes handled, GC kept up, no timing issue.
Feeling: confidence 5/5, very pleased. This is basically the same log-structured GC + bad-block retirement I would do on STM32; Zephyr devicetree/Kconfig never even got in my way once the build worked.
Next: session passed. BLOCK DONE