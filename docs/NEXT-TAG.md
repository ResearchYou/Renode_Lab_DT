# For the next image (after `tm15`)

From level 2's round of 1 January 2027 on `tm15`: six sessions, all passed, two at the first run, no hint. None of this is wrong in
`tm15`; it waits for an image that has another reason too.

1. R11: say what happens at power-on. STATUS has POR_SEEN set then, and the rule speaks of a brown-out only: clear it without a line.
   A line there counts as a second `FAULT POR` and fails the check (`por` in `trusted/tools/checks.py`), and the statement does not
   say so. Three of six ask (Ana, Andrei, Sofia). First on this list: it is the one that could cost a right firmware its check.
2. Datasheet: write out "W1C" (write 1 to clear) and "OSR" (oversampling ratio) where the register table uses them.
3. Datasheet, section 8: the general rule beside the example. The newest of `n` samples drained after a watermark interrupt at `t`
   was complete at `t + 10 (n - 4)` ms.
4. Report: when the first run ends at the chip's identity, say that the other checks were not reached because of it, and print the
   value read (`0xFF`: the chip is not ready yet, datasheet section 10). Four of six lost their first run there and read eight red
   checks.
