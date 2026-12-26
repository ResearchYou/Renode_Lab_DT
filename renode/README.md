# Renode and the trusted bench

The five Renode machines (the gateway, two Modbus TCP clients on an Ethernet switch, two Modbus
RTU devices on a UART hub), the trusted node firmware and the generated `run.resc` are part of
the grader under `/workspace/harness`; the participant's firmware does not change them.  You
edit the four files in `firmware/src/` (`mbap.c`, `rtu.c`, `rtu_rx.h`, `gateway.c`); the other
files (given `main.c`, `rs485.c`, headers, `prj.conf`, overlays, `CMakeLists.txt`) are replaced
by the harness's copies before the graded build.