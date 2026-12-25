# Modbus gateway probe (run ids `mg01-*`)

Five machines in one emulation: a forwarding gateway (`gw/`, Ethernet and `usart6`), two TCP clients
(`client/`), two RTU devices (`device/`, `stm32f4_disco`). No Modbus logic. Answers P1 to P3 of the
[spec](../SPEC.md), section 8; [PREDICTION.md](PREDICTION.md) has predictions and measurements.

From this directory:

    lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.6.0 --firmware . --firmware-path /work/p \
      --cpu 1 --mem 2Gi --timeout 2400 --id <id> --out <dir> --collect /workspace/output \
      --cmd 'bash /work/p/probe_p12.sh'

The cost runs upload `probe_run.py`, `analyze.py`, `probe_p3.sh`, `platform/` and, as `fw/`, the `gw`,
`c1`, `c2` and `dev` ELFs of `output/fw` of that run, then run `bash /work/p/probe_p3.sh 0.0001`
(or `0.0005`). `platform/` and `fixed-link.overlay` come from the eth probe (`dev/eth-spike`).
