# For the next image (after `pt05`)

From the round of 1 January 2027: twelve sessions, six a level, all passed. None of this is wrong in `pt05`, so it waits for an
image that has another reason too.

Level 2 keeps its puzzle as it is: all six lost their first run to the table the plugin keeps in `ps_scratch`, and all six found it
in `plugin.c` and `bench.log` within 5 to 15 minutes, without a hint. Do not write it into the statement, as four of them ask.

Statement:

1. The third fault within 1000 ms is answered `FAULT`, the jobs after it `QUAR`. Andrei and Sofia read the rule as if the third
   one were answered `QUAR`. Say it in the table of answers.
2. Level 1 names things only level 2 uses: the release flag, `TIMEOUT`, `REJECT`, `QUAR`, the kinds `kobj`, `hang`, `late`, `range`,
   `toctou` (Ana, Sofia). Mark them "level 2", or leave them out of level 1's statement.
3. A short paragraph on MPU, region, partition, domain and grant before the table of terms (five of twelve name these words), with a
   picture of `ps_scratch`, `ps_neighbour`, the plugin's stack and its guard.
4. Say that a static array of `k_thread` counts against `CONFIG_MAX_THREAD_BYTES`: 32 of them end the build with "Too many thread
   objects (37)" (Cristian's first run at level 1).

Report:

5. The partitions of the plugin's domain with start, size and rights: a participant who builds a region wrong sees only which wall
   did not hold.
