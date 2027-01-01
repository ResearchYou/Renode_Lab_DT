# VoltChain trusted library

Organiser-side C11 code for the trusted nodes (CMUs 1-4 and the PDU). The Zephyr apps of task 02
wrap it; nothing here depends on Zephyr, allocates, prints or uses libm. The design is in
[docs/SCENARIO.md](../docs/SCENARIO.md) (sections 3 and 5).

| File | What it does |
|---|---|
| [common/chain_frame.c](common/chain_frame.c) | Chain framing: CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF), frame build and parse with `CHAIN_ERR_*` errors, and the 15- and 19-byte CMU records in big-endian. |
| [common/pack_model.c](common/pack_model.c) | The replicated pack: 16 cell groups with a coulomb counter and one RC pair, four lumped module temperatures, bleed resistors, the drive profile and the scaled register views. Stepped every 10 ms in `double` with `-ffp-contract=off`. |
| [common/stimulus.c](common/stimulus.c), [stimulus.py](common/stimulus.py) | What the seed of a run decides: true capacities, start charges, fault times, start phase. The nodes read checked words behind their role word; the validator computes the same words from the logged seed. |
| [common/pack_ref.py](common/pack_ref.py) | The same pack in Python, same operation order; the validator uses it. |

The pack starts with the F1 (aged cell 6), F2 (cell 13 too full) and F3 (loose thermal pad on
module 3) faults built into `pack_default_params`, so every node sees the same rig. The drive
profile climbs the hill at 60 A from 33.0 to 39.0 s. F7 (module 2 cell 5 reported as 4300 mV
during physics ticks 3340-3540, i.e. 33.4-35.4 s) is applied only when `record_encode_latch`
encodes the module 2 record, so the SNAP/TRUTH lines keep the true cell values (the CMU logs
`FAULT F7 start|end t=<us>`). The module 1 shunt reading has a constant -0.5 A offset
(`PACK_SHUNT_OFFSET_DA`, `pack_shunt_da` in both models): module 1's encoded record reports
true current - 0.5 A while its TRUTH `da=` line keeps the true value; pure coulomb counting
drifts beyond the 2 % rest tolerance and the OCV correction brings it back.

The PDU (n5, `pdu/src/main.c`) talks to the BMU on USART1 and broadcasts the pack inputs on
UART4 every 10 ms; it keeps its own pack copy for the pack voltage. Precharge has a fixed RC
time constant of 60 ms (`PRECHARGE_TAU_MS`), a main contactor closes only at >= 90 % of the
pack voltage, the limits apply 20 ms after their LIMITS frame, and 500 ms without LIMITS opens
everything.

## Tests

All builds and tests run on the cluster (never on a laptop):

```
./.lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0 --firmware trusted --firmware-path /work/trusted \
  --cmd 'cp -r /work/trusted /tmp/t && cd /tmp/t/tests && make -s && ./test_main && cd /tmp/t && python3 -m pytest -q -p no:cacheprovider tests && python3 tools/pack_sim.py'
```

- `tests/test_main.c`: 16 host unit tests (`./test_main pack_` or `./test_main frame_` runs a
  subset). A failure prints the line and the values involved.
- `tests/test_pack_equivalence.py`: runs `pack_trace A|B|C` and `pack_ref.trace` on the same
  three 41 s scripts and requires identical CSV text (70 columns, `%.17g`).
- `tools/pack_sim.py`: runs the model with no BMU and with the section 7 derating tables and
  compares the measured crossings with the section 5 targets (times within 0.03 s, voltages
  within 0.002 V, temperatures within 0.2 degC, SoC within 0.002). It prints `TARGETS OK` or
  every mismatch.
- ARM check: every `common/*.c` compiles with `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb
  -mfloat-abi=hard -mfpu=fpv4-sp-d16 -O2 -ffp-contract=off -Wall -Wextra -Werror`. The
  Cortex-M4F has only a single-precision FPU, so `double` is software and IEEE-exact; task 04
  checks bit-identity on the simulated nodes by logging pack state against `pack_ref`.

