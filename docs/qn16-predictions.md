# qn16 predictions, written before the flights of each item. Never edited afterwards; measured numbers are added beside.

## Q7, first step (written 26 December 00:50, before any flight)
Change: quake_gen.p_scale() remembers its value per split of shares (it was computed again for every sample).
No draw, sample or truth file changes: no tree's share, no margin and no EXPECTED line moves. A draw of level 2
gets at least twice as fast (profile of 4 seeds: half the time is p_scale).

Measured (profile of seeds 1 to 4, level 2, this host): 270 s before, 123 s after; the same candidate counts
(697, 165, 6311, 537).

## Q1: no constant Pd (written 26 December 00:56, before any flight of the new draw)
Draw, level 2: a run is taken only if the largest Pd of the working stations is more than 2.25 times the smallest
(2.25 = 1.5 ** 2: then no constant is within the factor 1.5 of both).
- The best constant passes 0 of 300 draws (by construction). On the draw before this change: about 1 % (qn15 said
  1.0 % of its 300).
- About 1 % of the seeds get another event (those a constant could pass); the others keep theirs.
- l2/reference: 50 of 50; no margin of margins.json moves by more than 1 % (the four Renode seeds keep their events
  unless a constant could pass them). l2/pd-from-peak: 0 of 50, as before.
- tests/mutations_l2/EXPECTED: no line changes (pd-constant already fails at every seed).

Measured: on the draw before the change the best constant (210 um) passed 3 of 132 drawn runs (2.3 %), and 6 of
132 (4.5 %) held a run that some constant passes: more than the 1 % predicted (~/lab-scratch/qn16/pd-before.jsonl).
Flights of the new draw (fly-q1, 50 draws): l2/reference 50 of 50, l2/pd-from-peak 0 of 50.

Measured on the new draw (seeds 1 to 300, tree 3cfa3b31): the best constant passes 0 of 300; no run has a
largest Pd within 2.25 times the smallest (~/lab-scratch/qn16/pd-after.jsonl).

## Q2: the corners the statement admits (written 26 December 01:10, before any flight of the new draw)
Decision by measurement (185 raw events, ~/lab-scratch/qn16/corners.py): 0.3 Hz is right at all five stations in
none of 112 events, so "every corner from 0.3 to 1.0 Hz" can not be had without another sensor. The statement
says in words what to respect, a corner from 0.7 to 1.0 Hz; the draw and the host suite take no event on which a
corner of that range, in the hints' arrangement or in a fourth-order high-pass with leaky integrators, keeps
less than 15 % of the factor.
- accepted/pd-corner-0.7, pd-corner-1.0, pd-leaky-0.7, pd-leaky-1.0: 306 of 306 each (l2).
- About a quarter of the seeds of level 2 get another event; a draw takes about 1.4 times the candidates that
  reach the corner test.
- l2/reference: 50 of 50; its Pd margin in margins.json stays within 45 % +- 10. l2/pd-from-peak: 0 of 50.
- tests/mutations_l2/EXPECTED: four new `pass` rows; no other line changes.

Measured (fly-q2, 50 draws): the four accepted trees 50 of 50 each, both references 50 of 50, l2/pd-from-peak
0 of 50. The 306 draws are in docs/INSTRUCTOR.md.
Measured on Renode (qn16, seeds 1, 2, 5 and 7): the Pd margin of level 2 is 32 %, not within 45 % +- 10. Seed 7
holds the worst run (logarithm of the ratio 0.274 of 0.405). Above the 25 % of rule 9.

## Q3: a sensor that dies during the run (written 26 December 01:18, before any flight of the new draw)
Draw: the station is one of S1, S2, S6, its sensor reads a flat line from a drawn time between 12.5 and 24 s on.
Bit 0 must be 1 in every HEARTBEAT sent before that and 0 in every HEARTBEAT sent 6 s or more after it.
- l1/dead-is-s2, l2/dead-is-s2: 0 of 50 (S2 reports 0 before it dies, or the dead station reports 1).
- l1/health-limit-0: 0 of 50. references: 50 of 50; the dead-sensor RMS margin stays 100 %, the noise RMS margin
  stays above 95 %; no other margin moves (the pick, sync and slot rules do not see the dead station).
- Every seed gets another run (the dead station and its time are drawn before the event).
- EXPECTED: dead-seen-late as it is (bit 0 stays 1 until 14 s) would pass every run now; its patch becomes "0 only
  from the fourth flat HEARTBEAT on" and keeps always=sensor-health. dead-is-s5 keeps always=sensor-health (S5 works
  in every run now). health-limit-0, health-limit-1, health-window-4s, arm-raw-rms, rms-*: no line changes.
  health-window-4s still fails at every seed (the lid: S1 does not die before its HEARTBEAT at 12 s).

