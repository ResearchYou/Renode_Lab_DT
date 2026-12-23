# renode/ — the board and the bus of the AquaLine scenarios

This note is copied into the image at `/workspace/renode/README.md`. It describes the emulated
plant; the harness never trusts anything under `/workspace/renode`. The real run script is
generated inside the image by `trusted/tools/gen_resc.py` into `/tmp/plc/dump/aqualine.resc`.

## Board and bus

Six `stm32f4_discovery-kit` machines share one UART hub (`rs485`) that models the plant's
RS-485 bus:

- `n0` is your PLC: the Zephyr ELF built from `firmware/`. It is the only Modbus master.
  USART2 is its console (`output/logs/n0.log`, never graded); USART3 is the RS-485 bus.
- `n1`..`n5` are the five trusted field nodes, one ELF built from `trusted/field_node` with a
  role word set per machine. They are not yours to change; each overhears every frame on the
  bus, answers for its own unit id, and keeps a copy of the plant:

| Node | Unit | Device |
|---|---|---|
| `n1` | 1 | Intake pump VFD (`RUN`, `SPEED_PCT`, inputs `FLOW_LPM_X10`, `MOTOR_TEMP_X10`, `FAULT_CODE`) |
| `n2` | 2 | Chlorine dosing pump (`ENABLE`, `DOSE_ML_H`, inputs `ACTUAL_DOSE_ML_H`, `TANK_PCT`) |
| `n3` | 3 | Clearwell tank (`OUTLET_VALVE`, inputs `LEVEL_MM`, `TEMP_C_X10`) |
| `n4` | 4 | Water quality analyzer (`CL_MG_L_X100`, `PH_X100`, `TURB_NTU_X100`, `STATUS`) |
| `n5` | 5 | HMI / alarm annunciator (FC 0x10 block write of registers 0..6) and bus monitor |

The bus runs at **19200 baud, 8E1** (11 bits per byte, 573 us per byte). The nodes enforce
the Modbus RTU timing: a request must start after 3.5 character times of silence (T3.5 =
2.0 ms); a gap of more than 1.5 characters inside a frame breaks it (`st=SPLIT`); more than
256 bytes in one frame is `st=OVF`. The monitor (`n5`) logs every frame it sees; each node
logs its own `STATE`, `APPLY`, `FAULT`, `CRC_BAD`, `SENT` and `IDLE` lines to USART2
(`/tmp/plc/dump/n1.log`..`n5.log`), which are the logs the checks read.

## Run script files

- `run_test.resc`, `run_metrics.resc` — legacy Renode scripts from the earlier RP2040
  hello-world template (`boards/initialize_raspberry_pico.resc`, `uart0` to
  `output/uart_output.txt`, `emulation RunFor 15 s`). Kept for reference; the AquaLine
  harness does not load them.

The AquaLine entrypoint (`docker/scripts/entrypoint.sh`) calls `trusted/tools/run_plc.sh`,
which builds the trusted field node and the participant PLC with west, runs `gen_resc.py`
(six `stm32f4_discovery-kit.repl` machines on the `rs485` UART hub, USART2 logs to
`/tmp/plc/dump/n1.log`..`n5.log`, faults from the variant) and launches Renode for 30 virtual
seconds.