# bn02 prediction (written 2026-12-28 01:49:20 +0200, before the first pod)

- P1: nominal wait W = 20, 25, 30, 35 ms, last byte of the firmware's frame to the first byte of its retry or
  search poll. Sleep to an absolute tick: W-0.5 ms to W+0.02 ms. k_timer (restarted for the rest of W): the
  same. A relative k_msgq_get timeout: W to W+0.5 ms. So a validator window of W_low-5 ms to W_high+7.5 ms
  holds every method, and a statement "25 to 30 ms" is met by any of them at 26 or 27 ms.
- P2: the spike's parser (drop after 95 ms) keeps a frame with a 30 or 60 ms gap and drops one with a 100 or
  200 ms gap; without a drop rule a new frame after a partial one is swallowed (no answer). So the rule can be
  judged from the firmware's answer to the next complete frame: yes, keep up to 10 ms, drop from 100 ms.
- P3: the sole firmware makes its token at about 550 ms, polls 31 addresses 25 ms apart (0.8 s), is alone at
  about 1.33 s, then polls one address every 250 ms (50 tokens of 5 ms). A master that joins at 9 to 11 s is
  found within 8 s (one round of 31 addresses) on both seeds. A 22 s run costs under 60 wall s, under 90
  processor s.
