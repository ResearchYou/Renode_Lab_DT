# VoltChain reference BMU (tasks bms-03b and bms-03d)

Participant-side reference firmware for the BMU (n0): chain framing and master (TODOs 1-2),
startup and measurement (TODOs 3-4), SoC, derating limits, protection and balancing (TODOs 5-8).
Nothing here includes `trusted/`.

## Files

| File | Contents |
|---|---|
| `firmware/app.overlay`, `prj.conf`, `CMakeLists.txt` | Zephyr app for `stm32f4_disco`: USART3 chain, USART1 PDU, USART2 log |
| `firmware/include/chain.h` | chain protocol (spec section 3): frames, CRC, commands, records |
| `firmware/include/pdu.h` | PDU link protocol (spec section 4) |
| `firmware/include/proto.h`, `firmware/src/proto.c` | TODOs 5-8 as pure C: OCV table, `soc_update`, `limits_update`, `protect_update`, `balance_update` |
| `firmware/src/chain.c` | TODO 1 `crc16_ccitt`, `frame_build`, `frame_parse`, `frame_build_error`, `chain_rec_decode`; TODO 2 `chain_auto_address`, `chain_transact` |
| `firmware/src/pdu.c` | PDU link helpers, `pdu_contactors`, `pdu_get_bus`, `pdu_send_status` |
| `firmware/src/link.c`, `link.h` | RX rings with per-byte timestamps and the frame reader for both UARTs |
| `firmware/src/bms.c`, `bms.h` | TODO 3 `bms_startup` + `bms_step` (precharge state machine); TODO 4 `bms_measure`, `bms_slot`, `bms_ping_localize`, `bms_limits_send`; TODOs 5-8 wiring: `bms_control` (`soc_update`, `limits_update`, `protect_update`, `balance_update`, STATUS, contactor opening), `bms_send_balance`, `bms_service` |
| `firmware/src/main.c` | 10 ms tick (LIMITS every 100 ms), measurement slot from 1.0 s every 100 ms |
| `firmware/tests/test_bms.c`, `test_proto.c`, `test_common.h`, `Makefile` | native gate: 95 checks (29 chain + 66 protocol core) |

## TODOs 5-8 (file:line)

- `soc_update` -- `firmware/src/proto.c:68` (declared `proto.h:56`): coulomb counting from the
  0.1 A shunt current, 1 virtual s = 60 pack s; after 2 s of |I| <= 0.5 A every cell takes the mean
  of the per-cell OCV estimates (`soc_from_ocv_mv`, `proto.c:38`; `ocv_mv_from_soc`, `proto.c:18`).
  `soc_pack10` (`proto.c:114`); STATUS is sent from `bms_control` (`bms.c:331`, `pdu_send_status`).
- `limits_update` -- `firmware/src/proto.c:180` (declared `proto.h:92`): section 7 tables per cell
  and per module (`charge_table` `proto.c:129`, `discharge_table` `proto.c:143`); charge 12/6/2/0 A
  latched down until a 0 ends the charge; discharge 60..0 A on the min cell and the hottest
  module; 0/0 when any module is invalid or older than 500 ms.
- `protect_update` -- `firmware/src/proto.c:250` (declared `proto.h:123`): OV 4200 mV, UV 2850 mV,
  OT 60.0 degC, comms flag; the mains open only on a cell fault (not on comms loss) and only at
  |I| <= 50 A, once per fault.
- `balance_update` -- `firmware/src/proto.c:325` (declared `proto.h:146`); `balance_allowed`
  `proto.c:232` (`proto.h:145`): rest or charge taper only, cells > module min + 15 mV (stop band
  5 mV), at most 2 per module, every 1 s; `bms_send_balance` (`bms.c:430`) sends SET_BALANCE
  when a mask changes.
- `bms_control` -- `firmware/src/bms.c:331`: the per-slot wiring (SoC, limits, protect, balance,
  STATUS, LIMITS). `bms_slot` (`bms.c:453`) discards a bad-CRC round, holds the limits for that
  round and the next slot's READ_ALL is the re-read (F5); two missed rounds zero the limits (F4);
  PING localisation once per slot (`apply_records`, `bms.c:124`); `bms_service` (`bms.c:488`) is
  the fallback re-read when a slot slips.

The part-1 `bench_script` (scripted READ_ONE 2 at 5.0 s and SET_BALANCE n4 mask 0x1 at 13.5 s)
is removed; the real schedules send SET_BALANCE from `balance_update` and no READ_ONE.

## Gate and smoke

```
# native gate (95 checks, PASS/FAIL per check, exit 0 only when all pass)
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware <staged repo> --firmware-path /work/repo \
  --cmd 'cp -r /work/repo /tmp/r && cd /tmp/r/reference/firmware/tests && make -s && ./test_bms'

# bms03d-full: full plan with the reference BMU (BMU_DIR selects the app; default the test BMU)
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware <staged repo> --firmware-path /work/repo \
  --cpu 4 --mem 6Gi --timeout 1500 \
  --cmd 'cp -r /work/repo /tmp/r && cd /tmp/r && BMU_DIR=/tmp/r/reference/firmware bash trusted/tools/scenario.sh'
```

Gate check list (95 = 29 chain + 66 proto):

- chain (29, bms-03b): CRC vectors 4, frame layout/round trips 3, frame errors 8, records 3,
  chain master 11 (`test_bms.c`).
