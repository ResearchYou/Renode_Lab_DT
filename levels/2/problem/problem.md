# QuakeNet level 2: junk, knocks and the ground displacement

Your station works: `firmware/` holds a complete solution of level 1, and you go on in it. The first
month in the field has shown three weaknesses, and the centre asks for a second message.

1. A beacon that comes right behind stray bytes, or after one that was cut off, is lost. The parser
   in `main.c` believes the first length byte it sees.
2. A door that slams near S5 is reported as an earthquake.
3. The centre needs the size of the event: the peak acceleration in the PICK (you send 0 today) and
   a new frame, `AMP`, with the peak ground displacement of the P wave (**Pd**).

The board, the sensor, the frame format, the slots and all limits are those of level 1, except
where this page says otherwise. The statement of level 1 is in `level1/problem.md` in this
directory. A run still lasts 45 virtual seconds and draws a new event after your build.

## What is given

These three files are already in your starter:

| File | Where it is | What it is |
|---|---|---|
| `quakenet2.h` | `firmware/include/quakenet2.h` | the names, parameters and return values the host suite uses; the fields of `struct qn_rx` and `struct qn_pd` are yours |
| `test_level2.c` | `firmware/tests/test_level2.c` | the host tests of level 2 |
| `Makefile` | `firmware/tests/Makefile` | the level 2 makefile; it replaces level 1's |

Include `quakenet2.h` in `src/quakenet.c` and `src/main.c`, and run `cd firmware/tests && make`.
Until `qn_rx_init`, `qn_rx_feed`, `qn_pick_peak`, `qn_pd_init`, `qn_pd_step` and `qn_pd_um` exist,
`make` in `firmware/tests` stops at the link with undefined references to them. The functions of
level 1 stay as they are, except that the confirmation rule in `qn_detector_step` is now yours.

## Terms used here

| Term | Meaning |
|---|---|
| Pd | The peak vertical ground displacement in the 3 s from the pick, in um, sent in an AMP. |
| AMP | The frame a working station sends once after the 3 s with the pick time of its PICK and its Pd. |
| ACK | The bit of a beacon's ACK bitmap that says a station's frame in the previous superframe arrived intact. |
| STA | The mean squared 1-10 Hz band-passed Z over the last 50 samples (0.5 s). |
| LTA | The mean squared 1-10 Hz band-passed Z over the last 1000 samples (10 s). |

## Your task

### 1. The beacon parser

Write `qn_rx_init` and `qn_rx_feed` in `quakenet.c` and use them in `rx_byte` in `main.c` in place of
the given parser.

- **Every intact beacon of n7 is reported, on its last byte, whatever came before it**: a cut frame,
  a start byte with any length behind it, noise, or a frame with a wrong CRC. The bytes before it can
  come directly in front of it, without a pause.
- The time reported is the local time of the beacon's **own** first byte. The clock model takes it.
- Nothing else is reported: no frame of a station, none with a wrong CRC, no beacon of another
  sender or length. A payload may contain `0x7E`.
- `qn_rx_feed` runs in the radio interrupt, once per byte.

### 2. The detector

The STA, the LTA, the ratio 4.0, the re-arm ratio and the pick time (first crossing minus 25 samples)
stay, and so does the floor: no ratio while the LTA is at or below 1e-4 mg^2, because the window of a dead
sensor holds rounding residue only. How long the ratio has to hold is now your decision. The requirements:

- the PICK is within **100 ms** of the P arrival, sent at most 3 s after it (level 1: 2 s);
- **no PICK from a burst of up to 0.5 s**, whatever its amplitude and at 2 to 8 Hz, so inside your
  band-pass.

What you know of the data: every P wave of a run holds the ratio at or above 4.0 for at least 1.86 s,
and some fall below it soon after. Your confirmation rule has to reject every burst of up to 0.5 s
and accept every P wave that holds the ratio at or above 4.0 for 1.86 s; any number of consecutive
samples at or above 4.0 that does both is right, and the bench's specified detector uses one of them.

### 3. Peak and displacement

- **Peak**: the PICK's second field is the largest absolute value of the band-passed Z (what
  `process_sample()` gives to `qn_detector_step`) in the 100 samples from the pick on, in units of
  0.1 mg. Write `qn_pick_peak`. Limit: **20 %**.
