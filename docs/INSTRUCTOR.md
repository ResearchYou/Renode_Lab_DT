# TurnKeeper: notes for the instructor

## What each level is about

**Level 1** is framing and turn taking. The usual failures: the length or header check wrong
(everything fails: the host suite says which), no drop time for a cut frame, answering frames that are
not addressed to the node, sleeping before a frame, a slow read in the thread that serves the bus
(since bn08 three of level 1's six requests are for slow points). **Level 2** is liveness by silence
alone. The usual failures: a search that stops at the first silent address, forgetting to poll for
masters.

Read the failing checks in the order of the statement: one missing piece often fails seven checks at
once (a successor that is not searched stops the ring).

## A student asks: why does my data for a slow point fail `turn`?

A slow point takes about 300 ms to read. A node that reads it where it serves the bus sends the
data when the requester has moved on and the token is elsewhere (or the node has been passed over
and the next frames are queued): the data goes out without the token (`turn`), the polls and tokens
of those 300 ms go unanswered (`poll-answer`), and no Reply Postponed was sent (`postponed`,
`deferred`). That is the row `slow_in_bus_thread`. The cure is level 1's own work since bn08: Reply
Postponed at once, the read in another thread, the data with a later token. Until bn06 this was
level 2's work, and all six personas passed the old level 1 at their first run.

## A student asks: what is left for level 2?

Level 1's solution with level 2's two functions written fails exactly the six checks that are new
at level 2 (`retry`, `search`, `new-master`, `lost-token`, `sole`, `poll-rate`) and passes the rest,
slow points included (flown at seeds 1 and 2 on `bn08-l2`).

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
| 1 | `single_reader`, `postpones_all` | as at level 2 (bn08) |
| 1, 2 | `report_first` | with a report queued and a slow answer ready, the report goes first (bn08) |
| 2 | `poller_1ms`, `waits_10ms` | as at level 1: every reaction up to 1 ms or 10 ms later |
| 2 | `cycle_compare` | the deadlines finished on the cycle counter, the last 1.5 ms busy |
| 2 | `polls_every_25`, `gap_descending` | the gap polled twice as often, or downwards |
| 2 | `postpones_all` | every request answered Reply Postponed |
| 2 | `sole_polls_300ms`, `sole_polls_40ms` | alone, one address each 300 ms or 40 ms |

A loop that never sleeps fails `run-completes` and `idle`: the run is stopped at the first pace mark after 1 s
(1.6 s of 8, 2.6 s of 26), or, for a `k_yield` loop at level 1, at the processor budget after 1.0 s.

## Passes, but outside what the statement asks

Measured on the twin (bn04), where the reference's second token comes 25.5 to 26.0 ms after the first:

| Row | Second token, us | Search poll, us |
|---|---|---|
| `wait_20ms` (under the 25 ms asked) | 19634..19998 | 19998..19999 |
| `wait_38ms` (over the 30 ms asked) | 37990..38009 | 37997..37998 |

A settle sleep before each frame is not harmless: the sleeps add up over a turn (`sleeps_20ms`
fails `token`, `turn`, `poll-answer`, `deferred` and more).

The lab catches every wrong firmware of the matrix by a run check at both seeds. One host case is
drawn: a length read from one byte passes the host suite in about one evaluation of nine and then
fails `ignores` and `turn` in the run.

## Grading

One evaluation flies one drawn seed. A red host suite ends it before the simulation. It is void (run
it again) when the emulator or the grader fails, when a trusted event of the stations is missing, or
when a run is stopped at its processor budget that labkit 1.11.0 does not count against the firmware:
a budget stop is the firmware's when no pace mark was read and less than half of the plan was reached,
when the processor was busy more than half of the time at a mark, or when from some slice on every
slice cost more than five times the dearest before it, together at least half of the budget (a loop
that began late, for example one of resets). Such a stop fails `run-completes`; `idle` also fails when the
measured load is over half, as for any other run.

The run is cut into ten slices; after each the script reads how much of the time so far the processor
was busy. Above **90 %** the run ends: `run-completes` fails with the kit's sentence, `idle` with the
share, the other checks are not run. The reference and the accepted designs are at 1.6 to 3.3 %. `idle`
itself (at most half, over the whole run) is unchanged; the busy limit only ends early what would fail
it anyway.

The processor budget is **50 s** and **150 s**: three times the dearest accepted design, up to the next
10 s (`drop_25ms` 13.8 s, `cycle_compare` 48.4 s; the reference needs up to 12.6 and 26.0 s). All
numbers: [MEASUREMENTS](MEASUREMENTS.md#labkit-190-proof-tk09-images-k19-tk09-l1--k19-tk09-l2).
