# QuakeNet trusted side (task qn-01)

The generator of the synthetic Vrancea event (`docs/SCENARIO.md` section 4), the RESD
files it writes for the `QnAccel` memory-mapped accelerometer, and the Renode smoke run
that proves every generated sample is delivered.

## Generator (`gen/quake_gen.py`)

    python3 gen/quake_gen.py --seed N --out DIR [--seconds 72]

Draws the event (epicentre x, y uniform in [-15, 15] km, depth 90-140 km, origin time
18-22 s, magnitude 6.0-7.0) with a private `random.Random(seed)`; the same seed gives
byte-identical files. Per station it writes `DIR/S1.resd` ... `DIR/S6.resd` (100 Hz, 3
axes, 72 s unless `--seconds` says otherwise) and `DIR/truth.json`.

Station streams (section 4): white noise per axis (per-station seed, floors of 0.60 to 1.20 mg
RMS dealt out per run), 0.2 Hz microseism of 0.01 mg, 1 g gravity on Z; the P wave from its arrival (vertical-dominant
Z : horizontal = 3 : 1, 1-3 Hz displacement `Pd_true * env(t) * sum w_i sin(2 pi f_i t)`
with a 0.3 s smoothstep rise, 3 s hold and a 4 s exponential coda; acceleration is the
analytic second derivative of the displacement), the S wave from its arrival
(horizontal-dominant, 4x the peak P acceleration, 1-4 Hz, 0.1 s attack and 8 s coda),
F1 at S3 (14.0-19.0 s, 12-18 Hz, 10 mg peak every axis, 0.5 s emergent rise/fall) and
F2 (exactly `(0, 0, 1 g)` all run) at S5 or `--dead`. Values are quantised as the sensor does:
14-bit over +-2 g, 4096 steps per g, clamped at the full scale, stored in micro-g.

## Event of a graded run (`gen/draw_run.py`)

    python3 gen/draw_run.py --seed N --out DIR [--seconds 45]