Scripts: A is a plain charge/drive run with no BMU (12 A / 60 A fixed), B the same run with a
good scripted BMU (charge taper, balancing, discharge derating), C a run with the contactors
open and every cell bleeding. Times in the scripts are step indexes (1 step = 10 ms).

## Validator (bms-03a)

`tools/check_bms.py RUN_DIR` checks the protocol rules of `docs/SCENARIO.md` section 8 from the
n1..n5 logs only (never the BMU console): one `<id>: PASS|FAIL <details>` line each for
`chain-crc`, `auto-address`, `measure-rate`, `snapshot-sync`, `limits-rate`, `precharge`,
`comms-loss`, `bad-record` (F5 bad record plus F9 stale seq), `contactor-under-load` and `chain-utilization`, and a `not computed`
line for each physics check (`charge-taper`, `undervoltage`, `thermal`, `soc-accuracy`,
`balancing`) until task bms-03c. Every FAIL names the time, the node and the evidence line; a
check without its evidence FAILs with `not reached`. `tools/scenario.sh` builds the apps
(`west`, copied to `/tmp/vc`), runs the 41 virtual second plan with the test BMU and runs the
checker; `tools/tests/test_check_bms.py` has one passing and one failing synthetic excerpt per
check.

**Faults F4-F5 and F7-F9 and the lines added for the validator**

- F4 (CMU, n2 and n3): from 22.0 s to 22.8 s n2 drops its DOWN transmit frames (`main.c` TX
  thread) and n3 drops its UP receive bytes (`line_closed`), both ways. n2 and n3 log
  `FAULT F4 start t=<us>` and `FAULT F4 end t=<us>` on their own clocks.
