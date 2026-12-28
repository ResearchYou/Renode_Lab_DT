# Level 2 hints, from orientation to the last detail

## Hint 1
(all checks) Write `tk_next_address` and `tk_slot_us` first: `bash tests/run.sh`. Then list what
your node waits for when the bus is silent: a successor to start, a polled station to start, its own
slot, its next turn when alone. Each is one deadline and one thing to do when it passes.

## Hint 2
(`retry`, `search`, `lost-token`, `idle`) `tk_bus_get` takes a timeout: waiting for the next byte and
waiting for silence are one wait. Remember what you sent last and when the last byte or frame was.
A deadline is measured from that, not from when you happened to start waiting. Do not look and look
again until it has passed (`idle`): sleep in that one wait.

## Hint 3
(`retry`) After you pass the token, the successor has 25 to 30 ms to send its first byte. Any byte
means it lives. If none comes, send the token once more; after a second silence give up on it.

## Hint 4
(`search`) Searching is polling: start at the address after the silent one, skip your own, move on
after each silence, and stop at the first reply. The station that replied is your successor: give it
the token at once.

## Hint 5
(`search`, `sole`) If every other address has stayed silent, you are alone. Alone, there is no token
to pass: take turns of your own, send your reports, and keep polling one address now and then.

## Hint 6
(`new-master`, `poll-rate`) The addresses between you and your successor are empty as far as you
know. Count your tokens; every 50 of them, poll the next of those addresses, and remember where you
were. If it answers, it becomes your successor and gets the token.

## Hint 7
(`lost-token`) The slot is yours only if nobody else has spoken: every byte on the bus starts the
silence again. When your slot comes, you are the token holder and you do not know a successor:
find one.

## Hint 8
(`postponed`) Send Reply Postponed at once for a slow point and hand the read to something else that
may sleep 300 ms. The kernel has queues and threads for that.

## Hint 9
(`deferred`, `one-frame`) The finished answer waits until you hold the token; then it is the one data
frame of that turn, ahead of a report. Several may be waiting, and two requests may be open at once:
leave room for more than one.

## Hint 10
(`turn`, `ignores`) The thing that reads must not send. Only the part of your node that knows whether
it holds the token puts bytes on the bus.
