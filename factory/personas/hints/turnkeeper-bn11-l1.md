# Level 1 hints, from orientation to the last detail

## Hint 1
(all checks) Do the pure functions first and run `bash tests/run.sh` until every case passes. The
grader does not fly the simulation while one is red. Read the worked examples byte by byte.

## Hint 2
(`host-tests`) Both check values are reflected CRCs: take the lowest bit, shift right, and when the
bit that fell out was 1, combine with the polynomial. The two differ only in width, polynomial and
start value. The function returns the value before the inversion; the builder inverts it.

## Hint 3
(`host-tests`) A receiver is a small state machine that is fed one byte at a time. Keep the bytes of
the frame in `struct tk_rx`. First hunt for `55` then `FF` (a second `55` may start it again), then
collect the header, check it, and only then believe the length.

## Hint 4
(`ignores`) A header with a wrong check value means start hunting again. A good header with a length
over 16 is for somebody else: count through all of its data and both check bytes without looking at
them, and it is not delivered to you, so that nothing inside it is taken for a frame.

## Hint 5
(`frame-gap`) Each byte comes with its time. If too long has passed since the previous byte, what
you have collected is dead: forget it, including a count you were running through.

## Hint 6
(`run-completes`, `idle`) Your node is a loop that waits for the next byte, hands it to the receiver
and acts when a frame is complete. Block while there is nothing to do: `tk_bus_get` can wait for
you, and a loop that asks with `K_NO_WAIT` and asks again never lets the processor rest.

## Hint 7
(`turn`, `poll-answer`, `token`) Three frames for you ask something: a poll (answer it), a token
(use it) and a request. Look at the destination before anything else; the broadcast address is not
yours.

## Hint 8
(`token`, `outbox`, `one-frame`) With the token: ask the queue once, send that report if there is
one, then pass the token. The pass comes last: once you have passed it, you may not send.

## Hint 9
(`reply`) Check the request's length and operation, read the point when the request arrives, and
answer with the same point and tag. A value you read earlier is not an answer to this request.

## Hint 10
(`postponed`) A slow point takes about 300 ms; answer the request at once with Reply Postponed
(type 7) and let another thread do `tk_point_read`.

## Hint 11
(`deferred`) Keep ready slow answers in a queue; with the token send one deferred answer, for
example before a queued report, and only while holding the token; two requests can be waiting at
once.

## Hint 12
(`one-frame`) One data frame a token: if a deferred answer and a queued report are both ready,
send one of them this turn and the other with a later token.

## Hint 13
(`token`) Do not sleep before a frame. A sleep of some milliseconds is inside one limit and still
adds up over a turn, frames wait behind it, and the token is used late.