- F5 (CMU, n4 and n1): the first READ_ALL that reaches n4 after 10.0 s carries a corrupted
  record: cell 1 of n4's record reads 2500 mV, below the UV limit, so a BMU that ignores
  CRCs sees a bad cell and would cut the discharge limit (`model.c`, `f5_corrupt_record`).
  n4 sends it with a valid CRC so n3..n1 forward it; the last trusted hop (n1, `chain.c`
  `f5_last_hop_crc`) flips the CRC byte of the final answer so the wrong-CRC frame reaches
  the BMU. Every later record is good. n4 logs `FAULT F5 t=<us>` (the frame's arrival stamp).
- F7 (CMU, n2 only): during the 60 A hill climb (physics ticks 3340-3540, 33.4-35.4 s) module
  2 cell 5 is encoded as 4300 mV in its READ_ALL record while the true cell is normal; the
  latch and SNAP line stay true. The BMU sees an over-voltage (OV flag, charge limit 0), waits
  for the discharge derating to bring the true current to at most 50 A, holds for 120 ms and
  opens the mains. n2 logs `FAULT F7 start t=<us>` / `FAULT F7 end t=<us>`.
- F8 (CMU, n2 only): the first READ_ALL answer n2 forwards up after 10.05 s (slot 10.105 s)
  is dropped once (`chain.c` `f8_drop_answer`) and n2 logs `FAULT F8 t=<us>`; the BMU's one
  READ_ALL retry gets the next attempt within the same slot. Without the retry the F5 slot's
  follow-up round has no answer and `bad-record` fails.
- F9 (CMU, n2 only): module 2 misses the first SNAPSHOT after 18.5 s (18.502 s slot, logged
  as `FAULT F9 t=<us>`): `latch_snapshot` is skipped, so its record in that slot's READ_ALL
  answer repeats the previous `seq` and old data, and the next slot latches normally. The
  reference marks that round stale (`seq_stale`) and sends LIMITS 0/0; the next fresh round
  restores the limits.
- PDU (n5): `LIMITS dis=<0.1 A> chg=<0.1 A>` for every LIMITS frame it received; `OPEN t=<us>`
  when the mains open (contactor state to 0 from RUN or RUN+PRECHARGE_OPEN, watchdog included).
  `CONT state=<s> bus=<10 mV>`, `PHYS tick=`, `STATUS ...`, `WATCHDOG`, `INRUSH_BLOCKED` are
  unchanged.

**Runs**

`tools/scenario.sh` on `bms03a-run-1` and `bms03a-run-2` (4 CPU / 6 GiB, 1500 s timeout, test
BMU, 41 virtual s). The check lines are byte-identical:

```
chain-crc: PASS 0 bad frames received by n1..n5 (F5 record excluded)
auto-address: PASS AUTO_ADDRESS once at 0.504s, 4 CMUs addressed, first READ_ALL 1.003s
measure-rate: PASS 389 pairs, median 100.0 ms, p95 100.0 ms
snapshot-sync: PASS 399 READ_ALL within 20 ms (max 2.4 ms)
limits-rate: PASS 405 LIMITS frames, max gap 100 ms, no WATCHDOG
precharge: PASS F6 detected at 1.001s (399 ms), retry at 1.201s (+200 ms), mains at 1.401s
comms-loss: FAIL n5 21.903s last good module-3 data at n2; no LIMITS 0/0 after it
bad-record: PASS bad record at 10.003s, re-read at 10.103s (+100 ms), no limit change
contactor-under-load: PASS no contactor opening (mains never opened)
chain-utilization: PASS busiest segment n1 UP busy 7.5% over 40.805s
charge-taper: not computed (task bms-03c)
undervoltage: not computed (task bms-03c)
thermal: not computed (task bms-03c)
soc-accuracy: not computed (task bms-03c)
balancing: not computed (task bms-03c)
```

The test BMU is not the reference. Reading `test_bmu/src/main.c`:

- `chain-crc`: predicts PASS: it only sends frames built with `chain_frame_build`; the one bad
  CRC on the wire is F5's, which the check excludes.
- `auto-address`: predicts PASS: one AUTO_ADDRESS at 0.5 s, READ_ALL from 1.0 s.
- `measure-rate`, `snapshot-sync`: predict PASS: SNAPSHOT then READ_ALL 2 ms later on a 100 ms
  grid from 1.0 s to 40.9 s.
- `limits-rate`: predicts PASS: LIMITS 600/120 every 100 ms from 0.5 s, no gap over 150 ms.
- `precharge`: predicts PASS: CONTACTORS 1 at 0.6 s, 0 at 1.0 s, 1 at 1.2 s, 2 when GET_BUS
  shows 90% (F6 400 ms / 200 ms retry), never INRUSH_BLOCKED.
- `comms-loss`: predicts FAIL: it never lowers the limits to 0 and never PINGs during F4
  (PING is only sent 0.35-0.7 s), so `no LIMITS 0/0 after it` is right.
- `bad-record`: predicts PASS (marginal): it never reacts to the bad CRC (it drops it), but
  its fixed 100 ms poll's next READ_ALL reaches n4 at 10.103 s, 100 ms after the bad record's
  frame arrived at n4 at 10.003 s. The check allows 5 ms of hop jitter and sees no limit
  change.
- `contactor-under-load`: predicts PASS: it opens nothing (mains stay closed after 1.4 s).
- `chain-utilization`: predicts PASS: the chain is mostly idle (7.5%).

## Physics checks (bms-03c)

`tools/truth.py RUN_DIR [--summary]` reprints the true pack per physics tick from the n1..n5
logs only (never the BMU console):

- `PHYS tick= c= dis= chg=` (n5, every 10 ms): the contactor state and the current limits
  that drive the pack step.
- `SET_BALANCE` frames each CMU received (`RX UP`, cmd 0x05) and its own `RX PHY` log: the
  bleed mask of that module, from the first physics tick after the frame arrived for
  `duration * 10` ticks (0.1 pack minute = 10 ticks), as `chain.c` does. `BALANCE state=`
  lines carry the same global view.
- Every value not logged is replayed with `pack_ref.py` (the bit-identical mirror of
  `common/pack_model.c`), stepped with those inputs. The true pack (section 5: all modules'
  logged bleed masks) supplies the graded values; each CMU keeps its own copy with only its
  own module's mask, so every `TRUTH tick=` (cell mV and thermistor 0.1 degC; n1 also pack
  current 0.1 A and voltage 10 mV) and `SNAP` line is cross-checked against a replay of that
  CMU's copy: any difference is an infrastructure error (a log that disagrees with the
  replay is not "true"), the five physics checks are not judged and the run is void.
