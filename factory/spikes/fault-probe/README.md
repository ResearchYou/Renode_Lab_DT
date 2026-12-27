# StackWatch fault probe (sk02), Renode 1.16.1 / Zephyr 4.4.1 on `stm32f4_disco`

Prediction: `docs/prediction.md`, commit `d05cbb426a5a7896eff115289725c458ff663d88`,
2026-12-27 01:20:15 +0200. First run `sk02-inspect` created 2026-12-27 01:20:45 +0200.

| Q | Answer | Evidence (run, file, quoted line) |
|---|---|---|
| Q1 faults raised | Only the undefined instruction reaches a fault handler: UsageFault (vector 6), both in Zephyr and in the raw VTOR handler. A null store is logged by Renode and ignored; an odd unmapped call is a Renode CPU abort that hangs `RunFor`; divide-by-zero (`DIV_0_TRP` set) and unaligned access (`UNALIGN_TRP` set) continue silently. | `sk02-main3`: `renode_q1_0.log` `[WARNING] sysbus: [cpu: 0x8000154] WriteDoubleWord to non existing peripheral at 0x0, value 0x42.`; `renode_q2_0.log` `[ERROR] cpu: CPU abort [PC=0x30000100]: Trying to execute code outside RAM or ROM at 0x30000100.`; `uart_q3_0.log` `***** USAGE FAULT *****` / `Attempt to execute undefined instruction`; `uart_q4_0.log` `FAULT_RETURNED kind=4 ret=00000000`; `uart_q5_0.log` `FAULT_RETURNED kind=5 ret=00000800` (same in `q1_1..q5_1` with `RAW_INSTALL new_vtor=20000100`). |
| Q2 what the handler reads | For UsageFault the stacked PC equals the printed label address exactly; `k_sys_fatal_error_handler` sees `CFSR=0` because Zephyr clears UFSR before calling it, while the raw handler sees `CFSR=0x00010000` (UNDEFINSTR); BFAR/MMFAR/HFSR are 0. For the other four the handler is never reached (see table). | `sk02-main3`: `uart_q3_0.log` `FATAL reason=00000024 cfsr=00000000 hfsr=00000000 mmfar=00000000 bfar=00000000 pc=08000160 lr=0800070f`; `uart_q3_1.log` `RAW vec=00000006 active=00000006 cfsr=00010000 hfsr=00000000 mmfar=00000000 bfar=00000000 pc=08000160 lr=0800070f xpsr=81000000 excret=fffffffd`; label from `SITE kind=3 null=08000154 odd=0800015c undef=08000160 ...` in `uart_q3_0.log`. Renode logs BFAR reads as unhandled: `renode_q3_0.log` `[WARNING] nvic: Unhandled read from offset 0xD38 (BusFaultAddress).` |
| Q3 stack overflow | Guard: MemManage vector 4, DACCVIOL+MSTKERR, `MMFAR=0x200008e4` (the stack guard address), Zephyr reason `0x13`. Sentinel: `K_ERR_STACK_CHK_FAIL` (reason 2), `r1/a2=0xf0f0f0f0`. Neither: silent corruption, then Renode CPU abort at PC 0x0 with the 1.5 s `RunFor` hitting the 30 s wall timeout. The MPU is modelled (MemManage is raised; `/opt/renode/tests/unit-tests/mpu.robot` runs Zephyr `mem_protect`/`protection`/`stackprot`/`userspace` tests). | `sk02-main4`: `uart_ovf_guard.log` `***** MPU FAULT *****`, `Stacking error (context area might be not valid)`, `Data Access Violation`, `MMFAR Address: 0x200008e4`; `uart_ovf_guard_raw.log` `RAW vec=00000004 active=00000004 cfsr=00010092 hfsr=00000000 mmfar=200008e4 bfar=00000000 pc=00000000 lr=00000000 xpsr=00000000`; `uart_ovf_sentinel.log` `r0/a1: 0x00000002  r1/a2: 0xf0f0f0f0` and `FATAL reason=00000002 ... pc=08001d62 lr=08001f35`; `uart_ovf_none.log` ends at `OVF depth=8 sp=0x20000b70`, `renode_ovf_none.log` `[ERROR] cpu: CPU abort [PC=0x0]: Trying to execute code outside RAM or ROM at 0x00000000.` |
| Q4 record survives | MRAM (`0x60000100`) survives the reset macro + RAM fill byte for byte; internal flash (sector 11, 0x080E0000) also survives when written with Zephyr `flash_write`. `.noinit` does not survive the fill (`a5a5a5a5`), is zeroed by `LoadELF` in the reset macro without fill, but survives a warm `cpu Reset` (RAM kept). The `.resc` python dump reads 32 bytes with no firmware help. | `sk02-main4`: `uart_q4_fill.log` `REC MRAM_BOOT valid=1 magic=53545743 kind=00000024 pc=08000160 addr=00000000 cfsr=00000000 hfsr=00000000 counter=1 crc=6282e992`, `NOINIT_BOOT a5a5a5a5 ...`; `dump_q4_fill.txt` `53545743 00000024 08000160 00000000 00000000 00000000 00000001 6282e992` (32-byte `.bin`); `uart_q4_nofill.log` `NOINIT_BOOT 00000000 ...`; `uart_q4_cpureset.log` `NOINIT_BOOT 53545743 00000024 08000160 00000000 00000000 00000000 00000001 6282e992`; `uart_q4_flash.log` `FLASH_WRITE rc=0` and `REC FLASH_BOOT valid=1 magic=53545743 ... counter=1 crc=6282e992`. |
| Q5 trusted injector | A C# `Injector` at `0x50000000` logs five draws at 2100, 204100, 406100, 608100, 810100 us; the handler's stacked PC equals the model's `target` (`ptr & ~1`) on 5 of 5, differing from the raw handed pointer by its Thumb bit 0 (1). | `sk02-main4`: `model_q5.log` `2100 INJECT draw=0 ptr=0x080001D1 target=0x080001D0 op=call` ... `810100 INJECT draw=4 ptr=0x080001D9 target=0x080001D8 op=call`; `uart_q5.log` `FATAL ... pc=080001d0 lr=0800065b` ... `pc=080001d8 lr=0800065b` (five FATAL lines, one per draw). |
| Q6 repeatability and cost | Three fault/record/reset/dump cycles in one run flew twice in one pod: UART log and all three 32-byte dumped windows are byte-identical (`cmp` identical); Renode wall 6.62 s and 6.69 s; pod wall 46.61 s, peak 721.6 MiB (756654080 bytes). | `sk02-q6cost`: `log.txt` `RENODE q6_a rc=0 wall=6.62`, `RENODE q6_b rc=0 wall=6.69`, `CMP uart_q6 identical`, `CMP dump_q6_1 identical`, `CMP dump_q6_2 identical`, `CMP dump_q6_3 identical`; `metrics.json` `"wall_seconds": 46.61`, `"memory_peak_bytes": 756654080`. |

