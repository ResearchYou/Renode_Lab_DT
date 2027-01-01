# For the image after bn11

From round `bn11-l2` (1 January 2027). Statement and given files only; no check changes.

1. **R11 does not say what "start" is.** Four of six sessions sent their token again although the successor was already
   talking: its first frame was corrupted (`badhdr`, `badpoll`, `baddata`) or long, and only valid frames had counted as a start. To say
   in R11: the successor has started when its first byte is on the bus, whether the frame turns out valid or not; the same
   holds for the silence of R10 and for the answer to a poll in R12.
2. **`RX` and `TX` in `bus.log`** are named from the bench's side: `RX` is a byte of yours. Two sessions read it the other way round.
   Say it in the first line of the log's table, or name them `YOU` and `BUS`.
3. The sample host suite compiles `tk_frame.c` only. A name defined twice in `turnkeeper.c` showed up in the twin build and cost a run: let
   `tests/run.sh` also compile `turnkeeper.c` for syntax, if the host has the headers.
4. Wishes: a timeline of a lost token; the lines of `bus.log` around the time a reason names, in the report.
5. The level 2 statement is not complete on its own: it points to level 1 for the frame, CRC, MS/TP and the interface, which the
   participant of level 2 does not have. Repeat the definitions, and define successor, poll and slot beside R10 to R13.
