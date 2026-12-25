# VoltChain Renode notes

The participant sees this directory as `/workspace/renode` (read-only). The trusted run does
**not** read any file in it: the test harness generates its own Renode script from
`trusted/tools/gen_resc.py` at run time so that a participant cannot change how the scenario
is emulated. This README describes what that trusted run does and which logs come back.

## What the trusted run does

`trusted/tools/run_bms.sh` is started by the image entrypoint with the participant firmware
tree (`/workspace/firmware`):

1. It builds the two trusted Zephyr applications (`cmu` for n1..n4 and `pdu` for n5) as root
   in its work directory.
2. It builds the participant firmware through `labkit.sandbox`: as a user of its own, in a scratch
   directory, with `west build -p always -b stm32f4_disco`. Every process of that user is stopped
   before `zephyr.elf` is fetched, and the trusted files are compared with a record taken before the
   build. A red build ends the run here. Then the start phase is drawn.
3. It writes a fresh Renode script (`voltchain.resc`) for **six machines**, all using
   `stm32f4_discovery-kit.repl` with Zephyr 4.4.1:
   - n0: the participant BMU; n1..n4: trusted CMUs; n5: trusted PDU.
   - The role word at `0x080FC000` is written with each machine's node index.
   - Hubs: `chain01` (n0 USART3 to n1 USART3), `chain12`..`chain34` (each CMU's USART1 down
     to the next CMU's USART3), `pdu` (n0 USART1 to n5 USART1) and `physics` (UART4 of
     n1..n5).
   - Every machine's USART2 is connected to its own log file `n0.log`..`n5.log`.
   - Execution is serial (`SetGlobalSerialExecution true`) with a 100 us quantum, the
     SysTick frequency is set to 168 MHz, and the emulation runs for **41 virtual seconds**
     by default (`VC_SECONDS` or the third argument of `run_bms.sh` changes it).
4. It runs Renode through `labkit.resc run`, with a processor budget of 1200 s and a wall clock limit of
   1500 s, and records in `renode.json` how it ended. The script ends with a marker that names the planned
   end (`Resc.finish`); `labkit.completion` decides from both whether the logs may be judged.

## Logs that come back

The entrypoint copies the dump directory into `/workspace/output/logs/`, and also copies the
build and Renode output files. The results report includes them as attachments:

| File | Content |
|---|---|
| `logs/n0.log` | Participant BMU console (USART2 `printk` output). Useful for debugging, never graded. |
| `logs/n1.log` .. `logs/n5.log` | Trusted CMU and PDU evidence logs: every chain/PDU frame with direction, line and timestamp, plus physics, contactor, limits, status and fault markers. The validator reads only these logs (plus its replay of the pack model). |
| `logs/voltchain.resc` | The generated Renode script for this run. |
| `bmu.build.log` | Build log of the participant firmware (compiler errors appear here and in the report on a failed build). |
| `cmu.build.log`, `pdu.build.log` | Build logs of the trusted applications. |
| `renode.out`, `renode.json` | Renode's output, and how it ended: exit code, wall and processor time, end marker seen. |

`results.json` and `report.html` are written to `/workspace/output`. The run exits 0 only if
the build succeeded and `run-completes` and all 17 checks in `trusted/tools/check_bms.py` pass.