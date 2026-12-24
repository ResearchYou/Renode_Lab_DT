# Renode bench for VanGate

The harness starts five `stm32f4_discovery-kit.repl` machines with the `CAN.LabSTMCAN` model:
n0 VCU (0x101), n1 BMS+ABS (0x110, 0x130, 0x1A0), n2 gateway (your firmware, can1 = pt
powertrain bus, can2 = body bus), n3 body controller (0x310), n4 OBD dongle and workshop
tester (0x7E0/0x7E8). Both CAN hubs run at a 100 us quantum with serial execution.

The gateway's USART2 is a debug console only; it is never graded. `docs/vangate.dbc` and
`firmware/include/vangate_dbc.h` hold the message layouts, and `docs/GATEWAY_RULES.md` holds
the gateway rules. The run lasts 30 virtual seconds.
