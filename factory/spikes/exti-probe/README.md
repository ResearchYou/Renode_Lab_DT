# ex01: does an interrupt input share its line with pin n of another port? (Renode 1.16.1)

**Effect.** On **STM32F4 only**, EXTI line n is the OR of pin n of every port: the platform file wires
every port straight into the EXTI and leaves SYSCFG_EXTICR out. **STM32F7 and nRF52840 are clean.**
None of the sixteen scenarios has a GPIO interrupt input, so **none suffers**.

Image `renode-lab/base:zephyr4.4.1-renode1.16.1`, one machine, serial execution.
`PREDICTION.md` (commit `032d43a5`, 27 Dec 09:57:34) was written before the first pod (09:58:48).

## Cause

| Family | Platform file of the image | Line n |
|---|---|---|
| STM32F4 | `cpus/stm32f4.repl:73-119`: `gpioPortA..K: [0-15] -> exti@[0-15]`; no SYSCFG peripheral | **port-blind**: the sources are OR-ed |
| STM32F7 | `cpus/stm32f746.repl:58-104`: `[0-15] -> syscfg#N@[0-15]`; `:149-150` `syscfg: Miscellaneous.STM32_SYSCFG`, `[0-15] -> exti@[0-15]` | port selected by SYSCFG |
| nRF52840 | `cpus/nrf52840.repl:52` `gpiote: GPIOPort.NRF52840_GPIOTasksEvents`; measured, its source is not in the image | port selected by GPIOTE |

It is the wiring, not the GPIO port model forwarding its writes: with port B's line removed from a
copy of `stm32f4.repl` (`f4cut`) every effect of an output on PBn is gone, and with all ports wired
through `STM32_SYSCFG` as the F7 file has them (`f4syscfg`) every pair on F4 is clean. Renode's
model sources are not in the image (compiled), so the OR combiner itself was not read.

## Counts

Each window has 10 input pulses (rise trigger: 10 edges to see; both edges: 20) or 10 output pulses
with no input edge. Cases: **a** output pulses, input idle; **b** input pulses, output low;
**c** input pulses, output high; **h** input held high, output pulses; **f** b, c, h again with a
Renode `Button` in place of the monitor's `OnGPIO`. Cells are interrupts `rise / both`.

| Family | Pairs | a (0 edges) | b (10 / 20) | c (10 / 20) | h (0) | f |
|---|---|---|---|---|---|---|
| F4 | same number: PC0/PB0, PC2/PB2, PC8/PB8, PC13/PB13 | **10 / 20 ghosts** | 10 / 20 | **0 / 0 lost** | 0 | as b, c, h |
| F4 | d, other number in one group: PC6/PB7, PC11/PB12 | 0 | 10 / 20 | 10 / 20 | 0 | same |
| F4 | control PC2/PB3; e, same port PC2/PC3 | 0 | 10 / 20 | 10 / 20 | 0 | same |
| F7 | all eight of the pairs above | 0 | 10 / 20 | 10 / 20 | 0 | same |
| nRF, GPIOTE IN (Zephyr default) | P0.02/P1.02, P1.04/P0.04, P0.11/P1.11, control P0.02/P1.03, same port P0.02/P0.03 | 0 | 10 / 20 | 10 / 20 | 0 | same |
| nRF, PORT/SENSE (`sense-edge-mask`) | the same five | 0 | **0 / 0** | **0 / 0** | 0 | 0 |

- Group lines (EXTI9_5, EXTI15_10) add **no** second way to collide: only equal numbers do.
- On F4 the port of the output does not matter, and by the same wiring neither does what drives it:
  an external input on pin n of another port joins the OR (from the file; only outputs and one input
  per line were measured).
- h: while another pin holds line n high, the output makes no ghost, and the input's edges are lost.
- **Second finding, nRF:** with `sense-edge-mask` set (PORT events) **no GPIO interrupt arrives at
  all**, with `gpio_pin_interrupt_configure` returning 0.

## The sixteen scenarios

Trees at the refs of `results/registry-sources.yaml` (candidate where there is one). Searched in
reference and starter: `gpio_pin_interrupt_configure`, callbacks, `*-gpios`, EXTI/SYSCFG names and
addresses, GPIOTE, `CONFIG_INPUT`, `OnGPIO`/`Button`/`Press`, models wired `-> gpioPortX`. This is a
reading of the sources; no scenario image was run or built for it.

