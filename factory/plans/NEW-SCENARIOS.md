# New scenarios with a finished spec

One row per spec. The roadmap keeps the idea rows; a row moves there when its build starts.

| Name | One line | State | Risks |
|---|---|---|---|
| GaraVoce ([garavoce/SPEC.md](garavoce/SPEC.md)), roadmap row 11 | Station loudspeaker cabinet: q15 FIR, precise low-frequency notches, a click-free gain and clock-loss recovery on a double buffer with an 8 ms deadline; one STM32F4 | spec, feasibility spike done (`s2-probe-1`, `s2-probe-5`) | level 1 (about 92 lines) may be too easy; file input and clock loss of the codec model not yet run |
| PinVault ([pinvault/SPEC.md](pinvault/SPEC.md)), roadmap row 16 without BLE pairing | Drugs-cabinet lock: constant-time PIN check, count before answer, lock-out that survives a battery pull, journal, tamper, atomic PIN change; one nRF52840 | spec, core of the spike done (`s2-probe-3`, `s2-probe-4b`) | erase and torn erase of the store model, duration in virtual time at 64 MIPS on the nRF52840 |
