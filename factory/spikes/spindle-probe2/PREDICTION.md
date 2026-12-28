# mt02 prediction, before the first pod (28 Dec, about 07:10)

P1 (cost, 5 virtual s, one seed). The floor (bridge off, asleep, 10 us model step) costs 20 to 35
processor s, most of it Renode's start and the model's 100 000 steps a second. Current looks at
5000 / 2000 / 1000 Hz cost about 9 / 4.5 / 3 processor s a virtual second above the floor; the
over-current line with no periodic looks costs as the 1000 Hz row or less; the speed law at 200 Hz
saves under 20 % against 1 kHz; a 20 us step saves a third of the model's share, 50 us half; a
firmware that never sleeps costs over 10 processor s a virtual second. The cost is firmware
instructions and interrupts first, the model's step second. A design with a 1 kHz look (L = 3 mH)
and an 8 s run stays under 60 processor s.

P2 (the I/O layer). Edge to new pattern, most: under 30 us in the callback, under 60 us in a thread
(the layer adds the clock read and the call); two runs byte-equal.

P3 (fresh seeds, after its limits are committed). The reference passes on seeds 11..20; a limiter
that looks every 1 ms passes with L = 3 mH; off-until-the-next-look passes the peak but has the
smallest speed margin; the bang-bang speed law fails the speed band on some seed.
