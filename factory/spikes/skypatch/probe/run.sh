cd /opt/zephyrproject/zephyr && west -q build -p always -b stm32f4_disco -d /tmp/b /work/app > /tmp/b.log 2>&1; echo build_rc=$?; grep -E 'error|Error' /tmp/b.log | head -12; tail -3 /tmp/b.log
grep -E '^CONFIG_(MBEDTLS|PSA_WANT_ALG_ECDSA|PSA_CRYPTO|MBEDTLS_PSA)' /tmp/b/zephyr/.config | head -12
python3 -c 'import cryptography, construct; print("py ok", cryptography.__version__)'
[ -f /tmp/b/zephyr/zephyr.elf ] && { printf 'mach create\nmachine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl\nsysbus.nvic Frequency 168000000\nsysbus LoadELF @/tmp/b/zephyr/zephyr.elf\nsysbus.usart2 CreateFileBackend @/tmp/u.log true\nemulation RunFor "3"\nquit\n' > /tmp/r.resc; timeout 300 renode --disable-xwt --console /tmp/r.resc > /tmp/r.out 2>&1; cat /tmp/u.log; }
