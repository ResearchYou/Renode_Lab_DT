# Spike C, part 2: a platform against the vendor's register file

**Asked.** Can a script say, without anybody's opinion, which registers a Renode platform lacks?

**Answer: yes, it worked,** in about 7 s for two chips. The numbers need the reading notes below.

Image `10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1`
(`sha256:d20bbb79af01473394f1df9700eddb7744c0a7da65700225370cdf9f9af7f288`). No image was built.

| File | Content |
|---|---|
| `svdlist.py FILE.svd` | flattens an SVD: peripheral, register, address, reset value, read-write bits |
| `SvdAudit.cs` | monitor command `emulation AuditRegisters`: reads each register, writes the read-write bits and their inverse, records what came back and what Renode logged |
| `run.py OUT` | both chips, summary per peripheral |

```bash
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . --firmware-path /work/p --cpu 4 --mem 6Gi \
  --collect /workspace/output --id rx-svd2 --out ~/lab-runs/rx/svd2 --cmd 'cd /work/p && python3 run.py /workspace/output/o'
```

## What came out (rx-svd2)

| | nRF52840 | STM32F407 |
|---|---|---|
| Peripheral instances in the SVD | 83 | 71 (core blocks left out) |
| wholly absent | 32 | 21 |
| Registers | 2331 | 1251 |
| no model at that address | 976 | 435 |
| model, but the register is undefined | 354 | 63 |
| some bits only named | 94 | 228 |
| read-write bits that do not keep a value, and no warning ("silent") | 60 | 149 |
| other reset value than the SVD | 48 | 89 |
| exception | 0 | 1 (`CRC` data register) |
| clean | 801 | 327 |

Lines from the log:

```
SAADC              69     69         0      0      0     0   0     0
PWM0               33     33         0      0      0     0   0     0
TIM3               20      0         2     15      1     5   0     2  STM32_Timer
TOTAL {'regs': 2331, 'absent': 976, 'periph': 83, 'periph_absent': 32, 'undefined': 354, 'clean': 801, 'tagged': 94, 'reset': 48, 'stuck': 60}
```

Absent on the nRF52840: SAADC, PWM0-3, QDEC, TEMP, NVMC, QSPI, USBD, NFCT, COMP, LPCOMP, AAR, CCM, SPIM3, CryptoCell.
Absent on the STM32F407: ADC1-3, DAC, SDIO, USART6, SYSCFG, WWDG, DCMI, FSMC, USB OTG.

## How to read it

- "Clean" means: the register exists, resets right and keeps its bits. It does not mean that it does anything.
- "Silent" includes correct behaviour: bits that are protected in the state after reset. The 33 RTC registers are write-protected
  after reset on the real chip as well, and 61 of the 70 in CAN2 are filter registers, which the chip reaches through CAN1.
- nRF peripherals that share an address (UART0/UARTE0, SPIM0/TWIM0, POWER/CLOCK) are counted once per name.
- The SVD is wrong in places. For the USART status register it gives reset 00C00000 where the manual has 000000C0.
- **rx-svd1 is void**: it wrote reserved bits as well and overstated the "silent" class.
- Only the state after reset, one register at a time.
