#!/bin/bash
# Collect the Zephyr 4.4.1 / Renode source facts the probe cites (file and line).
set -u
mkdir -p /workspace/output
ZB=/opt/zephyrproject/zephyr
out=/workspace/output/zephyr-src.txt
{
  echo "== socket.h keepalive options"
  grep -n -E "ZSOCK_(SO_KEEPALIVE|TCP_KEEP(IDLE|INTVL|CNT)|SOL_SOCKET)" "$ZB/include/zephyr/net/socket.h"
  echo "== sockets_inet.c keepalive handling"
  grep -n -E "ZSOCK_SO_KEEPALIVE|ZSOCK_TCP_KEEP" "$ZB/subsys/net/lib/sockets/sockets_inet.c" | head -30
  echo "== tcp.c keepalive"
  sed -n '608,795p' "$ZB/subsys/net/ip/tcp.c" | grep -n -E "keep_|CONFIG_NET_TCP_KEEPALIVE|ENOPROTOOPT" | head -60
  sed -n '2097,2128p' "$ZB/subsys/net/ip/tcp.c"
  echo "== Kconfig.tcp keepalive + retry + windows"
  sed -n '60,200p' "$ZB/subsys/net/ip/Kconfig.tcp" | grep -n -E "config NET_TCP|default |depends" | head -80
  echo "== tcp.c windows and timeout"
  sed -n '40,70p' "$ZB/subsys/net/ip/tcp.c"
  grep -n -E "send_win_max =|send_win = net_ntohs|if \(conn->send_win > conn->send_win_max\)|tcp_retries|ETIMEDOUT" "$ZB/subsys/net/ip/tcp.c" | head -40
  sed -n '3827,3852p' "$ZB/subsys/net/ip/tcp.c"
  echo "== sockets_inet.c blocking send timeout"
  grep -n -E "NET_SOCKET_MAX_SEND_WAIT|status = -ENOBUFS|send_check_and_wait" "$ZB/subsys/net/lib/sockets/sockets_inet.c" "$ZB/subsys/net/lib/sockets/Kconfig"
  echo "== stm32 eth driver rx descriptors"
  grep -n "ETH_RXBUFNB" /opt/zephyrproject/modules/hal/stm32/stm32cube/stm32f7xx/drivers/include/stm32f7xx_hal_conf.h
  sed -n '45,58p' "$ZB/drivers/ethernet/eth_stm32_hal_common.c"
  echo "== NET_MAX_CONN/CONTEXTS defaults"
  grep -n -A5 -E "^config NET_MAX_(CONN|CONTEXTS)$" "$ZB/subsys/net/ip/Kconfig"
} > "$out" 2>&1
wc -l "$out"
