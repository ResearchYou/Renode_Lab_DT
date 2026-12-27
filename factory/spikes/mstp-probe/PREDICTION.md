# bn01 prediction (written 2026-12-28 01:24:43 +0200, before the first pod)

- Q1: (i) poll_out and interrupt-driven sends: the model sees the firmware's 8 bytes with 0 to 1 us
  between them, no baud time (guess 8 bytes within 10 us). (ii) model's bytes, 260 us apart, reach
  the receive ISR with 0 to 100 us latency; guess least 1 us, most 100 us (one quantum).
  (iii) full duplex: nothing lost, nothing reordered; overlap visible only as the model's own
  send interval enclosing the firmware's bytes.
- Q2: (a) poll answer: thread-woken-by-ISR design: median 30 us. (b) token use: median 40 us.
  (c) lost token: k_timer expires up to one tick early: least -500, median -250 us from the nominal
  500 ms + TS*10 ms; k_sleep to an absolute tick: 0..500 us late; cycle busy compare: within 5 us.
  Gradable: regeneration slot to +/- 2.5 ms (a slot is 10 ms), usage and reply deadlines; not
  turnaround (1 ms) as a lower bound, not frame gap.
- Q3: the two runs of each seed are byte-equal on all 3 seeds; the probe firmware passes on all 3;
  reactions: retry after 20..36 ms, regeneration at 550 ms (TS=5), poll answer < 1 ms.
- Q4: all five wrong firmwares caught on both seeds (never-regen: no-token finding; no slot:
  regen-early; answers other's poll: out-of-turn; keeps token: frames-per-token; no watch:
  no retry). The k_msleep(1) poller: not caught by any log check; costs about 3x instructions.
- Q5: 30 virtual s: least 20, median 30, most 50 wall s; Renode RSS 700 MB; evaluation ~60 s wall.
- Q6: at least poll order/frequency, immediate vs postponed reply, receive path, silence timer.
- Q7: go, narrowed to frame order and millisecond deadlines (no bit-time rules). Level 1 about 130
  typed lines, level 2 about 90.