Draws candidates from the seed until one tests what it should and fails no correct station (the
rules are in the file's header), and draws the dead station (S2 or S6) and the start of the 8 s
beacon gap. 1 to 5 s of wall time. `tests/margins/sweep.py` measures the reference over many seeds.

`--level 2` draws a run of level 2: faults F7 and F8, a gain for every station's ground, and events whose
displacement the specified filter measures within three quarters of the limit. `tests/margins/sweep_l2.py`
measures it.

## RESD format

Taken from the spike's `resd.py` (standard library only). Little-endian; header
`b"RESD"`, u8 version 1, 3 zero bytes; one constant-frequency acceleration block:
u8 0x02, u16 0x0002, u16 channel, u64 data_size (`16 + 12 n`), u64 start_time_ns (0),
u64 period_ns (10 000 000 = 100 Hz), u64 metadata_size (0), then n samples of i32 x,
i32 y, i32 z in micro-g (500 000 = 0.5 g). Start times are relative to the feed
registration, so a file loaded before the first `RunFor` plays from virtual time 0.

## Truth file

`truth.json`: `seed`, `seconds`, `rate_hz`, `event` (`x_km`, `y_km`, `depth_km`,
`origin_s`, `magnitude`), `bucharest` (the target's `x_km`, `y_km`, P and S arrivals),
`stations` (`x_km`, `y_km`, `p_s`, `s_s`, `pd_true_cm`, `pga_g`, `hypocentral_km`,
`working`), `f1` (`station`, `start_s`, `end_s`). Level 2 adds `level`, `f7_cut`, `f7_nacks`, `f8`
and each station's `site_gain` and `p_weights` (the shares of 1, 2 and 3 Hz in its P).

## Recovered magnitude (pytest, run qn01-pyt19)

`gen/tests/test_quake_gen.py` recovers the P arrival within 20 ms (matched filter on
the high-passed Z), Pd by high-pass filtering (0.5 Hz) and integrating twice over the
first 3 s of P, and M from the section 4 formula. 25/25 magnitude cases pass, every
|dM| <= 0.3 (run qn01-pyt19; full suite 85 passed in run qn01-pyt20):

| seed | M_true | S1 | S2 | S3 | S4 | S6 |
|---|---|---|---|---|---|---|
| 1 | 6.495 | 6.341 | 6.302 | 6.468 | 6.402 | 6.376 |
| 2 | 6.835 | 6.669 | 6.627 | 6.586 | 6.603 | 6.583 |
| 3 | 6.626 | 6.423 | 6.430 | 6.431 | 6.459 | 6.395 |
| 4 | 6.067 | 6.203 | 5.972 | 6.226 | 6.193 | 6.039 |
| 5 | 6.740 | 6.718 | 6.650 | 6.654 | 6.629 | 6.643 |

## Smoke run (`tools/smoke_sensor.sh`)

    bash tools/smoke_sensor.sh SEED

Generates the seed, builds the probe app (`node/`, the spike's mode 7: prints every
sample from `QnAccel`), runs one station (S1) with its RESD for 5 virtual s with
`emulation SetGlobalSerialExecution true`, and `tools/check_samples.py` compares the
printed samples with the generator's (count equal, every value equal). Run qn01-smoke:
`samples: PASS n=500/500`, 28.1 s of command time (34.4 s job wall including the build; an
earlier identical run qn01-smoke4 took 28.6 s command / 31 s wall). Run as `lab run --id
qn01-smoke --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted
--firmware-path /work/trusted --cpu 2 --mem 2Gi --timeout 900 --cmd 'cp -r /work/trusted
/tmp/t && cd /tmp/t && bash tools/smoke_sensor.sh 1 2>&1 | tail -15'`.

## Drain fix (`renode/QnAccel.cs`)

The spike delivered 375 of 500 samples at 5 virtual s because the burst below
`Threshold` waiting at the end of the feed never raised the IRQ. `OnTick` now sets the
IRQ on the tick that produces the last sample of the file and on every later tick while
the FIFO is non-empty (`renode/QnAccel.cs:184-185`), `Pop` keeps it set until the FIFO
is empty at the end of the feed (`renode/QnAccel.cs:250-258`), and the feed plays from
the moment `CTRL` is written: every RESD index up to the tick time is queued in order.

## Tests

    python3 -m pytest -q gen/tests

85 tests: event draw, arrivals and Pd truth, P arrival within 20 ms, M recovery within
0.3 (seeds 1-5, every working station), P vertical / S horizontal dominance, S = 4x P,
F1 band and window at S3, S5 constant, 14-bit grid and +-2 g clamp, determinism,
RESD round trip. With qn-02 (`python3 -m pytest -q`, from `trusted/`): 111 tests, adding
`tools/tests/test_check_n7.py` (one passing and one failing synthetic excerpt per check
line) and `tools/tests/test_gen_resc.py` (drift as Hz, table words, script lines).

## Network controller (qn-02)

Run qn02-smoke (seed 1, 4 CPU / 4 GiB, timeout 1500): `beacons: PASS n=195 every 200 ms`,
`f4: PASS first PICK t=5083650 not intact, retx t=5283652 intact`, `f5: PASS 5 beacons
missing from sf 111 (22200000 us)`, `sniffer: PASS frames=41 S2 hb checked=19`; Renode
65.4 s wall, peak 1,405,264 KiB (about 1.34 GiB), command 89.3 s including the two Zephyr
builds. pytest (run qn02-final1): 111 passed. Details below.

    trusted/n7/            network controller n7 (stm32f4_disco, USART3 = radio hub, USART2 = log)
    trusted/teststation/   scripted trusted station (role word at 0x080FC000, table at 0x080E0000)
    trusted/common/qn_n7_table.h   the event table written into n7's flash by the .resc
    trusted/common/qn_frame.h      frame format, CRC-16/CCITT-FALSE, slots, air time
    trusted/tools/gen_resc.py      the .resc generator (n7 + any subset of n0..n6)
    trusted/tools/check_n7.py      the four smoke checks over n7's log
    trusted/tools/run_n7.sh        the smoke: seed, build, 40 virtual s, check
    trusted/tools/tests/           pytest: check_n7.py one pass and one fail per line; gen_resc.py

### n7's log

One line per frame n7 sends or receives, on USART2, in network time (n7's clock, 0 ppm,
boots at 0):

    N7 t=<us> <tx|rx> type=<BEACON|HEARTBEAT|PICK|AMP|ALERT|CANCEL|UNKNOWN> src=<k>
       seq=<n> len=<frame bytes> crc=<ok|bad> slot=<k|guard> off_us=<from slot start>
       air_us=<len x 1042>

followed, on the same line, by `ack=0x<bitmap> sf=<n>` for a BEACON, `hb_t=<us>
status=0x<flags> rms_ug=<u16>` for a HEARTBEAT, `pick_t_us=<u32> peak_ug10=<u16>` for a PICK
and `amp_t_us=<u32> pd_um=<u16>` for an AMP (so ACK bits, station clock error, pick time and
Pd are all computed from n7's log alone). `slot` is 0..7 or `guard` (180..200 ms of the
superframe); `t` is the
first byte's true virtual time (`off_us` its offset from the slot's start). Bytes that do
not form a frame: `N7 t=<us> rx junk n=<bytes> slot=<k|guard>`. Gateway lines:
`N7 t=<us> gateway type=ALERT src=<k> seq=<n> origin_ms=.. x_km=.. y_km=.. depth_km=..
mag_x10=.. s_arrival_ms=.. used=0x<bitmap>` and `N7 t=<us> gateway type=CANCEL src=<k>
seq=<n> origin_ms=..`. Fault lines: `N7 t=<us> fault F4 slot=4 reply=noise n=6
bytes=<12 hex>` and `N7 t=<us> fault F5 skip sf=<n>`. A boot line is `N7 boot role=0x..
origin_ms=.. f5_origin_ms=.. flags=0x..`.

### The table (`common/qn_n7_table.h`)

The .resc loads `n7_table.bin` at 0x080E0000 with `sysbus LoadBinary` into n7 (and into the
test stations, which read their scripted PICK time from word 3): four little-endian u32
words `origin_ms` (event origin, network time in ms), `f5_origin_ms` (0 = same as origin),
`flags` (0x80000000 valid, bit 0 F4, bit 1 F5) and `pick_ms` (test stations' PICK time, 0 =
never). The role word at 0x080FC000 carries the magic 0x514E in bits 16..31 when the machine
reads the table; bits 0..7 are the role (n7: 7, centre: 0; low byte 0 on n7 = quiet sniffer
without beacon) and bits 8..15 the test station's id (1..6). Nothing about the event is
compiled in.

F4 and F5 are timed from this table: F5 skips the 5 beacons from the first superframe
boundary at or after `f5_origin_ms + 3000` (t = 200 ms * sf >= origin + 3.0 s). F4's noise
goes out from n7's radio ISR when the 4-byte header of S4's first PICK (0x7E len PICK 4)
arrives in slot 4 with F4 armed: 6 noise bytes while the PICK's tail is still being written,
the frame is logged `crc=bad` (not intact), its ACK bit stays 0 in the next beacon and the
next superframe's slot holds the retransmission (same seq), intact. The
collision is modelled: the simulated radio delivers both byte streams unharmed, so n7 marks the
frame it sent noise into as not intact itself (`f4_collided` in `n7/src/main.c`).

### .resc generator (`tools/gen_resc.py`)

    python3 tools/gen_resc.py --n7 n7.elf --teststation ts.elf --stations 2,4 \
        --truth truth.json --f4 --f5 --pick-ms 5000 --seconds 40 --out-dir /tmp/run
    python3 tools/gen_resc.py --n7 n7.elf --centre centre.elf --station-elf station.elf \
        --stations 1,2,3,4,5,6 --resd-dir /tmp/run --truth /tmp/run/truth.json --f4 --f5 \
        --seconds 72 --out-dir /tmp/run

n7 plus any subset of n0..n6 (n1..n6 = S1..S6, n0 = centre or a test station). Per machine:
the role word, the NVIC frequency `168000000 * (1 + ppm/1e6)` (the stations' ppm from
`truth.json`, drawn per run; centre +30, n7 0), the boot offset (cpu IsHalted, S2 1.2 s late,
others 0-0.3 s), a `QnAccel` on NVIC line 62 with its RESD when `--resd-dir` is given
(stations only). `emulation SetGlobalSerialExecution true`, the `radio` hub on USART3, one
log `<out>/n<k>.log` per machine and n7's table. Options: `--f4`, `--f5`, `--origin-ms`,
`--f5-origin-ms`, `--pick-ms`, `--truth`, `--seconds`, `--resc-name`, `--quantum-ms`,
`--test-stations LIST`, `--no-teststation`.

### Smoke (`tools/run_n7.sh`) and check (`tools/check_n7.py`)

    bash trusted/tools/run_n7.sh SEED
    python3 trusted/tools/check_n7.py N7_LOG TRUTH

run_n7.sh generates seed SEED, builds n7 and teststation, runs n7 + S2 + S4 for 40 virtual s
with F4 and F5 on (the drawn origin 18-22 s puts the F5 window at 21-25 s; S4's PICK is
scripted at 5 s), and runs check_n7.py. check_n7.py prints one line each:
`beacons: PASS|FAIL` (period 200 ms within 1 ms outside F5), `f4: PASS|FAIL` (S4's first
PICK not intact, ACK bit 4 = 0 in the next beacon, the retransmission intact in the next
superframe), `f5: PASS|FAIL` (exactly 5 beacons missing from origin + 3.0 s),
`sniffer: PASS|FAIL` (every station frame has a slot and air time, S2 in slot 2 and S4 in
slot 4, S2's HEARTBEAT within 2 ms of n7's true time after its sync). pytest:
`python3 -m pytest -q tools/tests` (check_n7 and gen_resc tests; 111 passed in run
qn02-pyt7).

Run qn02-smoke (seed 1, 4 CPU / 4 GiB, timeout 1500): Renode 65.4 s wall, peak memory
1,405,264 KiB (about 1.34 GiB), command 89.3 s including the two Zephyr builds; the four
lines:

    beacons: PASS n=195 every 200 ms
    f4: PASS first PICK t=5083650 not intact, retx t=5283652 intact
    f5: PASS 5 beacons missing from sf 111 (22200000 us)
    sniffer: PASS frames=41 S2 hb checked=19

The run used the drawn origin 19.02 s unchanged (origin + 3.0 s = 22.02 s -> skips sf
111..115); S4's scripted PICK was at 5.0 s (F4). An earlier identical run qn02-smoke7 took
60.9 s Renode wall / 1,381,236 KiB. Command: `lab run --id qn02-smoke --image
renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware trusted --firmware-path /work/trusted
--cpu 4 --mem 4Gi --timeout 1500 --cmd 'cp -r /work/trusted /tmp/t && cd /tmp/t && bash
tools/run_n7.sh 1 2>&1 | tail -30'`.

What qn-03 (reference station and centre) still needs that n7 does not provide yet:
- n7's log carries the fields the section 7 checks read (frame, slot, off_us, air_us, ack,
  hb_t/status/rms_ug, pick_t_us/peak_ug10, amp_t_us/pd_um, gateway), but the log line's
  beacon `t` is the intended 200 ms * sf rather than the first byte's read time (the UART
  starts a few microseconds early): a check that needs the true first-byte time of a beacon
  must subtract that offset or n7 must log the now_us() of the uart_poll_out;
