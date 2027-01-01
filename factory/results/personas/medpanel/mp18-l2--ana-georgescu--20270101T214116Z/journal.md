# Journal of Ana Georgescu

## Block 1 (~min 8)
Read problem.md once, skimmed renode README and starter. Level 1 poller with 10 ms absolute grid; pure functions already pass the spec as written (debounce 30 ms, decode table, trip table, priority tie by index). My work: per-condition hysteresis + 100 ms qualification on both edges, latch on onset, ack clears all latches, silence 2.0 s mute with re-sound, buzzer pattern by shown priority (H 100 ms, M 250 ms, L 500 ms), lamp on annunciated.
Realism note: 10 ms poll is a bit coarse for a 100 ms buzzer half-period, but the rule allows it; on real hardware I'd use a hardware timer compare for the buzzer. Also starter debounces the 2-bit encoder state as a whole (30 ms window) rather than decoding edges — fine here since level 1 passes, but on real hardware a fast turn could skip states; I'll note it if encoder fails.
Did: edited medpanel.c only. Expect: host-test unaffected, level 1 checks stay green, new checks mostly green; possible timing edge on buzzer or latch ordering.
Feeling: confidence 4/5, frustration 1/5.
Result: 36/36, 17/17 checks, run 1. Everything green including buzzer, latch, silence, resound, spike, hysteresis.
Realism note for mentors: the twin is tidy; a real plant would give rawer timing jitter and the encoder would need edge-level decode rather than a 30 ms state debounce for fast turns. Students will struggle most with the distinction active vs latched vs annunciated (ack keeps an active alarm shown, clears a latched cleared one) and with silence expiry re-sounding at the current priority half-period. Also the 100 ms qualification timers must run on both edges (trip and clear), otherwise hover-on clears.
Feeling: confidence 5/5, frustration 1/5. Clean first try, 32.2 min of session time charged due to typing over pace.
Next: write feedback.
BLOCK DONE

