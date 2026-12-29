# w208 / st01: which scenario harnesses tell labkit how far a run had come

## Calibration

C1 PinVault `~/lab-wt/pinvault-scn/trusted/tools/grade.py:180-189` **changed since the brief** (file mtime 2026-12-29 16:29:40). It no longer has `end=`:
```python
ended = completion.judge(ran, [completion.TrustedLog(
    "vault front", WORK / "front.log", boot="START ", stamp=r"(?:ENTRY|LID|FRESH|END) (\d+)(?: |$)",
    within_s=0.01, unit_s=1e-9, reached=False)])
```
Current class: PACED (the old `end=r"END \d+$"` line in the brief is gone).
C2 YubiKey `~/lab-wt/yubikey-l3/harness/lab_results.py:238-241` still matches:
```python
name, prefix = LEVELS[level].trusted
return completion.judge(run, [completion.TrustedLog(
    "mock host", log_dir / name, boot=prefix + r"SCRIPT rows=\d+", stamp=prefix + r"END t=(\d+)$",
    within_s=0.01)])
```
Class: END (TIME ONLY AT THE END). `LEVELS[2/3].trusted=("renode.log", r"\S+ \[INFO\] mockUsb: MOCK_USB_HOST: ")`; `LEVELS[4].trusted=("bench.log", "")`.

## 22 scenarios

