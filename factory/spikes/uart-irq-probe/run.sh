set -u
cd /work/p
echo "== repl uarts"; grep -n "usart1\|usart3\|uart4" /opt/renode/platforms/cpus/stm32f4.repl | head
west build -p always -b stm32f4_disco -d /tmp/b node > /tmp/b.log 2>&1 || { tail -30 /tmp/b.log; exit 1; }
echo "== build ok"; grep -c "isr" /tmp/b/zephyr/zephyr.map >/dev/null
/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-nm /tmp/b/zephyr/zephyr.elf | grep -i "uart_stm32_isr\|__device_dts_ord" | head -8
mkdir -p /tmp/out
timeout 300 renode --disable-xwt --console -e "include @/work/p/${RESC:-probe}.resc" > /tmp/renode.log 2>&1
echo "renode rc=$?"
grep -i "warn\|error" /tmp/renode.log | sort | uniq -c | sort -rn | head -8
echo "== n0"; cat /tmp/out/n0.log; echo "== n1"; cat /tmp/out/n1.log