### Q1/Q2 per fault kind (`sk02-main3`, `sk02-main4`)

True sites from `uart_q*_0.log`: null label `08000154`, odd call label `0800015c` (call target `0x30000100`), undef label `08000160`, div0 label `08000168`, unalign label `08000172`. Raw modes (`sel=1x`) install the raw handler at VTOR `0x20000100`.

| Fault | Vector entered (fatal / raw) | CFSR in fatal / raw | Fault address reg vs true address | Stacked PC vs true site |
|---|---|---|---|---|
| (a) null store `*(0)=0x42` | none / none; Renode warning, continues (`ret=00000042`) | not read / not read | BFAR read unhandled when read in Zephyr; Renode logs access at `0x0` (true `0x0`) | n/a |
| (b) call odd unmapped `0x30000101` -> target `0x30000100` | none / none; Renode CPU abort at `0x30000100`, `RunFor` hangs (`rc=124`) | not read / not read | no fault register; Renode abort PC `0x30000100` = target `0x30000100` | n/a |
| (c) undefined instruction `udf` | UsageFault 6 / UsageFault 6 | fatal `00000000` (reason `00000024`; UFSR cleared) / raw `00010000` (UNDEFINSTR) | MMFAR `0`, BFAR `0` (no address fault); true PC `08000160` | fatal `08000160` = label (off 0); raw `08000160` = label (off 0); LR `0800070f` |
| (d) divide by zero, `CCR=00010210` (`DIV_0_TRP` bit 4 set) | none / none; continues (`ret=00000000`) | not read / not read | n/a | n/a |
| (e) unaligned load `0x20000002`, `CCR=00010218` (`UNALIGN_TRP` bit 3 set) | none / none; continues (`ret=00000800`) | not read / not read | n/a | n/a |