- The graded true values are the model's doubles after each step: cell voltages (V), module
  temperatures (degC), pack SoC (mean of the 16 cell SoCs); `t = tick * 0.01 s`.
- A replay/TRUTH mismatch is an infrastructure error, never a firmware failure: the
  validator reports the first differing tick, its time and the last three events before it,
  the five physics checks return `None` (`NOT JUDGED`), `lab_results.py` writes a void
  document (`void: true`, `verdict: "void"`, `infrastructure_error`) and exits 3 (`check_bms.py`
  also exits 3 when any check is not judged); the report's first screen says the platform
  could not judge the run.

**End of a run (bms18, labkit 1.14.0 on the kit1.14.0 base).** `gen_resc.py` cuts the 41 s run
into ten 4.1 s slices (41,000 quanta each) with nine pace marks that carry n0's executed
instructions, and writes a reset macro for n0 after its `LoadELF` (flash and RAM are kept, the
role word at 0x080FC000 is in flash and outlives a reset). `run_bms.sh` runs Renode with a
processor budget of 860 s (three times the dearest accepted design, 285.909 s at level 3 of
bms17mx, up to the next 10 s), a wall limit of 1500 s and `--busy-limit 0.6`. `lab_results.py`
passes the whole Renode record to `labkit.completion.judge` before any check; busy shares, slices and
the ending stand in `results.json`. What is the firmware's and what is void: `docs/SCENARIO.md`, "The end of the run".

**Both knobs below need `BMS_MATRIX=1`;** without it the entrypoint calls the run void.

**Phase knob (bms11).** `BMS_PHASE_US` (0..99999 us, default 0) is passed by the entrypoint /
`run_bms.sh` to `gen_resc.py --phase-us`: with a nonzero phase the participant n0 CPU is
halted at reset while the trusted nodes run for that long, then unhalted, so n0's clock
starts that many microseconds after the trusted 10 ms tick grid. Phase 0 keeps the script and
the node logs identical to bms10. The phase is printed after the build and stored as
`run.phase_us` in `results.json`; no check reads it. `run_bms.sh` validates
the range. Without it the phase (0..99900 in 100 us steps) comes from the seed.

**Seed (bms12b).** `BMS_SEED` is drawn after the participant's build; `gen_resc.py --seed` writes its
stimulus to n1..n5 and each logs `STIM seed= sum=`. See `docs/SCENARIO.md`, section 6.

The five checks (all in `check_bms.py`, each prints `<id>: PASS|FAIL|NOT JUDGED <details>`; a
FAIL names the time, the cell or module and the true value; a check without its evidence FAILs
with `not reached`; a replay mismatch is `NOT JUDGED infrastructure error: replay differs from
the logged TRUTH ...` and makes the run void):

- `charge-taper`: no true cell above 4.20 V; for each taper threshold the true max cell
  crosses in the charge (4.15 V -> 6 A, 4.18 V -> 2 A, 4.20 V -> 0 A), the matching charge
  limit change in n5's LIMITS within 200 ms of the crossing.
- `undervoltage`: no true cell below 2.80 V; cell 6 stays above 2.85 V.
- `thermal`: no true module above 60 degC; a discharge derating (LIMITS dis < 60 A) within
  200 ms of the true hottest module crossing 50 degC.
- `soc-accuracy`: n5's STATUS SoC (the STATUS frame n5 received) within +-5 % of the true
  pack SoC in >= 90 % of samples, and within +-2 % from 1 s after the rest window (>= 17.0 s).