"Int. inputs" are GPIO interrupt inputs of reference and starter. Models that raise NVIC lines
directly are not GPIO inputs. No reference and no starter polls a GPIO input either.

| Scenario (ref) | Family | Int. inputs | GPIO pins that matter, note | Verdict |
|---|---|---|---|---|
| AquaLine `85369830` | F4 | none | no GPIO use | clean |
| VoltChain `e9708ac4` | F4 | none | no GPIO use | clean |
| GhostTag `716c0e9e` | nRF52840 | none | no GPIO use | clean |
| HALO `a7ec8766` | F4 | none | no GPIO use | clean |
| PressGuard `9e7d4cee` | F4 | none | IO arrives over CAN | clean |
| UnderDeck `2ed2ac2c` | F4 | none | hub IRQ is `nvic@62` | clean |
| QuakeNet `437144e0` | F4 | none in a run | accel IRQ is `nvic@62`. `trusted/node` configures a PB0 interrupt; only `tools/smoke_sensor.sh` builds it, and nothing there drives PB0 | clean |
| SkyPatch `1dab6759` | F4 | none | bootloader writes GPIOA_MODER (UART) | clean |
| VanGate `8cf30923` | F4 (LabSTMCAN copy, same GPIO wiring) | none | CAN IRQs are NVIC | clean |
| YubiKey `2cd35f2d` | F4 (L4: own platform, no EXTI) | none | PA9 as UART AF | clean |
| GridSync `48c40136` | F4 | none | GridClock IRQ is NVIC | clean |
| PinVault `d42e6dcb` | nRF52840 | none | hub IRQ is NVIC | clean |
| GaraVoce `cefd4d28` | F4 | none | codec IRQ is NVIC | clean |
| CarpatSat `c05c3fd6` | F4 (LabSTMCAN copy) | none | CAN IRQs are NVIC | clean |
| TideMark `f69b08a2` | F4 | none | out PA4 (chip select) to the TM24 model. The given `main.c` says "INT on PA0/EXTI0"; the harness wires it to `nvic@62`, PA0 is never driven | clean |
| ColdGate `c619182c` | F4 (fridge, rack) + F7 (gw, scada, panel) | none | the F7 board file wires a touchscreen to PI13, unused | clean |

**Counts: clean 16, collides 0, cannot tell 0.** No check of any scenario is touched.

Outside the sixteen: UndaVerde (`undaverde/scenario` `f9c3e719`) has its inputs on PC8/PC9 against
lamps on PB0..PB7, so it is clean; PB8/PB9 must stay undriven (P6 above collides).

## Rule proposal (pin plan, for the contract)

1. STM32F4: an interrupt input's pin number is used by no other pin that firmware or a model drives, on any port.
2. nRF52840: GPIOTE IN events only; no `sense-edge-mask`. STM32F7: no restriction.
3. New F4 scenarios with GPIO interrupts may instead wire the ports through `STM32_SYSCFG` in a board copy.

**Mechanical check.** Statically, over the generated `.resc`/`.repl`: every `-> gpioPortX@n` source
and every output pin of the reference; for each input with an interrupt, fail if n occurs on a second
port. At run time: read EXTI_IMR (`0x40013C00`) at the end and fail if an enabled line n has pin n in
output mode (`GPIOx_MODER`) on any port. Neither was built or tried.

For rule 3, `run.py` `syscfg_copy()` is the edit (11 ports rewired plus one peripheral). Flown with
this probe only; no scenario was run on it.

## Reproduce

    lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work/p \
      --cpu 2 --mem 3Gi --collect /workspace/output --id <id> --out ~/lab-runs/ex01/<dir> \
      --cmd 'cd /work/p && python3 run.py'

Runs: `ex01-main` (nRF, F7), `ex01-f4` (F4, F4 cut, F7 again, console equal to `ex01-main`),
`ex01-syscfg`. **Do not use the F4 numbers of `ex01-main`:** that script did not set the SysTick to
168 MHz (the platform has 72 MHz), so firmware and script windows drifted apart.

## Not found out

- nRF52840: why PORT events never arrive; SENSE used directly by register was not probed.
- Output by a timer's PWM or a model on F4 pins was not measured (same wiring, expected the same).
