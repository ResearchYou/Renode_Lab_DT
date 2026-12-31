# Hint ladder: QuakeNet level 2

## Hint 1: where to start

The header, the tests and the makefile of level 2 are in your starter. Include `quakenet2.h` in both
source files and write the functions with empty bodies, so that `make` links. Do the parser first:
`make` covers it completely, without the emulator. The network starts only when the host suite is green.

## Hint 2: what a wrong length does to a parser

Take the bytes `7E 14 3B C4 91`, then a beacon. A parser that has believed the length 0x14 waits for 24
bytes: five of junk, 14 of the beacon and five of something else. By then the beacon is over. Which
bytes would the parser have to look at again, and when? Waiting for the 24 bytes is too long.

## Hint 3: a parser without a state to lose

A beacon always has 14 bytes. Keep the last 14 bytes and the times they came at. After every byte ask:
are these 14 a beacon of n7 (start byte, length, type, sender, CRC)? The first of the 14 times is the
one the clock model needs. `qn_frame_decode` does the checks.

## Hint 4: how long the ratio has to hold

A burst of 0.5 s stays in the 0.5 s window of the STA for up to 1 s, and the band-pass rings a little
after it. Print the longest run of ratios >= 4.0 for bursts of several frequencies, then for an
arrival, and put your limit between the two. The time to the PICK grows with it: 3 s are allowed.
The pick time stays the first crossing minus 25 samples.

## Hint 5: Pd is far too large

White noise of the acceleration becomes noise that grows as 1 / f^2 in the displacement: at 0.1 Hz it
is 400 times that at 2 Hz. A high-pass has to remove everything below the P wave, but not the P wave,
which begins at about 1 Hz. One in front of each integration is enough; a third behind the last makes it safer:
`qn_biquad_init_highpass` is in `quakenet.c`. Try corners from 0.1 to 3 Hz in `test_level2.c`. The 1 g of
gravity is a step at the first sample; after 20 s it is gone.

## Hint 6: units and windows

1 mg is 9806.65 um/s2; each integration divides by 100 samples per second. The result has to be the
peak of the 300 samples from the *pick* on, but the pick is known only 1 to 2 s later: keep the
last few hundred values of |displacement|. For the peak of the PICK the detector already keeps the
squares of its last 1000 samples.

## Hint 7: the AMP

Keep the sample index of the pick next to the PICK's payload. In `process_sample()`, when 300 samples
from it on are in, copy the first four bytes of the PICK's payload, add Pd and mark the AMP as queued.
In `serve_slot()` send it when no PICK is due in this slot; the HEARTBEAT follows as before.


## Hint 8: the detector bench

Your detector is run a second time on eight 60 s traces from the run's seed, with no network.
There are events with P anywhere from 15 s, events with a knock or truck 11 to 40 s before P, and
knocks with no event. A fixed "no pick before sample 2800" misses the early P; 76 samples confirms
the knock; the reference needs 140 samples to reject a knock and still confirm a P, and picks the
first crossing minus 25 samples. The bench links only your `quakenet.c` and headers.