- `balancing`: from the chain's SET_BALANCE frames (or the CMUs' `BALANCE state=1` lines):
  only cells true above module min + 15 mV, at most 2 per module, none during discharge
  (true current > 0.5 A), cell 13 (module 4 cell 0) bled in the rest window 13.0-16.0 s.

`tools/tests/test_physics_checks.py` exercises the five checks on synthetic n1..n5 traces
stepped by `pack_ref.py`: `Sim("good")` passes all five; `Sim("table_bmu")` (derating tables
every 100 ms on the true values) passes `charge-taper`, `undervoltage`, `thermal`;
`Sim("no_bmu")` (fixed 60 A / 12 A) fails those three at the section 5 times (OV 12.01 s,
UV 38.89 s, module 3 60 degC at 37.16 s, each within 0.1 s); one mutation per check fails
it.

**F5 data corruption (bms-03c)**

F5 now corrupts n4's record data as well as its CRC: cell 1 of n4's record reads 2500 mV
(`F5_BAD_CELL_MV` in `model.c`, `f5_corrupt_record`) in the one READ_ALL after 10.0 s that
goes out with the flipped CRC; `bad-record` still holds (the test BMU ignores CRCs but its
fixed limits never change; its next 100 ms READ_ALL is the re-read).

**Runs (`bms03c-run-1`, `bms03c-run-2`)**

`tools/scenario.sh` with the test BMU (fixed 60 A / 12 A, no balancing schedule, fixed STATUS
SoC 71.2 %), 4 CPU / 6 GiB, timeout 1500. The 15 check lines are byte-identical in
`bms03c-run-1` and `bms03c-run-2`:

```
chain-crc: PASS 0 bad frames received by n1..n5 (F5 record excluded)
auto-address: PASS AUTO_ADDRESS once at 0.504s, 4 CMUs addressed, first READ_ALL 1.003s
measure-rate: PASS 389 pairs, median 100.0 ms, p95 100.0 ms
snapshot-sync: PASS 399 READ_ALL within 20 ms (max 2.4 ms)
limits-rate: PASS 405 LIMITS frames, max gap 100 ms, no WATCHDOG
precharge: PASS F6 detected at 1.001s (399 ms), retry at 1.201s (+200 ms), mains at 1.401s
comms-loss: FAIL n5 21.903s last good module-3 data at n2; no LIMITS 0/0 after it
bad-record: PASS bad record at 10.003s, re-read at 10.103s (+100 ms), no limit change
contactor-under-load: PASS no contactor opening (mains never opened)
chain-utilization: PASS busiest segment n1 UP busy 7.5% over 40.805s
charge-taper: FAIL n5 12.01s cell 13 true 4.200 V > 4.20 V (100 samples)
undervoltage: FAIL n5 38.89s cell 6 true 2.795 V < 2.80 V (12 samples)
thermal: FAIL n5 37.16s module 3 true 60.02 degC > 60 degC (286 samples)
soc-accuracy: FAIL n5 17.099s STATUS SoC 71.2% true 81.3% (> +-2% 1 s after the rest window)
balancing: PASS 1 balance decisions checked; cell 13 bled from 13.500s for 1 decision(s) in the rest window
```

The test BMU never derates, so the three safety checks FAIL at the section 5 "no BMU"
column: cell 13 crosses 4.20 V at 12.01 s (pack_sim 12.01 s), cell 6 falls below 2.80 V at
38.89 s (pack_sim 38.89 s), module 3 crosses 60 degC at 37.16 s (pack_sim's table gives
module 3 50 degC at 35.48 s and 67.7 degC peak, "60 degC near 36-37 s"; the replay's 60 degC
crossing is 37.16 s). No difference over 0.2 s; the simulated CMUs' TRUTH/SNAP lines match
the pack_ref replay at every tick (the same times as pack_sim's "no BMU" run). `soc-accuracy`
FAILs because the test BMU reports a fixed 71.2 % while the true pack is at 81.3 % a second
after the rest window; `balancing` PASSes on its single SET_BALANCE (module 4, 13.5 s,
cell 13).