Measured, Q3 (fly.py, 50 draws, ~/lab-scratch/qn16/fly-q3): l1/dead-is-s2 0 of 50, l2/dead-is-s2 0 of 50,
l1/health-limit-0 0 of 50, l1/reference 50 of 50. NOT as predicted: l2/reference 48 of 50. At seeds 10004 and
10018 the dead station sent a PICK: 10 s after the death the LTA window holds nothing, and the ratio of the two
running sums' rounding residues (lta_sum 1.5e-9 mg^2) stayed at 4.07.
Repair (written before the next flight): no ratio while the LTA mean is at or below 1e-4 mg^2 instead of 1e-12,
in the statement, both references and replay.py. No working station's ratio changes (its noise is over 0.05),
so no seed gets another run; both references pass 50 of 50.

Measured after the repair (fly-q3b, 50 draws): l1/reference 50 of 50, l2/reference 50 of 50, l2/dead-is-s2
0 of 50.

## Q7: the time of a level 2 draw (written 26 December 01:47; no draw changes, so nothing to predict for flights)
Change: Z alone is generated term by term (draw_run.py needs no X and Y), and z_pd_share() takes its envelope
and sines from a table; both give the same numbers to the last bit, so every seed keeps its event (checked on 20
seeds: same candidate counts and event seeds).
Measured, draw(seed, level=2), seeds 1 to 20, this host with two fly.py processes beside it: before
median 10.3 s, mean 14.2 s, worst 52.8 s (seed 17); after median 6.0 s, mean 7.5 s, worst 27.5 s. The worst is
still over 10 s: seeds 9, 16 and 17 take 3600 to 5200 candidates, and every one that passes the heartbeat rule
costs streams, the detector and the filters in pure Python. Lower needs numpy in the grader, or the streams of a
candidate generated weakest station first (they share one random generator today).

Missed by this prediction ("no other line changes"), found by tests/sim at seed 1 after the flights: with a dead
station that is not S5, arm-parser and parser-timeout can leave a station without an intact PICK
(pick-accuracy, peak-accuracy, pd-accuracy; seeds 1 and 2 of 1 to 4), and arm-old-start-time and
parser-old-start-time fail sensor-health as well (seeds 1, 3 and 4). Their `sometimes` sets have them now.

## Q3, the time allowed (written 26 December 01:55; no draw changes)
The 6 s above leave the reference (5.25 s at most: its 500-sample window and the FIFO) a margin of 12 %, under
the 25 % of rule 9. It becomes 7 s before anything is built. No tree of the flights changes its verdict at a
the half solutions of the flat-line test fail on a station that works or in the last
HEARTBEATs of the run. margins.json gets the quantity "status bit 0 still 1 after the sensor died".
Measured on Renode (runs qn16-pair-l*, qn16-first-l*): the report comes at most 5.10 s (level 1) and 4.92 s
(level 2) after the death: margins of 27 % and 30 %.

## Q4: confirmation and knock (26 December: measured, not implemented; nothing changed, so no prediction)
The aim was disturbances and arrivals that overlap from run to run, so that "no pick before sample 2800" stops
being a rule. Measured with ~/lab-scratch/qn16/bump.py on streams of the current draw:
- Level 2: a knock like today's (0.5 s at 2.5 Hz, 8 times the noise) placed 1.5 to 6 s before the P stays in
  the 10 s LTA, and the reference then picks the P in 0 of 58 streams it picks otherwise (5 of 58 at 5 times the
  noise). A disturbance can not come close before the P; overlap needs P times spread over more of the run.
- Level 1: bumps of 0.1 to 0.6 s at 5 Hz, 1.4 to 6 times the noise, hold the ratio above 4 for 0 samples or for
  50 to 65 (median 38 to 60), around the 51 of the confirmation: a bump that only the confirmation refuses needs
  its amplitude calibrated per station.
Open: l1/mask-no-confirm passes 23 of 50 and l2/mask-confirm-76 50 of 50 drawn events.

## Q5: parser-waits-for-length, level 2 (26 December; a finding, the stimulus is as it was)
`parser-waits-for-length` in the simulation, seeds 1 to 30, level 2: it passes every run check at seeds 1, 3, 7,
10, 19, 20, 23 and 24 (8 of 30). At each of them S1 or S2 sent a frame in the superframe of the second beacon
behind junk. The junk of turn 1 ("7E 14 3B C4 91") claims 24 bytes; the bytes of that frame end the parser's
wait before S3's slot. The other junk turns claim a length that ends inside the beacon and do no harm. The tree
is not correct by the statement (a frame is reported on its last byte), so it is not in accepted/. A stimulus
that catches it at every seed puts the junk before S1's beacon, which no station's frame precedes: that moves
F7 from S3 to S1 in n7, the simulation, the checks, both statements and the choices of the dead station. Not
done in qn16.
