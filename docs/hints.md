# Hint ladder: PinVault

Take them in order inside a topic. Each goes further than the one before it.

## Hint 1: where to start
Nothing is simulated until `native-tests` is green, so begin with `pin_check.c` and `policy.c`. `bash firmware/tests/run.sh`
tests both in a second.

## Hint 2: the policy in two numbers
`struct policy` needs nothing more than it has: how many wrong entries in a row, and until when the lock is locked. Three of the
four functions are at most three lines. After a lock-out the count is still five: what does the next wrong entry make of it?

## Hint 3: digits
The entry comes digit by digit, the PIN of the slot in one word with a digit per nibble. Bring both into the same form.
What does `HUB_PIN_EMPTY` look like in that form, and can a keypad type it?

## Hint 4: the bolt
`main.c` calls `lock_tick` when the time you return from `lock_next_ms` has come, and after every entry. So `lock_tick` has to
ask whether it is time yet. Keep one variable: when the bolt closes. What does a second `OPEN` do to it?

## Hint 5: what a thief with a battery sees
Write down what the lock knows at each line of your `lock_entry`, in RAM and in the store. Then pull the battery after each line.
At which lines has the thief learnt something that the store does not say?

## Hint 6: the battery, further
There are two orders in which the answer and the record can be written. In one of them there is a moment in which the thief
has the answer and the lock has nothing. The same question goes for the record of a right entry.

## Hint 7: coming back
Only `journal_open` knows what happened before the power came on. Hand its number to `policy_boot`. The clock starts at zero,
so the time at which the last lock-out began is lost; the statement says what to do instead.

## Hint 8: one time for every PIN
A loop that stops at the first difference tells how far it got. So does a counter that goes up in an `if`. The loop must
look at all six digits, and nothing in it may be skipped or repeated because of what it sees.

## Hint 9: without an `if`
Two digits are equal when their exclusive or is 0. Collect the six results in one variable without asking about any of them,
and ask once at the end. Collect them with an operation that can never return to 0 again.

## Hint 10: the difference that stays
If `constant-time` is still red, the report says which digit makes the difference. A last digit points to a compare in two parts,
for example `memcmp` or two words. Look also at what you do between the compare and the answer: does it depend on the number of
right digits?

# Level 2

## Hint 11: draw it
Two pages, 32 places in each. Mark the newest whole record. Which page may be erased, and which never? With that rule,
what does the lock know at every moment of a turnover?

## Hint 12: which record is the newest
Not the last one in the store: after the second turnover page 0 is newer than page 1. A record says itself how old it is, and
whether it is whole.

## Hint 13: what a cut leaves behind
A word that was half programmed is not 0xFFFFFFFF any more, and programming it again can only clear more bits. Where does the next record go?

## Hint 14: a page that looks empty
A cut in an erase leaves the first half of the page erased. Its first record looks free, and so do the next fifteen.

## Hint 15: the empty slot
`slot-hiding` compares an empty slot with a wrong PIN on a used one. If it is red, look for an `if` that asks for `HUB_PIN_EMPTY`.

## Hint 16: what is older than a page
A wrong entry is followed by the next record soon. A PIN that was changed in spring is not. Which records of the page you erase
does nobody repeat?

## Hint 17: copies and cuts
You copy what must be kept into the new page. The power goes after the second of four copies. How does `journal_open` tell this page
from a finished one? Think of something that you write last.

## Hint 18: the lid
`lock_next_ms` can ask for more than one time. When the lid opens, ask to be called a little later than a bounce lasts; when it closes, take that back.
