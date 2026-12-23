# VanGate gateway rules (reference gateway, without diagnostics)

These are the rules the gateway firmware must follow. They are written in the gateway's own
terms; the message catalogue and bit layouts are in `docs/vangate.dbc` and
`trusted/common/vangate_dbc.h`.

R1. **Validation of powertrain messages.** A powertrain frame is accepted only if its DLC
    is 8, its CRC (byte 7, CRC-8 SAE J1850 over the big-endian 16-bit data id and bytes 0-6)
    matches, and its 4-bit alive counter (byte 0, bits 0-3) passes the counter rule. The
    counter rule compares the received counter with the message's reference counter:
    `d = (counter - reference) mod 16`. A step of 1 or 2 is accepted and becomes the new
    reference. A step of 0 (repeated counter) or a step greater than 2 (jump) is a counter
    fault: the frame is discarded, and after a jump the reference counter is set to the
    received value. A repeated counter leaves the reference unchanged. The first frame with
    a good DLC and CRC after the gateway starts, or after the message has timed out (R3),
    is accepted without comparing counters and establishes the reference. Every discarded
    frame increments one drop counter for its message and its cause (DLC, CRC or counter);
    the four sets of drop counters are printed on the debug UART once per second.

R2. **Cluster frame 0x300.** Every 50 ms the gateway transmits `0x300` on the body bus.
    Its fields are built from the latest accepted powertrain messages at the moment the
    frame is assembled:
    - `DispSpeed` is the latest accepted `0x101` vehicle speed converted from 0.01 km/h to
      the 0.1 km/h step with rounding to the nearest step (clipped to the 12-bit range);
    - `SoC` is the latest accepted `0x1A0` state of charge converted from 0.5 % to the 1 %
      step with rounding to the nearest step (clipped to the 7-bit range);
    - `BattLow` is 1 when the unrounded state of charge is strictly below 10.0 %, so 9.5 %
      displays as 10 % and has `BattLow = 1`, 10.0 % has `BattLow = 0`;
    - `BrakeWarn` is the `BrakeFault` bit of the latest accepted `0x130`;
    - `PackPower` is the latest accepted `0x1A0` `PackV * PackI / 1000` rounded to the
      nearest kW (halves away from zero), saturated to -127..+127, signed 8 bit, 1 kW per
      step, little-endian, bits 32..39;
    - the 4-bit alive counter in `0x300` increments by 1 modulo 16 on every frame.
    If no accepted `0x1A0` has arrived yet, its values are zero; likewise `BrakeWarn` is 0
    before any accepted `0x130`.

R3. **Timeout of 0x101.** At the moment a `0x300` is assembled, if no accepted `0x101` has
    arrived yet, or the latest accepted `0x101` is older than 30 ms, `SpeedValid` is 0 and
    `DispSpeed` is transmitted as 0 (its value is not judged). `SpeedValid` returns to 1
    only after two consecutive valid `0x101` frames have arrived after the timeout (an
    invalid `0x101` frame resets the count); it then shows the latest accepted speed. The
    first valid `0x101` after the timeout also re-establishes the R1 counter reference.
    `0x130` and `0x1A0` do not time out: their latest accepted values are kept.

R4. **Door frame 0x210.** The gateway transmits `0x210` on the powertrain bus every 100 ms
    and immediately when the door bits in a `0x310` frame received on the body bus change,
    so that a change is visible on the powertrain bus within 20 ms. Each `0x210` carries the
    current `DoorOpen` bits (from `0x310`), a 4-bit alive counter that increments by 1
    modulo 16 on every frame, and a valid CRC (data id `0x0210`).

R5. **Firewall.** The gateway transmits only `0x210` on the powertrain bus and only `0x300`
    on the body bus. Body-bus frames with any id other than `0x310` are ignored. Frames
    received on the powertrain bus are never forwarded unchanged to the body bus or the
    powertrain bus.

**Phase option.** The build option `GW_PHASE_US` (default 0) shifts the start of the 50 ms
`0x300` cycle by that many microseconds. It exists only for the checker's phase sweep.
