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

From round `bn11-l1` (1 January 2027, six of six passed, five at the first judged run).

6. **A slow point needs a second thread, and the statement hides it in a subordinate clause.** "`tk_point_read` may be called from any thread"
   is the only hint; three of six sessions named it as the hardest moment and the one lost run is this. Say what it costs, not how to
   solve it: "while it sleeps, the thread that called it serves no token and no poll".
7. `tk_slot_us(uint8_t self)`: its argument is a station address; rename it `station`, and leave it out of level 1's header, where nothing uses it.
8. `tk_outbox_get` **removes** the report it returns: say so in the header and beside R4.
9. "Reply Postponed" (type 7, the answer at once) and the postponed value (type 6, later) read like one thing. Name them
   apart in the terms, and use the two names everywhere.
10. "ignored (R8)": say "row R8 of the table" the first time. Explain MS/TP's usage delay in the terms, and that `value_hi` is the high byte.
11. Which waits `tk_bus_get` allows, as a sentence instead of an example.
12. The compile check of item 3 was asked for again (one session).
13. On a pass the report gives no time: worst first byte after a token, worst answer to a poll, longest wait of a report, each with its limit.
