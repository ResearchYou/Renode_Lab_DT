# Hint ladder: stm32f4-multi/quakenet-eew (QuakeNet core station)

## Hint 1: where to start

Run the untouched firmware once and read the FAIL lines. The starter builds and boots. It
passes `build`; `native-tests` fails and names the wrong cases, and the other checks are "not
run": the emulated network starts only when your host suite is green. So work with `make`
first: it covers the six functions of quakenet.c. `accel_isr` and `serve_slot` show in the
network run, with reasons such as `S1 no HEARTBEAT` or `S1 no PICK`.
Everything you write is in the TODO functions listed at the top of `firmware/src/main.c`:
`accel_isr` and `serve_slot` (main.c) plus `qn_sync_on_beacon`, `qn_sync_net_now`,
`qn_detector_step`, `qn_health_step`, `qn_retx_on_ack` and `qn_retx_on_sent` (quakenet.c).
Read "Your task" in `ide/problem/problem.md` and `firmware/include/quakenet.h` first. The
host gate `cd firmware/tests && make` gives you fast feedback on the pure-C functions
without Renode.

## Hint 2: the sensor ISR must drain the whole FIFO

`QnAccel` raises IRQ 62 only when 25 samples (or a final tail burst) are waiting, not on
every sample. In `accel_isr`, loop `while (qn_reg(QN_ACCEL_COUNT) != 0)`: read X, Y and Z
(reading Z pops the oldest sample), take the signed 32-bit Z in micro-g and convert it to
mg with `(double)z / (double)QN_ONE_G`. Do not timestamp from the time the ISR happens to
run: use the sample's index on the 100 Hz grid, `accel_start_us + (sample_index + 1) *
(1000000u / QN_RATE_HZ)`, incrementing `sample_index` once per popped sample. Push
`{z_mg, local_us}` into `sample_ring` only when `ring_head - ring_tail < SAMPLE_RING_LEN`,
then update `ring_head` and `k_sem_give(&sample_sem)` once after the drain loop. Without
that semaphore the detect thread stays asleep; with it, `process_sample()` runs for every
sample.

## Hint 3: clock sync — fit offset and drift over the last 8 beacons

The first beacon gives only a rough offset: `offset = net_us - local_rx_us`, and local and
network clocks drift apart at the station's ppm error. Keep the last 8 pairs
(`last_local_us`, `last_off_us`, `head`, `beacons`) in `struct qn_sync`. On the first
beacon set `synced = true`, store the offset and return. From the second beacon on, fit a
straight line `offset(local) = a + b * (local - anchor_local)` through the stored pairs
(least squares over `n = beacons` points; `b` is the fractional clock drift). Store
`drift_ppm_x1000` as the slope times 1e9, and evaluate the fit at the newest
beacon's local receive time to set `offset_us` and `anchor_local_us = local_rx_us`. In
`qn_sync_net_now(s, local_us)`, compute `elapsed = local_us - anchor_local_us` and return
`local_us + offset_us + drift_ppm_x1000 * elapsed / 1000000000`. Because `anchor_local_us`
and `offset_us` are kept when a beacon is skipped, this is the holdover for F5: over the 8 s
gap at 400 ppm the drift term is 3.2 ms, more than the 2 ms allowed. Watch the units: the slope
is us per us, stored as `llround(slope * 1e9)`.

## Hint 4: detection — STA/LTA energies, and what a failed run reports

Feed each band-passed Z sample (mg) from `process_sample()` into `qn_detector_step`. Keep
the last `QN_STA_SAMPLES` (50) and `QN_LTA_SAMPLES` (1000) squared samples in the two
circular arrays and their running sums in `sta_sum` and `lta_sum`: add the new squared
value and subtract the value overwritten at the ring head, then advance the head and
increment `d->n`. Wait until `d->n >= QN_LTA_SAMPLES` before comparing: `sta = sta_sum /
50.0`, `lta = lta_sum / 1000.0`, `ratio = sta / lta` (skip if `lta <= 1e-4`). Implement
the confirmation and pick-time rule from the statement (TODO 3) with the `pending` /
`pending_n` / `pick_n` fields. While triggered, wait for the ratio to drop below
`QN_REARM_RATIO` (1.5) to set `triggered = false` and `armed = true` again; do not emit a
second pick for the same event (`process_sample()` also guards with `event_picked`). The
cascade of two 1-10 Hz band-pass sections is already applied in `process_sample()` (`bp`
then `bp2`), so the 12-18 Hz truck at S3 is strongly attenuated before it reaches you.

If a false PICK remains (`no-false-pick` or `pick-accuracy` FAIL), read the line of evidence
behind it (its fields are explained under "The checks and scoring" in the statement): if
`consecutive_ge_4.0` is short (noise or truck, before `p_arrival`) the trigger should not
have fired; if the pick time is off while the ratio run is long, check `pick_n =
pending_n - QN_STA_GROUP_DELAY_SAMPLES` and the network-clock conversion.

## Hint 5: health — deviation RMS, not raw 1 g RMS

`QnAccel` Z contains about 1 g of gravity plus microseisms and noise, and the dead sensor
reads exactly constant 1 g. Keep the sliding 500-sample window in `h->z[]` with
`h->sum` and `h->sum2` updated incrementally: add the new value/its square and subtract the
old value at `h->head` (the slot being overwritten), then advance `h->head` and bump `h->n`
up to `QN_HEALTH_WINDOW_SAMPLES`. Then `mean = sum / n`, `var = sum2 / n - mean * mean`,
`rms_mg = sqrt(var > 0 ? var : 0)`, and `ok = rms_mg >= QN_HEALTH_RMS_MG` (0.05 mg). The
mean subtraction is essential: a constant 1 g gives variance 0 and the dead station goes unhealthy, while the noise floor of a
working sensor (0.6 to 1.2 mg, another one at each station) gives an RMS of that size and stays
healthy. The RMS you report is compared with your own station's samples: no constant passes. `serve_slot()` reads `health.ok` for status bit 0 and `health.rms_mg * 1000` for
the u16 micro-g noise field. Initialise `h->ok = true` as the starter does so stations
report healthy before the first full window.

## Hint 6: TDMA send — time in network time, one frame per slot

`serve_slot(sf)` is called by `ctrl_thread` after it sees the slot phase in network time.
It should still call `sleep_until(due)` with `due = (int64_t)sf * QN_SUPERFRAME_US +
SLOT_START_US(station_id) + TX_AT_US` (`SLOT_START_US(k) = k * 20000`, `TX_AT_US = 2100`
us: 2 ms guard plus 100 us margin). After waking, read `t = net_now()`; if `t` is past the
slot's start + `QN_SLOT_US - QN_SLOT_TAIL_US` you missed the slot, return without sending.
In order: (1) if `retx.pending && retx.send_now`, call `send_frame(QN_TYPE_PICK, pick_seq,
pick_payload, pick_plen)`, then `qn_retx_on_sent(&retx, pick_seq, sf, true)`; else if
`pick_queued && !retx.pending`, clear `pick_queued`, send the PICK and call
`qn_retx_on_sent(&retx, pick_seq, sf, false)`. (2) if `sf % QN_HEARTBEAT_EVERY_SF
== 0`, build the 7-byte HEARTBEAT payload: `u32` network time of the first byte
(`net_now()`, which includes the drift), status byte (bit 0 health.ok, bit 1 netclock.synced, bit
2 detector.triggered), `u16` `health.rms_mg * 1000`, and send with seq `sf / 10` (checked by
`heartbeat-rate`). Both
frames fit the 15-byte station limit; `send_frame()` already builds the header and CRC.

## Hint 7: retransmission — the ACK bit is for the previous superframe

`qn_retx_on_ack(r, ack_bitmap, station_id, sf)` is called from `on_beacon` with the beacon's
superframe number. If nothing is pending, or `sf <= r->pending_sf`, return (a beacon can
arrive before your frame was sent). If `(ack_bitmap & (uint8_t)(1u << station_id)) != 0`,
the frame arrived: clear `pending`, `send_now` and `retries`. Otherwise, if
`r->retries < QN_MAX_RETRANSMITS`, increment `retries` and set `send_now = true`; after
three failed retries clear `pending`/`send_now` and give up. `qn_retx_on_sent(r, seq, sf,
is_retransmit)`: for a new frame set `pending = true`, `send_now = false`, `retries = 0`,
`seq = seq`, `pending_sf = sf`; for a retransmission only clear `send_now` and update
`pending_sf` (keep `retries`, `seq` and `pending`). Check `retransmit` wants S4's second PICK
intact in the next superframe, and every PICK repeated until its ACK bit is 1: how often that is
changes with the station and the run, and after the third retransmission the station stops.

## Hint 8: the mistakes each TODO gets wrong most easily

- `accel_isr`: using the ISR time instead of the grid timestamp; forgetting `k_sem_give`; writing into
  a full ring.
- `qn_sync_on_beacon` / `qn_sync_net_now`: storing only the first offset (no drift fit),
  using `k_uptime` or local time instead of net time, forgetting to set `synced`, mixing up
  micro-seconds and nanoseconds in `drift_ppm_x1000`, or not keeping the anchor/drift for
  holdover (F5). Check the sign: `net = local + offset`.
- `qn_detector_step`: triggering on the first sample with ratio >= 4.0 (false PICKs from
  noise / S3 truck), forgetting to fill LTA before comparing, missing the 25-sample group
  delay subtraction, forgetting to re-arm below 1.5, or emitting several picks during the
  S-wave coda. Remember `process_sample()` uses `detector.n` and `detector.pick_n` to
  compute the local pick time from the current sample timestamp.
- `qn_health_step`: taking RMS of raw Z including the 1 g gravity (the dead sensor then looks healthy),
  or not sliding/wrapping the 500-sample window.
- `qn_retx_*` and `serve_slot`: shifting the ACK bit by the wrong index (bit
  `station_id`, not `station_id - 1`), retransmitting immediately in the same superframe,
  changing `seq` on retransmission, sending outside the slot, late in it or past 14 bytes, and
  putting local time in HEARTBEAT instead of network time.
- A thread that polls the clock or a register without sleeping keeps the run from finishing: it is
  then a failed run (`run-completes` says how far it came), not a void one.
- Anything in `main.c`/`quakenet.h` outside the TODO functions: the radio parser, frame
  helpers, band-pass cascade, slot scheduler and `process_sample()` glue are already
  correct; changing the protocol or TDMA layout fails checks.

## Hint 9: check the dangerous corners before you submit

After your change, read the detail line of every check in the report, also of those that pass:
the pick errors, the largest clock error and the end of the air time tell how close to the limit
you are. Every run draws another event, so a firmware that passes narrowly may fail the next one.
If `pick-accuracy` misses by more than 0.1 s, check that your pick
time uses the trigger crossing minus the 25-sample delay rather than the 50-sample
confirmation end. If `sync-accuracy` fails during F5, check that `qn_sync_net_now` uses the
stored drift from the anchor and not `now_us()` at the last beacon.


## Hint 10: the detector bench

The network run lasts 45 s and every disturbance is over before the P, so a rule that simply
ignores the first 28 s can look right. The bench feeds your `qn_detector_step` eight 60 s traces
drawn after the build: some have a P early (from 15 s), a disturbance alone, or a P with no
disturbance. Do not keep a fixed sample mask: wait for the LTA to fill, use the 51-sample
confirmation of TODO 3, and check what your detector does around a disturbance that ends 11 to
40 s before a P (it must not pick the disturbance) and what it does with minor noise excursions.
The bench links only your `quakenet.c` and headers, not `main.c`, so nothing you set in the
station's radio or sensor callbacks is there.