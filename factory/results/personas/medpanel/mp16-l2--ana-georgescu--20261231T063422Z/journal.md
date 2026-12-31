# Journal of Ana Georgescu

## Block 1, pre-run (~min 5)
Read the whole statement once. Pure functions look done (host suite should pass); the work is all in `medpanel.c`: per-condition hysteresis + 100 ms qualification, latch on onset, ack clears latches, silence 2.0 s, buzzer toggling at priority half-period, lamp = annunciated. Kept the 10 ms poll grid and the 30 ms key debounce from the starter. Note for mentors: the starter's `MP_COLUMNS+1` buffer usage is right (snprintf NUL dropped), good example of the trap in the statement. Will check with `check` then one `run-twin`.

## Block 1, pre-run (~min 15)
Doing: implemented raw hysteresis state per condition, 100 ms qualification timer on both edges, latch set at active onset, ack clears all latches, silence mutes 2.0 s, buzzer toggles at priority half-period (restarts on resound), lamp = annunciated. Typed 126 lines which is over my 80-line pace; this block will cost ~31.5 min, fine.
Check: host suite 21/21 green.
Expect: build/run complete, all checks likely green on first pass.
Source: problem.md rules R5-R13 and conditions table.

## Block 1, post-run (~min 34)
Result: 36/36, all 17 checks green on the first run. Host 242/242 internal cases.
Feeling: confidence 5/5, satisfaction 4/5. The spec is precise enough that a straight state machine maps one-to-one onto the rules; no hint needed.
Mentor notes:
- The starter's 30 ms debounce on the 2-bit encoder state works because the plant drives detents slowly enough; on real hardware a fast turn could skip states through the 30 ms window. Worth explaining that `mp_debounce_step` is a level debouncer, not a per-edge quadrature filter.
- Buzzer pattern restarts on re-sound and phase-resyncs on priority change; students will likely get edge spacing wrong by resetting the timer in the wrong branch.
- Silence expiry while still annunciated must force an ON edge immediately, not wait for a toggle.
- Physical realism: a real infusion pump would never allow a single 2.0 s silence to be silently extended forever by repeated presses while latches persist, and PB5 direct tone has no volume/priority cadence beyond on/off. Also lamp driven synchronously with display in the same 10 ms loop is fine; SPI writes on the same loop could add jitter on real hardware when the display is updated every frame.
- Students will most likely struggle with the band hysteresis raw-state update and with treating "annunciated = active || latched" consistently for display, buzzer and lamp.
Next: write feedback.json if asked.
BLOCK DONE

