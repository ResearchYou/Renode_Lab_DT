# Audits: three platform labs, December 2026

Three labs that real participants used had no working image in the cluster registry
(`rp2040-dual/i2c-humidity-lorawan`, `rp2040/sensor-filter-tinyml`,
`stm32-dual/spi-protocol-v1`). Each got a test image, the reference solution and two wrong
solutions, measured on the cluster; every lab got an audit note and a hint ladder.

| lab | verdict | runs (starter / solved / wrong) |
|---|---|---|
| [rp2040-dual/i2c-humidity-lorawan](rp2040-dual-i2c-humidity-lorawan.md) | ready after fixes | `a1-lorawan-starter8` / `a1-lorawan-solved9` / `a1-lorawan-wrong1`, `a1-lorawan-wrong2` |
| [rp2040/sensor-filter-tinyml](rp2040-sensor-filter-tinyml.md) | ready after fixes | `a1-tinyml-starter2` / `a1-tinyml-solved` / `a1-tinyml-wrong1`, `a1-tinyml-wrong2` |
| [stm32-dual/spi-protocol-v1](stm32-dual-spi-protocol-v1.md) | not ready | `a1b-spi-starter` (repeat `a1b-spi-starter2`) / `a1b-spi-solved3` (earlier `a1b-spi-solved`, `a1b-spi-solved2` fail) / `a1b-spi-wrong1`, `a1b-spi-wrong2` |

Verdicts in one line each:

- **lorawan, ready after fixes.** The starter and both wrong solutions pass, because the
  validator greps six substrings and the master is fed by a bridge, not by the node. Definition
  of done, validator checks and the dead LoRa logging model first.
- **tinyml, ready after fixes.** The validator and the filters work; the sample values are never
  checked, so a hard-coded UART passes. Decision lines and count matching first.
- **not ready, spi.** The shipped `main.c` is the finished solution; the image and its three
  entrypoint/LoadELF defects are fixed on `audit/spi`.

The hint ladders live in `hints/`.