### Differences from `docs/prediction.md`

- **Q1/Q2.** Predicted all five faults would enter configurable handlers with matching CFSR/BFAR/MMFAR. Instead only (c) enters UsageFault; (a) is Renode `WriteDoubleWord to non existing peripheral at 0x0` and execution continues; (b) is Renode `CPU abort [PC=0x30000100]` and `RunFor` hangs; (d)/(e) continue silently (no Renode fault line) even with the CCR trap bits set. For (c), `k_sys_fatal_error_handler` sees `CFSR=0` (Zephyr clears UFSR before calling), while the raw handler sees `0x00010000`; stacked PC equals the label exactly in both, and LR is the caller (`0800070f`).
- **Q3.** Guard matched the predicted MemManage DACCVIOL/MSTKERR in general, with measured CFSR `0x00010092` (also MMARVALID and bit 16) and `MMFAR=0x200008e4` (a real stack address; an earlier sparse frame gave a non-stack MMFAR `0x0800253b` in `sk02-main2`). Sentinel matched detection on context switch: `reason=00000002`, `r1/a2=0xf0f0f0f0`, no hardware fault vector. Neither produced silent corruption and ended in Renode CPU abort PC `0x0` + timeout, not a clean BusFault/HardFault.
- **Q4.** MRAM survived as predicted; `.noinit` was zeroed by `LoadELF` without fill (predicted) and preserved by warm `cpu Reset` (not predicted, because RAM is kept and no `LoadELF` runs). Flash worked only through Zephyr's `flash_erase`/`flash_write` API; a direct CR/PG register write hung (`sk02-main3` `q4_flash`: CR read back 0 after writing `0x201`, UART stopped after `FLASH_PROG pg cr=00000000`; with the API in `sk02-main4`: `FLASH_WRITE rc=0`).
- **Q5.** Predicted BFAR equality for a store through an unmapped pointer; unmapped stores do not fault in Renode, so the injector was reworked in `sk02-main3`/`main4` to hand pointers to five mapped `udf` instructions. Measured: stacked PC equals the model's logged target on 5/5 (raw pointer differs by the Thumb bit, 1). Model fired at 2100, 204100, 406100, 608100, 810100 us.
- **Q6.** Predicted byte-identical runs and ~30-60 s pod; measured identical `cmp` on UART and all 3 dumps, Renode 6.62/6.69 s, pod 46.61 s and 721.6 MiB peak (earlier multi-build pods peaked up to 1220.8 MiB in `sk02-main4`).

## What a scenario could grade

