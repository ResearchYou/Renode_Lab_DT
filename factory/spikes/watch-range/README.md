# A watch on a range of addresses, and GhostTag's quantum

GhostTag counts the bytes its tag writes to two flash pages with `AddWatchpointHook`. Each call makes Renode go
through every address it already watches, so 14336 calls took 43 processor seconds at the start of a run and 58
more after the reset, which drops the watchpoints. [journal_writes.py](journal_writes.py) adds one address of each KiB
(the page of the processor model) with its three widths and enters its handlers for the other addresses in the bus's own
table, `hooksOnWrite`, by reflection.

[quantum.sh](quantum.sh) flew the reference of `gt28-l3`, sector 0, at several quanta (2 January 2027, one pod a study,
runs `gtq1` and `gtq2`; Renode's own processor seconds for 8 virtual seconds and eleven machines):

| Quantum | Watch as in `gt28` | Watch from this directory | No watch |
|---|---:|---:|---:|
| 10 us (the image of record) | 283 | 203 | not flown |
| 50 us | 155 | not flown | not flown |
| 100 us | 142 | 36 | 39 |
| 200 us | 140 | not flown | not flown |

- The two watches give the same counts (0, 40, 40, 4176 bytes, none late) and, at the same quantum, the same four logs byte for byte.
- From 10 to 100 us the verdict and the epochs heard stay; gateway 0 counts 167 valid packets for 168, 58 refused clones for 61
  and 27 refused replays for 26, and its clock lines move by 1 ms.
- A watch of either kind shifts the run a little against one without (165 valid packets for 167): reads of the watched pages leave
  the fast path. So a run is compared only with runs that watch the same range.
- The mutant `uncounted_writes` shows the same 24176 bytes (8040 and 16136) as on `gt28`.
- Sectors 0 to 12 at 100 us (`gtq3`): 13 of 13 pass in 30 to 36 processor seconds, 37 epochs heard in each; at the six sectors `gt28`
  flew too they are the same epochs, and the valid packets differ by at most 7 of about 170 a gateway.
- A whole graded run takes about 120 s on one processor now; 33 of them are Renode, the rest mostly three builds.
