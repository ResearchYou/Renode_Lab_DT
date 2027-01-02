# A watch on a range of addresses, and GhostTag's quantum

GhostTag counts the bytes its tag writes to two flash pages with `AddWatchpointHook`. Each call makes Renode go
through every address it already watches, so 14336 calls took 43 processor seconds at the start of a run and 58
more after the reset, which drops the watchpoints. [journal_writes.py](journal_writes.py) adds one address of each KiB
(the page of the processor model) with its three widths and enters its handlers for the other addresses in the bus's own
table, `hooksOnWrite`, by reflection.

[quantum.sh](quantum.sh) flew the reference of `gt28-l3`, sector 0, at several quanta (2 January 2027, one pod a study,
runs `gtq1` and `gtq2`; Renode's own processor seconds for 8 virtual seconds and eleven machines):

| Quantum | Watch as in `gt28` | Watch from this directory |
|---|---:|---:|
| 10 us (the image of record) | 283 | 203 |
| 50 us | 155 | not flown |
| 100 us | 142 | 36 |

- The two watches give the same counts (0, 40, 40, 4176 bytes, none late) and, at the same quantum, the same four logs byte for byte.
- From 10 to 100 us the verdict and the epochs heard stay; gateway 0 counts 167 valid packets for 168, 58 refused clones for 61
  and 27 refused replays for 26, and its clock lines move by 1 ms.
- One sector and one firmware. The next image (`w382-gt29`) repeats it at eight more.