- the ACK bitmap is set for any intact frame from station k in slot k of the previous
  superframe, so a station that sends twice in one superframe gets one bit (spec: one frame
  per station and superframe is not enforced);
- F4 fires only on the first PICK after boot with F4 armed (the F4 window is a one-shot, as
  the table has no per-event time for it); F5's window is a single block of 5 beacons at
  origin + 3 s;
- the gateway prints x/y/depth in whole km (integer division of the 0.1 km payload fields)
  and only for ALERT/CANCEL; it does not forward them to any other machine;
- n7 answers nothing else on the channel and keeps no per-seq history; the reference station
  syncs as the test station does (offset from every beacon, send at slot + 2 ms + margin).

## Reference station (qn-03a)

Run `qn03a-net` (seed 1, 45 virtual s, F4+F5, cluster CPU 6 — 8 CPU is rejected by the
pod limit — 8 GiB): Renode 171.61 s wall, peak 2,984,588 KiB (about 2.85 GiB), command
211.2 s including the Zephyr builds. Six check lines from `tools/check_core.py`:

    heartbeat-rate: PASS S1=22 S2=22 S3=22 S4=22 S5=22 S6=22
    sync-accuracy: PASS n=132 p95=281 us max=287 us
    pick-accuracy: FAIL S1 PICK error +169.9 ms (> 100 ms); S2 +1226.2 ms; S4 +274.9 ms
    no-false-pick: PASS picks=6
    sensor-health: PASS S5 flat, others ok
    retransmit: PASS first PICK t=39083490 not intact, retx t=39283492 intact

The pick errors are still over the 100 ms core tolerance: the S2 and S4 triggers fire at
P + 0.4..1.2 s with the 4th-order band-pass and the 0.5 s trigger confirmation (the STA
at the crossing is dominated by the 1 mg noise). The 0.5 s confirmation removed the S1
noise false trigger and the S3 truck (no-false-pick PASS).

High-pass decision: section 6's 0.075 Hz high-pass stays. The generator's microseism is
now 0.01 mg (`MICROSEISM_G`, run `qn03a-pyt19`: 123 passed), so it no longer dominates Pd; the Pd test runs the 0.075 Hz
high-pass after each integration over the station's 1-10 Hz band-pass (with only the
0.075 Hz sections the 1 mg white noise drifts to ~0.07 cm rms, swamping Pd), and all 25
magnitude cases are within |dM| <= 0.3.
