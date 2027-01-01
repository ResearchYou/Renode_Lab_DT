# Journal of Darius Stan

## Block 1, start (~min 0)
Read the problem statement quickly; saw the table of two new functions with examples.
The rest is a wall of text about MS/TP. The examples are clear enough, let me just write
the two new functions in tk_frame.c and submit like a Codeforces problem. The first one
is basically next number wrapping at 15 and skipping self. Second is a linear formula
from the examples: 500000 + 10000*self. Let me try, maybe the whole thing passes.

Changed tk_next_address and tk_slot_us (source: problem.md "What you write" examples).
Expect: host tests green, then the twin will still show lots of red checks probably.

## Block 1, after run 1 (~min 15)
Run 1: 16 of 22 checks green! The two functions passed, and all the level 1 checks are still
green. Red: retry, search, new-master, lost-token, sole, poll-rate. All the "bus went silent"
things. Took hint 1, it says make a list of deadlines: successor start, polled station, own
slot, alone. Sounds like a state machine with a timer. Started writing states/helpers in
turnkeeper.c (pass_token, poll_next, start_search), not runnable yet. Ran out of my typing
allowance for this block, will finish tk_run next block.
Feeling: confidence 3/5, frustration 2/5. Cool sim tho but lots of text.

## Block 2 (~min 34-65)
Added the token-use logic: every 50 of my tokens poll a rotating address between me and
successor; answer to a poll (search, poll, or alone) becomes successor and gets the token.
Added TK_POLL_REPLY handling. Still need the timer loop in tk_run to actually fire retry,
search, slot and alone deadlines. No run yet.

## Block 3 (~min 65-93)
Wrote on_timeout(): retry once after 27 ms then search, next search poll every 27 ms,
after 15 polls alone, alone sends report + polls next address every 27 ms, poll timeout
passes token to old successor, idle silence makes token. Need to replace tk_run with the
timed wait loop next block.

## Block 4, before run 2 (~min 93)
Replaced tk_run with a timed tk_bus_get loop: waits until the next deadline (my slot when
idle, otherwise state deadline), feeds RX bytes and updates last bus byte time.
Expect: at least retry/search/lost-token/new-master/sole to go green, maybe all 6. Let's see.

## Block 4, after run 2 (~min 103)
21 of 22 green, only sole red. In bus.log I saw my node did the 15 search polls and then went
totally silent. The search-end branch set the alone state but the wait computed was negative
and got passed as a huge K_USEC timeout, so it slept forever instead of polling/reporting.
Added a negative clamp in tk_run. Expect sole green, 22/22.

## Block 4, after run 3 (~min 120)
22/22, 55/55, all green! The negative-timeout bug was it. Reading bus.log was actually
useful once I knew RX were my own frames (that confused me for a bit). Done, team gets
full points. Writing feedback.
Feeling: confidence 5/5, frustration 2/5. Too much text in the statement but the sim is cool.