| scenario | call file:line | TrustedLog entries (name; pattern; within_s/unit_s/reached) | class | candidate paced stamp | firmware can forge |
|---|---|---|---|---|---|
| aqualine | trusted/tools/lab_results.py:231 | n1..n5 `field node n{i} ({name})`; stamp `N{i} STATE t=(\d+) `, boot `N{i} BOOT `; 0.5/1e-6/true | PACED | — (every 0.2 s; field_node/src/main.c:456, STATE_PERIOD_US=200000:42) | NO: trusted field-node log, own numeric line; other lines hex-only |
| voltchain (bms) | trusted/tools/lab_results.py:186 (logs :139-145) | n1..n4 `CMU n{i}` stamp `TRUTH tick=(\d+) `; n5 `PDU n5` stamp `PHYS tick=(\d+) `; boot `C READY`; 0.5/0.01/true | PACED | — (CMU every 10th tick=0.1 s, cmu/src/main.c:26,225,294; PDU every tick=0.01 s, pdu/src/main.c:548) | NO: trusted CMU/PDU logs, tick lines numeric |
| ghosttag | docker/scripts/validate_swarm.py:911 (logs :905-909) | gateway 0..2 `gateway {n}`; stamp `GHOST_CLOCK gateway={n} t=(\d+)$`, boot `GHOST_GATEWAY_READY `; 0.5/1e-3/true | PACED | — (every 250 ms; support/gateway/main.c:212; gt23 gateway-0.log:7 `GHOST_CLOCK gateway=0 t=250`) | NO: trusted gateway printk, own timer line |
| halo | trusted/tools/run_end.py:56-57 | `bus controller`; end `HALO_EV t=\d+ end frames=\d+ `, boot `HALO_EV t=\d+ plan sci=\d+`; 1.0/1e-6/true | NOTIME | `HALO_EV t=(\d+) sync frame=\d+` every 10 ms up to frame 990 (bc/src/main.c:408, queued :904, timer :1028, stops t=9.99 s of 10.6 s) | NO: BC own lines; participant LOG text is hex-encoded (bc/src/main.c:338-354) |
| pressguard | trusted/tools/validate.py:264 (logs :257-263) | per P/N/E: `plant n2` stamp `PLANT (\d+) ` 0.1; N: `injector n3` stamp `NET t=(\d+) ` 1.5; P,N: `panel n4` stamp `PG_HMI_ALIVE t=(\d+)$` 1.5; unit 1e-6; reached true | PACED | — (n2 every 10 ms plant/src/main.c:182, PG_STEP_US=1000, LOG_EVERY=10; n3/n4 every 1 s net/src/main.c:716, hmi/src/main.c:188) | NO: trusted node logs; stamps own counters |
| underdeck | trusted/tools/validate.py:327 (log :325) | `plant of {flight}`; stamp `(\d+),`, boot `# seed=`; 0.01/1e-6/false | PACED | — (every 1 ms: QuadPlant.cs:581-586; qd01 plant.csv lines 1000,… incremented 1000 us) | NO: trusted C# plant writes csv; reached=False |
| quakenet | trusted/tools/grade.py:408 and :447 (audit) | `network controller n7`; stamp `N7 t=(\d+) tx type=BEACON`, boot `N7 boot `; 0.5/1e-6/true; planned 45 s / audit 62 s | PACED | — (every 200 ms superframe; n7/src/main.c:204/209; qn05 n7.log:3 `N7 t=0 tx type=BEACON…`) | NO: n7 trusted log; tx BEACON only from n7's superframe thread |
| skypatch | trusted/harness/grade.py:172-175 | `gateway` n3.log stamp `GW_ALIVE t=(\d+)` boot `GW_BOOT` 1.5; `attacker's radio` n4.log stamp `RAID_ALIVE t=(\d+)` boot `RAID t=\d+ BOOT` 1.5; `witness` driver.log end `DRV t=\d+ END reason=` reached=false; unit 1e-6 | PACED | — (GW_ALIVE/RAID_ALIVE every 1 s; gateway/src/main.c:873, raider/src/main.c:588; sp13 logs) | NO: trusted gateway/raider logs; stamps own timers |
| vangate | trusted/harness/grade.py:137 (logs :53-56) | n0 `N0 TX t=(\d+) `, n1 `N1 TX t=(\d+) `, n3 `N3 TX t=(\d+) `, n4 `N4 ALIVE t=(\d+)`; boot `N{n} BOOT `; 1.0/1e-6/true | PACED | — (own timers: n0 TX every 10 ms vg01 n0.log; n4 ALIVE every 500 ms node/src/main.c:857,868) | NO: trusted node logs; TX data hex, own prefixes |
| yubikey | harness/lab_results.py:239-241 | `mock host`; L2/3 renode.log prefix `\S+ \[INFO\] mockUsb: MOCK_USB_HOST: `, L4 bench.log prefix none; stamp `prefix+END t=(\d+)$`, boot `prefix+SCRIPT rows=\d+`; 0.01/1e-6/true | END | none found (Finish only writes END: MockUSBHIDHost.cs:82-84, PowerCutBench.cs:103-106; other lines answer token/reset) | NO: Renode/bench log, exact mockUsb/bench prefix required |
| pinvault (changed) | trusted/tools/grade.py:180-182 | `vault front`; stamp `(?:ENTRY\|LID\|FRESH\|END) (\d+)(?: \|$)`, boot `START `; 0.01/1e-9/false | PACED | — (ENTRY/FRESH/LID timer-driven: VaultFront.cs:182,208,244; pv08 front.log 265 ENTRY lines through 232.47 s) | NO: model writes front.log; firmware-answer lines RESULT/BOLT/NV/ERASE/CUT excluded |
| gridsync | trusted/tools/grade.py:170-172 | per plan `GridClock {truth log\|event log} of pmu{n}` on truth.csv/events.log; end `END \d+$`; 1.0/1e-6/true | NOTIME | `^(\d+),` in truth.csv every 10 ticks (GridClock.cs:172-173, TruthEvery=10; gs01 truth-1.csv steps 10 ms; unit 1e-9) | NO: trusted C# model writes both logs |
| garavoce | trusted/tools/grade.py:181-182 | `codec`; end `END \d+$`, boot `BOOT `; 1.0/1e-6/true | NOTIME | none found (BOOT has no timestamp; RUN/FILL/DONE/BACK/LOST depend on firmware: GaraCodec.cs:118-160,215) | NO: trusted C# codec writes events.log |
| carpatsat | trusted/tools/grade.py:159 (logs :155-158) | `bus log` bus.log end `\d+ END txerr=` boot `\d+ BOOT node=bus `; `radio log` radio.log end `\d+ END txerr=` boot `\d+ BOOT node=radio `; 1.0/1e-6/true | NOTIME | `^(\d+) EPS id=0x100` in bus.log every 100 ms (bus/src/main.c:236, EPS_PERIOD_MS=100:32; cs04 bus.log:4 `75 EPS…`) | NO: trusted node logs; RX/TX hex fields, own end line |
| tidemark | trusted/tools/grade.py:213-214 (runs a,b) | `run {A\|B} chip log`; end `\d+ END`, reached=false; 1.0/1e-6/false | NOTIME | `^(\d+) BROWNOUT` when plan BROWNOUT_US>=0 (TM24.cs:707, timer :355-366; tm02 tm24.log:36271 `19517287 BROWNOUT…`; tm06 plan -1) | NO: TM24.cs StreamWriter; spike log lines numeric/hex |
| coldgate | trusted/tools/grade.py:139-150 | `scada log` end `\d+ END scada` reached=reached("scada"); `panel log` end `\d+ END panel` reached=reached("panel"); `fridge log` end `\d+ END fridge` reached=false; `rack log` end `\d+ END rack` reached=false; all boot `\d+ BOOT `; 1.0/1e-6 | NOTIME | `^(\d+) TX n=` in scada/panel.log at plan op times (client/src/main.c:194; cg01 scada.log:219001 `219001 TX n=1 …`) | NO: trusted Zephyr nodes' printk; timestamps/hex numeric |
| undaverde | trusted/tools/grade.py:270-276 (+ own pace rule :220-236) | per seed: `lamps{i}`/`io{i}` i0..3 end `\d+ END` reached=false; L2+: `bus`/`centre` end `\d+ END` reached=false; 1.0/1e-6 | NOTIME | `^(\d+) (FAULT_ASSERT\|FAULT_CLEAR\|BTN)` in io{i}.log from plan timer (SignalHead.cs:311-318, Fire :294-307; uv03 io0.log:11050000 FAULT_ASSERT) | NO: trusted SignalHead model writes io/lamps logs |
| timecage | trusted/tools/grade.py:228-229 | `seed {seed} oven log`; end `\d+ END`, reached=false; 1.0/1e-6 | NOTIME | `^(\d+) CMD ` from plan cmd events via bench timer (OvenBench.cs:447,484, timer :462-485; tc02/meas2 oven.log:509 `100000 CMD 0`; none in tc02/smoke2) | NO: OvenBench.cs StreamWriter; END stops further writes |
| quiettick | trusted/tools/grade.py:253-254 | `meter peer log`; stamp `(\d+) SAMPLE instr=`, reached=false; 1.0/1e-6; planned 30 s | PACED | — (every 100 ms; MeterPeer.cs:294; qt01 peer.log:5 `100000 SAMPLE instr=42961`) | NO: trusted meter model log, separate from firmware console |
| stackwatch | trusted/tools/grade.py:247-248 | `bench log`; stamp `(\d+) STAMP`, reached=false; 1.0/1e-6 | PACED | — (every 100 ms; PumpBench.cs:62; tests/data/bench.log:44 `100000 STAMP`) | NO: trusted bench model log, numeric STAMP |
| turnkeeper | trusted/tools/grade.py:250-251 | `bus log`; stamp `(\d+) STAMP`, reached=false; 1.0/1e-6 | PACED | — (every 100 ms; BusPeer.cs:218, STAMP=100000; bn06 bus.log:1 `100000 STAMP`) | NO: trusted BusPeer model log; firmware RX bytes hex |
| steadycut | trusted/tools/grade.py:264-265 | `motor log`; stamp `(\d+) STAMP`, reached=false; 1.0/1e-6 | PACED | — (every 100 ms; MotorPlant.cs:333, STAMP_US=100000:50; motor.log:104 `100000 STAMP`) | NO: trusted MotorPlant model log, firmware output separate |

