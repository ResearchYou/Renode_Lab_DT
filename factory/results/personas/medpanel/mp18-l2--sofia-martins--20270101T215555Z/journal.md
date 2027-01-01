# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading the statement twice. This is a lot of new vocabulary for me. Terms I looked up in the
Terms table and rules: quarter step, detent, quadrature (A and B), debounce, trip/clear
threshold, raw condition, band, hysteresis, minimum duration, active, latch, annunciated,
acknowledge, silence, re-sound, half-period, priority H/M/L, set rate, step, push switch,
measured flow, window, clear, crossing, onset, spike, hover, episode, buzzer, lamp, edge,
sounding, stretch, pattern, silenced, expiry, operator event.

Abbreviations / units that I could NOT find defined in the statement:
- `uL` (for air) — I assume microliter, the unit is used but never spelled out.
- `mL/h`, `mL`, `mmHg`, `%` — standard units, fine.
- `PC0..PC4`, `PB5`, `PB6`, `PA4..PA7`, `PC10/PC11`, `SPI1`, `USART4` — hardware pin/port names,
  not explained in the statement itself (renode/README explains some of them).
- `IRQ context` (in `mp_on_input` table row) — "interrupt context" is not defined; I do not
  know RTOS/interrupts, so I will just poll in the main loop instead of using `mp_on_input`.
- `BZ`, `LAMP`, `IN`, `EV`, `D`, `S`, `STAMP`, `END` — log tags, explained only in the
  "How to run" section.
- `tick` (500 us tick) — I infer it is the clock step of `mp_sleep_us`.
- "chatter" (R7) — I read it as the display/buzzer flickering on and off near a threshold.

What I understand mathematically:
- Each condition c has trip T_c and clear C_c (inclusive):
  occlusion pressure high T=450 C=400; air high T=70 C=40;
  reservoir low T=30 C=45; battery low T=15 C=25.
- Raw trip: high -> v >= T, low -> v <= T.
- Safe (clear): high -> v <= C, low -> v >= C.
- Hysteresis: when active, stay active until safe; when inactive, only turn on when raw trip.
  So the "want" state is `active ? !safe : trip`. In the band (400,450) for occlusion,
  want = previous state.
- Minimum duration: want must stay unchanged for >= 100000 us (100 ms) continuously before
  active changes. A shorter pulse resets the timer.
- Latch: set latched[c]=1 at active onset; latch stays even when active clears; cleared all
  at once on acknowledge key press. Annunciated = active || latched.
- Row 1 uses the priority among annunciated conditions.

Equations for the timers (I write them before coding, as usual):
  if want != want_prev: want_prev = want; since = now
  if active != want_prev and now - since >= 100000: active = want_prev; if active: latch = 1

Plan for this block: implement the 100 ms qualification + hysteresis + latch + acknowledge,
and show row 1 from annunciated. Leave buzzer/lamp/silence for the next block.

## Block 1, run 1 (~min 18)
Doing: implemented `field_value`, `clear_met`, the 100 ms timer per condition, latch at onset
and ack clearing all latches; row 1 now uses annunciated (active or latched). Buzzer, lamp and
silence are still TODO.
Expect: hysteresis, spike and priority should turn green; onset, latch, ack, silence, resound,
buzzer and lamp still red because I did not touch the outputs.
Result: exactly that. 19/36, 10/17 checks green. hysteresis, spike and priority are green.
The failures all name the missing outputs: "buzzer not on within 400000 us", "lamp off while an
alarm is annunciated", "only 0 of 4 priority stretches judged". The timing of the row 1 change
is fine (priority green).
Feeling: confidence 3/5, frustration 2/5. The equations matched the simulator; I just need the
buzzer, lamp and silence code.
Next: buzzer pattern at the priority half-period, lamp on annunciated, silence mute 2.0 s.
BLOCK DONE

## Block 2, run 2 (~min 48)
Doing: added the buzzer and lamp outputs. Half-period by shown priority: H=100 ms, M=250 ms,
L=500 ms; buzzer starts ON at annunciated onset, toggles every half-period, off when nothing
is annunciated or while silenced. Lamp ON whenever annunciated. Silence key press while
active||latched sets silence_until = now + 2,000,000 us; press with nothing annunciated does
nothing. Ack still clears latches and does not touch silence_until.
Expect: all remaining checks green; resound at press+2.0 s, within the 2.8 s limit.
Risk: pattern on priority change resets next edge to now+new half, allowed by statement.
Result: 36/36, 17/17 checks green! All 7 previously red checks turned green: onset, latch, ack,
silence, resound, buzzer, lamp. Simulator reached 20.7 s, busy 0.69%.
Feeling: confidence 5/5, frustration 1/5. I am quite relieved: the maths was the easy part,
the hard part was reading the English terms carefully (annunciated, latch, silence, re-sound,
half-period). I did not need any hints.
Problems with the statement I would report: `uL` and `IRQ context` were never defined; the
difference between "silence" as a key press and "silenced" as a state needed reading the
Terms table twice; "`first and last 400 ms of a stretch are not judged`" was not something
I could check myself without the report.
BLOCK DONE