# Journal of Ana Georgescu

## Block 1, start (~min 0)
Read problem.md once, then the two headers, mp_io.c and test_pure.c.
Notes: the pure-function contracts are precise (30 ms window counted from first sight of the
new raw value, 450/70/30/15 thresholds inclusive, Gray table 0,2,3,1 clockwise). Display
writes need whole rows (24 chars, no NUL). Encoder bounce is handled naturally by the full
quadrature table since one-line bounce nets out; I'll decode in the input-edge callback and
accumulate signed quarter steps, drain them under irq_lock in the main loop. Push debounced
with mp_debounce_step polled at 10 ms; toggle only on accepted press (out==1). 10 ms loop is
well inside the 400/500 ms limits and sleeps every iteration. Realism: in Zephyr I'd normally
use a GPIO callback + work queue or a k_timer instead of a 10 ms polling thread, and
mp_display_write hides SPI framing; that is lab scaffolding, fine. mp_now_us reads a
software-extended cycle counter under irq_lock, OK unless a stall exceeds the 1 s keepalive.

Doing: wrote the five pure functions and the panel loop, rows cached and rewritten whole.
Expect: host tests and check green.
Result: check 21/21 host cases pass. run-twin first try: 17/17, all 9 checks pass, 215/215
hidden host cases. Took 13.9 s CPU wall on the twin, well under budget.
Feeling: confidence 5/5, satisfaction 5/5. Clean lab, no weird hardware behaviour seen.
Mentor notes (realism / what students will struggle with):
- Pure functions are well specified and the sample tests cover the corner cases, so a strong
  student gets them fast; the 30 ms debounce edge semantics ("from the first call that saw the
  new value", accept at exactly 30000) is the easiest place to be off by one poll/ms.
- The easiest wrong shortcut is to decode in a 10-20 ms poll loop: if the model emits quarter
  steps faster than the poll, two lines change between reads and mp_decode_step returns 0.
  Sampling on the input edge callback avoids that; students who poll may lose turns only on
  fast turns, which looks like a random bug.
- Encoder bounce: full quadrature table without debounce works because a one-line bounce nets
  out, but the intermediate rate values are visible in panel.log; a student might mistakenly
  add a 30 ms debounce on A/B and then fail the 500 ms limit on fast turns, or debounce each
  line and create fake steps. This is the main conceptual trap, and worth explaining.
- Push switch must be debounced with mp_debounce_step or equivalent; toggling on raw edges
  double-toggles and is easy to hit.
- Display: forgetting the NUL byte (shown as '?') and forgetting to pad/clear row 1 after a
  longer alarm are the classic mistakes; the statement warns about both.
- Realism: the twin is tame (clock runs, no ISR races), the 10 ms sleep loop with callback
  decode is not how I'd ship on nRF52 (I'd use a work queue/timer and a proper state machine),
  but it maps well to the exercise. Alarm timing (400 ms) and rate timing (500 ms) leave huge
  margin for a 10 ms loop.
Next: none, solved in one block.

BLOCK DONE