- OCV (12): each table point 5, interpolation pairs 4, below 0 % / above 100 % 2, round trip 1.
- derating (19): charge 4.15/4.18/4.20 V and below 4.15 V 4, per-cell 1; discharge 3.10/3.05/
  3.00/2.95/2.90/below 2.90 V 6, per-cell min 1, 50/55/60 degC 3, hottest module 1, data age
  499/501 2, invalid module 1.
- charge latch (4): steps down only, zero until released, survives a stale round, ends with
  the charge.
- SoC (8): coulomb counting 3 (rest, charge, known profile), OCV correction at 1.9 s / 2.1 s,
  mean of cells, needs low current, threshold current.
- protect (14): clean state, OV/UV/OT thresholds ±1 (8), comms flag, recover, 51 A no open,
  50 A open, open when current drops, one-shot, no open on comms loss.
- balancing (9): >15 mV, boundary 15/16 mV, at most 2, stop within 5 mV, none in discharge,
  none before taper, in charge taper, re-evaluated every 1 s, `balance_allowed`.

## Run ids and measured numbers

- Native gate: `r1216051636-0d51` (bms-03b, 29 checks) and `r1216141153-34bb` (bms-03d, 95
  passed, 0 failed, gate-rc=0).
- `bms03b-smoke`: `r1216052218-4dcd` (4 CPU / 6 GiB) -- `check_smoke.py` accepted every item.
- `bms03d-full`: `r1216141205-1ddb` (4 CPU / 6 GiB, BMU_DIR = staged reference, 1500 s timeout):
  all ten protocol checks PASS, the five physics checks `not computed` (task bms-03c):

```
chain-crc: PASS 0 bad frames received by n1..n5 (F5 record excluded)
auto-address: PASS AUTO_ADDRESS once at 0.301s, 4 CMUs addressed, first READ_ALL 1.004s
measure-rate: PASS 390 pairs, median 100.0 ms, p95 100.5 ms
snapshot-sync: PASS 400 READ_ALL within 20 ms (max 2.5 ms)
limits-rate: PASS 810 LIMITS frames, max gap 100 ms, no WATCHDOG
precharge: PASS F6 detected at 1.016s (408 ms), retry at 1.220s (+204 ms), mains at 1.346s
comms-loss: PASS last good module-3 data 21.904s, limits 0/0 at 22.172s (+268 ms), PING 3 seen by n1-n2, back at 22.806s (+4 ms)
bad-record: PASS bad record at 10.005s, re-read at 10.105s (+101 ms), no limit change
contactor-under-load: PASS no contactor opening (mains never opened)
chain-utilization: PASS busiest segment n1 UP busy 7.7% over 40.906s
```

From n5's log of `r1216140733-7bc6` and `r1216141205-1ddb` (same values in both):

| Quantity | Value |
|---|---|
| First charge step, 12 A -> 6 A (first `LIMITS dis=600 chg=60` at n5) | 8.207 s (`RX t_us=8207082`); section 5 table BMU: 8.17 s |
| Minimum nonzero discharge limit on the hill | 14.5 A (`dis=145`, 0.1 A units) |
| LIMITS during F4 (22.0 - 22.8 s) | `dis=0 chg=0` from the second missed round (first at 22.172 s), 13 frames; back to 600/60 when the link returns |

The `dis=0 chg=0` is held only while the link is down; the last good module-3 data is 21.904 s
and the zero is at 22.172 s (+268 ms), within the 500 ms bound.

The smoke with the reference after removing `bench_script` (`r1216135707-19b2`, 4 CPU / 6 GiB,
exit 1): `addressed`, `records`, `truth_replay`, `hop_hold`, `pdu` ok; `served` fails (no
READ_ONE record: the bench script's READ_ONE 2 at 5.0 s is gone); `balance` fails (the bench
script's SET_BALANCE n4 mask 0x1 at 13.5 s is replaced by the balancer's SET_BALANCE n2
mask 0x0c); `read_rate` fails at 10.004 s (the F5 bad record leaves that READ_ALL unanswered in
the CMUs and the next grid READ_ALL's answer is 101-102 ms later, just over check_smoke's
100 ms answer window; seq 94 then 96). The `read_rate` failure is caused by F5 (merged into
the CMUs after the bms-03b smoke), not by `bench_script`; a 96 ms grid trial
(`r1216140430-152d`) traded the spacing check for it (93 ms gaps, repeated seq) and was
reverted to the 100 ms grid.

## Part 2 notes

- `soc_update` starts every cell at 72 % (the pack mean at boot) and corrects to the mean of
  the per-cell OCV estimates after 2 s of |I| <= 0.5 A; STATUS carries `soc10` as the mean in
  0.1 % units.
- `limits_update` uses integer arithmetic in 0.1 A; temperature derating scales the discharge
  limit by (60 - T) / 10 between 50 and 60 degC; a stale module (invalid or age > 500 ms)
  zeroes both limits without disturbing the charge latch.
- `protect_update` flags OV at >= 4200 mV, UV at <= 2850 mV, OT at >= 60.0 degC and comms on
  `link_ok`; the mains may open only on a cell fault, only at |I| <= 50 A and once per fault.
  Comms loss (F4) zeroes the limits (two missed rounds) but never opens the contactors.
- `balance_update`: allowed in rest (|I| <= 0.5 A) or charge taper (charging and the latch
  below 12 A); cells > 15 mV above their module minimum, at most 2 per module; a bleeding cell
  keeps going down to 5 mV above the minimum; re-evaluated every 1 s.