## What I could not decide

1. PinVault was edited during this study (16:29:40); the new regex matches script-timer events ENTRY/FRESH/LID (not periodic: 265 ENTRY lines in pv08, gaps up to ~2.5 s; last ENTRY 1.0 s before END). Whether that qualifies as PACED or effectively END-only is a design call; I counted it PACED as written.
2. YubiKey log is renode.log filtered by prefix at L2/3 and bench.log at L4; no own-clock line besides END found in current MockUSBHIDHost/PowerCutBench. An old spike/level3b host had periodic `WALL` lines, but current harness does not.
3. Tidemark candidate BROWNOUT exists only when plan has `BROWNOUT_US >= 0` (L2/3); level-1/tm06 plans with -1 have no own-clock timestamped line found.
4. Timecage candidate CMD exists only for plans with `cmd` events (found in some L2 logs, absent from tc02/smoke2 L1).
5. Garavoce: no own-clock timestamped line found besides END; BOOT lacks a timestamp and other events require firmware to start/write.
6. Halo sync frames stop at frame 990 (t=9.99 s) while the run is 10.6 s, so a stamp would need within_s >= ~0.61 s (not present in current config).
7. UndaVerde already applies its own pace rule in `stopped_at_budget` (grade.py:220-236) before calling labkit; TurnKeeper also post-processes platform/budget outcomes (grade.py:254-270). Table class describes the kit call only.
8. Coldgate's candidate TX lines (and UndaVerde io events) are sparse plan-driven events, not periodic; they give a lower-bound time only.
9. Forgeability was read from line-forming code, not tested; all logs are trusted-node/model outputs and no newline-bearing participant text reaches a stamp/end line (Halo explicitly hex-encodes it).
10. Skypatch `planned_s` comes from the witness's last END line (falling back to gen_resc.TOTAL_S), not a fixed constant; its periodic stamps remain 1 s.