- **Pd**: the peak of the vertical ground displacement in the 3 s (300 samples) from the pick on, in
  um. Write `qn_pd_init`, `qn_pd_step` and `qn_pd_um`: acceleration, integrated twice. `qn_pd_step` gets
  every sample as the sensor gives it, 1 g of gravity included. Limit: a **factor of 1.5** either way.
- **AMP**: when the 3 s are over, send

| Type | Name | Payload (length) |
|---|---|---|
| `0x12` | `AMP` | the pick time of your PICK, the same number (`u32`, units of 100 us), Pd (`u16`, um) — 6 bytes |

  One AMP per working station, in the station's own slot, at most **5 s** after the P arrival. It is
  sent once and never repeated. The PICK goes first when both are due. An AMP and a HEARTBEAT may
  share a slot, like a PICK and a HEARTBEAT. The AMP's `seq` is not judged, and when an AMP and a
  HEARTBEAT are due in one slot, either may go first; only the start of the first frame in the slot
  is judged.

What you know of the ground and the sensor: the P wave has most of its energy at 1 to 3 Hz. How that
energy is split differs from station to station and from run to run, so the peak of the acceleration
does not tell how far the ground moved. The sensor's noise is white.

So the filters of your displacement have two things to respect. **What the ground does at 1 Hz and above
has to get through them**, and what lies below 0.8 Hz has to be kept out, because two integrations make
the noise there larger than the ground's motion. One second-order high-pass is too weak for that: behind
two integrations the noise below its corner stays as large as at the corner, down to the lowest
frequency. These designs are right, and every run is fair to each of them:

- **two or three second-order high-passes** (`qn_biquad_init_highpass`), each with a corner **from 0.8 to
  1.0 Hz**, before, between or behind two plain integrations;
- one such high-pass and two leaky integrators with the same corner `f`: the sum is multiplied by
  `exp(-2 pi f / 100)` at each sample.

Another arrangement may be right too, but no run is checked for it. A corner above 1 Hz takes the P wave
away and one below 0.8 Hz lets the noise in; each is a wrong design even where it happens to pass a run.
Pd is the largest distance **from zero** in the 3 s. What your filters show at the pick is noise:
subtracting it adds it to every value behind. Every station stands on other ground, which amplifies the motion *and*
the noise of that station by 0.4 to 2.0, drawn per run; Pd is the displacement at the station. The
design study took a 0.075 Hz high-pass from seismometers that are a thousand times quieter: with
this sensor, work out or try what two integrations make of the noise.

## The new faults

F1 to F6 stay as in level 1, except that the sensor that dies is that of S2, S3 or S6 (not of S1, which carries
F7); F9 and F10 do not occur.

| Id | Kind | What happens | What your firmware must do |
|---|---|---|---|
| F7 | Junk on the channel | Four beacons in the run are cut off after 1 to 13 bytes, each in the superframe before one with HEARTBEATs. The first copies of S1's PICK, one to three of them, drawn per run, are not acknowledged; the next one is. Each beacon that answers S1's PICK comes directly behind junk: part of a beacon, a start byte alone, or a start byte with a wrong length; in front of the first of them it is a length that no further byte fills before S1's slot. | Keep the clock and the HEARTBEATs; understand each beacon behind junk: S1 repeats its PICK in the superframe of the beacon that asks for it, and stops when one says 1. |
| F8 | Knock at S5 | One burst of 0.5 s at 2 to 3 Hz, between 12.5 and 18.5 s | No PICK from it, and still the PICK of the earthquake. |

## The checks and scoring

- `build` (build, weight 1), `trusted-inputs` (security, weight 1), `run-completes` (robustness, weight
  1): as in level 1.
- `native-tests` (build, weight 1): `src/quakenet.c` compiles with your `quakenet2.h` and gives the right
  answer in every case. The cases follow `test_level2.c`; numbers and signals are drawn per run.
