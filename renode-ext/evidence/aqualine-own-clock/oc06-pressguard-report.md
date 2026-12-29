# oc06 — why PressGuard's reference fails when every emulated machine has its own clock

29 Dec 2026. No git tree changed. Evidence in `~/lab-runs/oc06/`.

## Answer
Channels A (n0) and B (n1) are the same ELF, boot together and transmit on one shared byte-wide UART hub at the same
virtual instant (own run, `P-n0.log` / `P-n1.log`: `OUT 2840047 ch=A ...` and `OUT 2840047 ch=B ...`). The hub has no
arbitration and the protocol assumes frames stay whole. On the shared clock with serial turns they happen to stay whole;
with own clocks they do not always: the plant loses B's OUTPUT telegrams, reports `sequence`, then `timeout`, and
drops the valve. With a hub that keeps each sender's frames whole, every check passes on both clocks.

Class: **validator or generator** (the hub topology of the network the harness builds), showing through hub delivery.
The stock synced hub does not cure it. It is not a clock comparison in the reference firmware.

Where (in `~/lab-audit/pressguard`):
- `trusted/tools/gen_resc_hmi.py:92-95` (P and E: n2, n0, n1, n4 on one hub), `trusted/tools/gen_resc_net.py:122-125` (N: n3, n0, n1, n4 on `cellnet`);
- `reference/firmware/src/main.c:463` (both channels start the same 4 ms timer at boot, no offset) and `:281-292` (bytes are polled out, no medium access);
- `trusted/plant/src/main.c:285-296` and `trusted/common/pg_safety.c:187-199` only react to it (30 ms watchdog).

Limit of the evidence: the bytes on the wire were not captured. The interleaving is inferred from equal send times,
from the merged-by-time hub losing both channels from the start, and from the repair below.

## Flight A (`ps19-l4-oc2`, row `base`, `PG_SEED=3 PG_KEEP_GOING=1`)
| row | verdict | s | failed checks |
|---|---|---|---|
| reference@stock | pass | 610 | - |
| reference@own | fail | 732 | 9: production, curtain-share, mute-and-return, two-hand, comm-detect, comm-classify, input-discrepancy, channel-loss, crosslink-reject |
| reference@own+hub | fail | 881 | 15: boot-ready, production, curtain-stop, curtain-share, mute-and-return, two-hand, estop-reset, hmi-no-motion, comm-detect, comm-classify, comm-benign, input-discrepancy, valve-monitor, channel-loss, crosslink-reject |
| reference@own+hook | fail | 738 | 5: production, two-hand, comm-classify, input-discrepancy, valve-monitor |
| reference@all | fail | 882 | 15: the same ids as own+hub |

Calibration (scripts of the 3 segments, per row): stock `mach create` 12, `CreateUARTHub` 8; own `CreateMachineWithClock` 12,
`mach create` 0, `CreateUARTHub` 8; own+hub `CreateSyncedUARTHub` 8, `CreateUARTHub` 0; own+hook `SyncBeforeWrites` 12; all 12/8/12.
`@stock` passes and `@own` fails exactly the 9 expected checks.

## Where the runs part
Logs: `a/p1/.../reference@stock/output/nodes/`, `a/p2/.../reference@own/output/nodes/` (also copies in `a-early/`).

1. From boot, stamps differ by tens of us (execution time becomes visible): `P-n0.log` `4000 ch=A state=0` / `4036 ch=A state=0`.
2. First difference in behaviour, harmless as far as seen: the plant's INPUT period. `N-n2.log` line 60:
   stock `IO 505005 tx_input conn=A inputs=0f0f seq=62`, own `IO 506022 tx_input conn=A inputs=0f0f seq=58`.
   Mean period 8001 us stock, 8560 us own. `trusted/plant/src/main.c:380` (`now - last_tx_us >= TX_PERIOD_US` in a
   loop that wakes about every 1 ms) takes 9 ms when the wake-up is a few us early. Harness firmware; the same kind of
   clock assumption AquaLine had. No failed check was traced to it.
