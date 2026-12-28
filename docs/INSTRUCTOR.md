# TurnKeeper: notes for the instructor

## What each level is about

**Level 1** is framing and turn taking. The usual failures: the length or header check wrong
(everything fails: the host suite says which), no drop time for a cut frame, answering frames that are
not addressed to the node, sleeping before a frame. **Level 2** is liveness by silence alone. The
usual failures: a search that stops at the first silent address, forgetting to poll for masters, a
slow read in the thread that serves the bus.

Read the failing checks in the order of the statement: one missing piece often fails seven checks at
once (a successor that is not searched stops the ring).

## A student asks: why does my level 1 solution fail `turn` at level 2?

Because level 2 asks for slow points (about 300 ms). A level 1 node reads the point where it serves
the bus, then sends the data: by then the requester has moved on and the token is elsewhere (or the
node has been passed over and the next frames are queued). The data goes out without the token
(`turn`), and when the frame before it asked nothing of the node, `ignores` fails too (10 of seeds
1..20). When the token came while the node was reading, the late data is taken as that token's frame
and the report sent with it is a second one (`one-frame`, 4 of 20). Level 1 never asks for a slow
point, so the solution was right there. The cure is level 2's work: Reply Postponed
at once, the read elsewhere, the data with a later token.

## Real MS/TP

BACnet MS/TP (ASHRAE 135 clause 9) uses the same ideas with its own numbers: masters 0..127, a
usage timeout of 20 ms (up to 35 allowed), a slot of 10 ms, no-token time 500 ms, reply delay up to
250 ms, a poll for new masters every 50 tokens, baud rates 9600 to 115200 with a turnaround of 40
bit times, 2047-byte and later extended frames. The lab's numbers and differences are in the
statement; the lab grades those.

## A bus on which you are alone

With every other station gone there is no successor, no token to receive and no silence to hear but
your own. The node takes turns of its own, sends its reports and keeps polling one address at least
every 300 ms; the first station that answers gets the token and the ring is two again. R16 is this
lab's rule, not the standard's.

## Accepted, though not what the reference does

Flown through the image (docs/MEASUREMENTS.md) and passing every check at seeds 1 and 2:

| Level | Row | What differs |
|---|---|---|
| 1 | `poller_1ms` | bytes taken by a 1 ms poll with a sleep |
| 1 | `waits_10ms` | each frame acted on 10 ms after its own end |
| 2 | `relative_waits` | the silence timers as relative timeouts, 30 ms |
| 2 | `regen_by_token` | a lost token remade by a token to the known successor |
| 2 | `single_reader` | one reader thread and a queue of two requests |
| 1 | `drop_25ms`, `drop_90ms` | a cut frame dropped after 25 or 90 ms |
| 2 | `poller_1ms`, `waits_10ms` | as at level 1: every reaction up to 1 ms or 10 ms later |
| 2 | `cycle_compare` | the deadlines finished on the cycle counter, the last 1.5 ms busy |
| 2 | `polls_every_25`, `gap_descending` | the gap polled twice as often, or downwards |
| 2 | `postpones_all` | every request answered Reply Postponed |
| 2 | `sole_polls_300ms`, `sole_polls_40ms` | alone, one address each 300 ms or 40 ms |

A loop that never sleeps fails `idle` (bn06): on `tk_bus_get(K_NO_WAIT)`, with a `k_yield`, or on a
hardware register. The processor budget alone does not stop the first of these.

## Passes, but outside what the statement asks

Measured on the twin (bn04), where the reference's second token comes 25.5 to 26.0 ms after the first:

| Row | Second token, us | Search poll, us |
|---|---|---|
| `wait_20ms` (under the 25 ms asked) | 19634..19998 | 19998..19999 |
| `wait_38ms` (over the 30 ms asked) | 37990..38009 | 37997..37998 |

A settle sleep before each frame is not harmless: the sleeps add up over a turn (`sleeps_20ms`
fails `token`, `turn`, `poll-answer` and more).

The lab catches every wrong firmware of the matrix by a run check at both seeds. One host case is
drawn: a length read from one byte passes the host suite in about one evaluation of nine and then
fails `ignores` and `turn` in the run.

## Grading

One evaluation flies one drawn seed. A red host suite ends it before the simulation. It is void (run
it again) when the emulator or the grader fails, when a run stopped at its budget had come half of
its plan or further (unless `idle` fails on it: then it fails), or when a trusted event of the stations is missing.
