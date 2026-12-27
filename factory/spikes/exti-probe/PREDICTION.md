# ex01: prediction, written before any pod

Families used by the sixteen scenarios (from the trees at the registry refs):

| Family | Board | Renode platform | Scenarios |
|---|---|---|---|
| STM32F4 | `stm32f4_disco` | `platforms/cpus/stm32f4.repl` via `boards/stm32f4_discovery-kit.repl` (VanGate, CarpatSat: the same with LabSTMCAN) | 14 (all but GhostTag, PinVault; ColdGate's rack too) |
| STM32F7 | `stm32f746g_disco` | `platforms/cpus/stm32f746.repl` (`stm32f7_discovery-bb.repl`) | ColdGate's gateway |
| nRF52840 | `nrf52840dk/nrf52840` | `platforms/cpus/nrf52840.repl` | GhostTag, PinVault |

YubiKey level 4 also has its own minimal platform (`harness/renode/level4.repl`, GPIOA is a plain
memory, no EXTI).

Read before writing this: the copy of `stm32f4.repl` in `~/lab-runs/cs01/r05/output/cs_out/lab/`
(`stm32f4-lab.repl`), the report `uv08.md`, the trees. **Not read**: `stm32f746.repl`, `nrf52840.repl`,
the board files, any peripheral source (no Renode on this machine, no pod yet).

## Pin n of port X as input, pin n of port Y as output

- **STM32F4: disturbed.** Every port is wired `[0-15] -> exti@[0-15]`: line n has nine sources,
  OR-ed, and nothing reads SYSCFG_EXTICR. The cause is the missing port selection, not the GPIO
  model: (a) each rising output edge is a ghost interrupt on a rising-edge input (falling edge
  likewise on a falling-edge input, if the input is low); (b) all input edges seen; (c) all input
  edges lost while the output is high; (d) different numbers in one group: clean (own pending bits);
  (e) clean; (f) a Renode `Button` behaves as a model's drive.
- **STM32F7: disturbed**, same counts (I expect the same wiring in `stm32f746.repl`).
- **nRF52840: clean.** GPIOTE's CONFIG register names port and pin, and I expect the model to use
  both; all cases count as driven. Least sure of this one: PORT (SENSE) events may not be modelled.

## Scenarios

**0 of 16 collide.** From a first grep of the trees: no reference has a GPIO interrupt input that
runs in a scenario (the models raise NVIC lines directly; QuakeNet's PB0 interrupt is in a smoke
app; TideMark's "PA0/EXTI0" text is wired to `nvic@62`). Expected: 16 clean, 0 cannot tell.
