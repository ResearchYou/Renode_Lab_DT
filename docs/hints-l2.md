# Hint ladder: AquaLine, level 2 (the Modbus master)

## Hint 1: where to start
Two files: `mb_transact` in `transact.c`, then the five TODOs of `sched.c`. `firmware/tests/run.sh` tests both in a
second on a clock and a bus that are made up, and names the function that breaks a rule. Get `mb_transact` right first: the
schedule cannot keep its periods while a lost answer costs the wrong time. The twin run is for what the host cannot
show: five devices that really wait for each other.

## Hint 2: three kinds of answer
Sort every answer before you decide anything: good (`MB_PARSE_OK` and `valid` agrees), an exception (`MB_PARSE_EXCEPTION`, the
unit is alive), everything else (no answer, a bad CRC, a frame that is not for you). Only the last kind counts towards the
three requests. A busy answer to a caller that passed `busy` starts the same request again and counts as nothing.

## Hint 3: 50 to 200 ms is measured from request to request
The time between two requests is your wait for the answer plus your pause. With a silent unit the whole wait passes; after a bad
CRC the answer is there in 5 to 20 ms, so the pause alone must be 50 ms or more. Choose the two numbers so that both
cases stay well inside 50 and 200 ms, and remember that three silent requests hold up every other unit.

## Hint 4: a schedule is a grid
Give every unit its own next due time. When its action has run, move that time on by whole periods from where it was, not from
the moment the action ended: otherwise every delay is added to all later polls and the average period grows. If the new time
is already past, step on until it is not; that is the difference between "late once" and "a burst". `sched_due()` is the
earliest of the due times, and `sched_run()` runs the unit it belongs to, not the first one in the table.

## Hint 5: an offline unit has another clock
While a unit is offline its next request is due one second after its last one, and `last_try_us` says when that was. The
transaction of a silent unit takes about half a second itself, so do not add the second to its end. When the first good answer comes the
unit goes back to its own period from now.

## Hint 6: the analyzer's memory
Going offline and coming back both make the last `STATUS` worthless: `sched_analyzer_valid_set(false)` in both. The given
actions also look at the unit's `online`, so no check turns red without the call; what must be right is `online` itself. If
`failsafe-dose` or `interlock-invalid` is red, print when `sched_offline(3)` and `sched_online_again(3)` ran.

## Hint 7: the alarm and the heartbeat share one action
`sched_alarm_changed()` asks for an HMI write within 200 ms. Each write is also a beat, so the regular write may move, but
never so far that 1.8 s pass without one. Bring the HMI's due time forward if it is later than the alarm allows; never
push it back.

## Hint 8: which check speaks of which rule
- `poll-period`, `poll-coverage`: units 3 and 4 wait for something. Look in `output/logs/n5.log` at what was on the bus in the gap.
- `response-timeout`: the pause of hint 3, or the probe of hint 5.
- `corrupt-frame-rejected`: a bad CRC was taken, or unit 1 was asked again too late.
- `offline-detected`: bit 0 late means three requests take too long; never cleared means that `sched_online_again` is not
  called on a good answer.
- `busy-retry`: the write was repeated before 50 ms had passed, or the busy answer was counted as a loss.
- `scada-mirror`: the values were old when the HMI was written. Usually units 3 and 4 were asked too rarely.
- `frame-gap`: something was sent past `bus_send()`.