3. First failing event, `P-n2.log` line 309:
   stock has only `PLANT 2840000 111500 250000` there; own has
   `IO 2840032 conn=B error=sequence` / `EVT 2840032 valve_cmd ch=B down=0 seq=353`, then `IO 2854032 conn=B error=timeout`,
   and `P-n1.log` `2868032 ch=B state=7 faults=0010` (cross-monitor).
   The same within 7 ms in the other segments: `E-n2.log` `IO 2846025 conn=B error=timeout`, `N-n2.log`
   `IO 2847030 conn=B error=timeout` (the reported symptom). B's log shows it went on sending until 2.868 s.
4. `own+hub` (the synced hub merges bytes by time, then sender name): `P-n2.log` `IO 31048 conn=A error=timeout`,
   `IO 31048 conn=B error=timeout`, no `conn=.. enabled` line before. Equal-time frames are destroyed from the first one.
5. `own+hook` moves the losses to 128 ms (`P-n2.log`, `E-n2.log`: `IO 128023 conn=B error=sequence`): timing decides when.

## Flight B: repair by giving the shared hub a single wire
`overlay3` (`ps19-l4-oc3`) changes only the overlay's copy of `SyncedUARTHub.cs`: on a hub with more than two
stations one sender's burst is delivered whole before the next one's (released after 300 us of silence).
Diff: `~/lab-runs/oc06/bus-hub.diff`. A probe run compiled it (`smoke/log.txt`: `HUB-OK`). The pack was not changed,
so no copy of it was made. This is a simulator-side repair to confirm the cause, not a product fix.

| row | verdict | s | failed checks |
|---|---|---|---|
| reference@own+bus (`oc06-b`) | pass | 901 | - |
| reference@stock+bus (`oc06-b2`) | pass | 962 | - |

Passes on both: the confirmation. `own+bus` still has the longer INPUT period (mean 8565-8569 us), so that
difference alone fails no check. Under `own+bus`, `P-n2.log` has 0 `error=` lines (own: losses from 2.840 s).
Scripts: own+bus `CreateMachineWithClock` 12, `CreateSyncedUARTHub` 8, `CreateUARTHub` 0; stock+bus `mach create` 12,
`CreateSyncedUARTHub` 8, `CreateUARTHub` 0.

## Changes to the procedure
- Flight B was two batches (`oc06-b`, `oc06-b2`), one row each, to keep at most 2 pods while flight A finished.
- The repair is in the image, so it has its own overlay (`overlay3`) and no pack copy.
- Finished rows were also read from the running pods with `kubectl exec ... tar` (read only) into `a-early/`.
- `overlay/ownclock_kit.py` also refuses to edit an already edited `resc.py` (the first try of the edit ran twice).
- Own clocks take their quantum at creation, before the scripts call `SetGlobalQuantum`; the scripts ask for
  100 us, which I take to be Renode's default (not checked).

## Not found out
- No byte capture, so which bytes of which sender interleave, and why the stock hub keeps frames whole for the
  first 2.8 s under own clocks, is not shown.
- No product repair flown (separate lines per channel in the generators, or arbitration in the kit's hub). One
  seed only (3), one flight per row.
- Why the hook changes which checks fail beyond moving the first loss to 128 ms.

RESULT: A and B transmit at the same instant on one shared UART hub with no arbitration (gen_resc_hmi.py:92-95, gen_resc_net.py:122-125); own clocks break the frames; class validator/generator (hub topology); a one-wire hub passes on both clocks
CALIBRATION: stock pass; own fail, 9 checks as expected; own CreateMachineWithClock 12 / mach create 0; own+hub CreateSyncedUARTHub 8 / CreateUARTHub 0
VARIANTS: stock=pass(0) own=fail(9) own+hub=fail(15) own+hook=fail(5) all=fail(15) own+bus=pass(0) stock+bus=pass(0)
REPAIR: passes on both
NOT DONE: byte capture of the collision; product-side repair; other seeds