- `detector-bench` (functional, weight 3): the detector is also run on a bench with longer traces
  than the 45 s network run. Trusted firmware for one station board links your `src/quakenet.c`
  and headers as the station firmware does, feeds it eight traces of 60 s at 100 Hz drawn from the
  run's seed (four with an event and a disturbance of this level's kinds, truck or knock, two with
  a disturbance and no event, two with an event and no disturbance; every P arrives between 15 s
  and 50 s and a disturbance of an event trace ends 11 to 40 s before the P), through your
  band-pass and `qn_detector_step`, and prints one line per trace with the sample index of every
  pick. Each trace is compared with the specified detector's answer on the same samples (`replay.py`:
  confirmation of 140 samples and 4.0): the same number of picks, each within **100 ms** (10
  samples) of the specified detector's pick, and none where it has none. In a `detector-bench`
  message a *trace* is one of the eight trace lines (`trace i`, its kind `event+disturbance`,
  `disturbance` or `event`, and the disturbance kind `truck` or `knock`), a *pick* is the sample
  index `qn_detector_step` puts in `detector.pick_n` when it returns true, the *specified detector*
  is the reference rule with 140 samples at or above 4.0 and the same floor, the *model's pick* is
  its pick on the same trace, and the *tolerance* is 100 ms at 100 Hz. A bench that prints fewer
  trace lines than traces fails this check; it is not void.
- `station-audit` (functional, weight 3): the station's picks on the bench traces, the audit
  run only. Your station firmware, as built for the network run, plays the eight bench traces on
  six stations with the network controller; its PICKs are judged like the detector bench's, and
  the message names the trace, the expected pick sample and what it got. At level 2 the audit
  judges the picks only (the PICK frame carries the pick time and peak; Pd is in AMP). Passes
  when all eight traces are right; not run without `QN_AUDIT=1`.

**The audit.** The run that decides your grade has one stage more: your station firmware, as built for the network run, runs twice more on six stations whose ground motion is the eight bench traces, and the network controller's picks are judged like the bench's (check `station-audit`). It shows that the detector the bench saw is the one your station runs. It takes about six minutes more, so the everyday run leaves it out and reports `station-audit` as not run. To see it yourself: `QN_AUDIT=1 bash /workspace/scripts/entrypoint.sh`.
- `heartbeat-rate` (functional, weight 1), `sync-accuracy` (timing, weight 3), `sensor-health`
  (robustness, weight 1): as in level 1, now with cut beacons.
- `tdma-discipline` (timing, weight 3): as in level 1, for the AMP too.
- `pick-accuracy` (functional, weight 3): as in level 1, sent at most 3 s after the arrival.
- `no-false-pick` (robustness, weight 2): as in level 1; the knock at S5 is no arrival.
- `retransmit` (robustness, weight 1): every station but S1 as in level 1 (lost acknowledgements, F6);
  S1 is `beacon-resync`'s business.
- `beacon-resync` (robustness, weight 3): S1 sends its PICK, and in the next superframes as many
  copies as the beacons ask for, no more and no fewer. Each of these beacons comes behind junk.
- `peak-accuracy` (functional, weight 1): the peak in every working station's PICK is within 20 % of the
  band-passed Z of the generated samples, in the second after the station's own pick.
- `pd-accuracy` (functional, weight 3): one AMP from every working station and none from the dead one,
  with the pick time of its PICK, sent at most 5 s after the arrival and not before the 3 s are
  over; its Pd is within a factor of 1.5 of the true one.

The run is **passed** only when every check passes; the score is the sum of the weights of the
passing checks (of 31). A red build or host suite ends the run there: the rest is **not run**. Your
untouched starter does not link in the host suite, because the new functions are missing: expect a
pass on `build`, a FAIL on `native-tests` and the rest not run.

A run stopped by its processor budget fails only when it had done less than half of its planned time;
from half on the lab repeats it and nobody is blamed. A run also ends at once, and fails, when your
code jumps to an address where the chip has neither RAM nor flash; the report names the address.

A wrong PICK gets the line of evidence known from level 1. `consecutive_ge_4.0` says how many samples
the ratio held there: compare it with your own rule.

## Where to start

1. The copies, empty functions, `make`: see what fails.
2. The parser. `make` covers it completely; then change `rx_byte`.
3. The detector: find out how long a burst of 0.5 s keeps the ratio over 4.0, and how long a P does.
4. The peak, then the displacement, then the AMP in `process_sample()` and `serve_slot()`.
5. A network run.