- A fault record kind/stacked PC written by `k_sys_fatal_error_handler` for an injected undefined instruction: PC `080001d0` etc. equals the trusted model's logged `target` on 5/5 (`sk02-main4`, `model_q5.log` + `uart_q5.log`).
- That the handler record is durable across a reset macro + RAM fill in MappedMemory `0x60000100` and flash sector 11, byte for byte (`sk02-main4` dumps and `REC *_BOOT valid=1`).
- That `.noinit` is lost under the reset macro/fill while MRAM/flash retain the record, from the UART boot line and the trusted dump (`sk02-main4`).
- MPU stack-guard overflow as a MemManage fault with `CFSR=0x00010092`/`MMFAR=0x200008e4`, versus sentinel `reason=00000002` and silent corruption/no handler with neither (`sk02-main4`).
- Reset-to-dump determinism and record counter/CRC across three cycles: all three dumps and the UART log identical across two runs (`sk02-q6cost`).

## What it could not

- Grade a hardware fault for a null store, an unmapped call, divide-by-zero or an unaligned access on this twin: they never enter a handler (warning + continue, CPU abort/hang, or silent continue) (`sk02-main3`).
- Read `CFSR`/`BFAR` fault registers: for UsageFault `k_sys_fatal_error_handler` sees `CFSR=0` (Zephyr cleared UFSR; raw sees `0x00010000`) and Renode logs `Unhandled read from offset 0xD38 (BusFaultAddress)`, BFAR reads 0 (`sk02-main3`).
- Use a direct flash-controller PG write from the handler: CR read back 0 and execution stalled; only the Zephyr flash API wrote the record (`sk02-main3` vs `sk02-main4`).
- Detect stack overflow without guard/sentinel: no handler or clean fault, only corrupted execution ending in Renode CPU abort PC 0 (`sk02-main4`).
- Recover from a call to an odd unmapped address inside `RunFor`: Renode CPU abort leaves the run hanging until timeout (`sk02-main3`).

## Reproduce

From `factory/spikes/fault-probe` (the runner builds `app/` per mode and writes the `.resc` scripts into `/tmp` inside the pod; same monitor commands are shown in `resc/*.resc.example`):

```bash
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
export TMPDIR=$HOME/lab-scratch/sk02/tmp PYTHONDONTWRITEBYTECODE=1   # mkdir -p first
# Q1/Q2 + Q3/Q4/Q5/Q6 all in one pod (first full pass):
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware factory/spikes/fault-probe \
  --firmware-path /work/p --cpu 1 --mem 2Gi --timeout 1800 --id sk02-main3 \
  --out ~/lab-runs/sk02/main3 --collect /workspace/output --cmd 'bash /work/p/run.sh main'
# Q1/Q2 fault table only: bash /work/p/run.sh q1
# Q4 core (MRAM/noinit/flash) + Q3 overflow + Q5 injector without Q1/Q2/Q6:
#   bash /work/p/run.sh main_small   (sk02-main4)
# Q6 repeatability/cost only: bash /work/p/run.sh q6   (sk02-q6cost)
# Individual: bash /work/p/run.sh q4 | overflow | q5
# Source inspection: bash /work/p/run.sh src
```

Run ids: `sk02-inspect` (Zephyr fault.c/fatal.h/MPU sources), `sk02-main1` (first build/run pass),
`sk02-main2`/`sk02-main3`/`sk02-main4` (Q1-Q6 iterations), `sk02-src`/`sk02-src2` (Zephyr flash/sentinel sources),
`sk02-q6cost` (clean Q6 cost). Artifacts are under `~/lab-runs/sk02/<name>/output/output/`; all use
`--collect /workspace/output`.

Files: `app/` (one Zephyr app: `APP_MODE=1` faults, `2` overflow, `3` record, `4` injector),
`conf/{guard,sentinel,none}.conf` (overflow Kconfig), `Injector.cs` (Q5 model), `run.sh` (all runs and
resc generation), `docs/prediction.md`, `resc/*.resc.example` (generated monitor scripts).
The platform is the stock `platforms/boards/stm32f4_discovery-kit.repl` (MRAM is its `fsmcBank1:
Memory.MappedMemory @ sysbus 0x60000000`, flash at `0x08000000` with `MTD.STM32F4_FlashController`).