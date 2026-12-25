#!/bin/bash
# eth02 step 1: collect the Zephyr/HAL sources that handle MAC offset 0x38 and the link state.
set -u
Z=/opt/zephyrproject/zephyr
M=/opt/zephyrproject/modules/hal
O=/workspace/output/src
mkdir -p $O
echo "== zephyr ethernet files"
find $Z/drivers/ethernet -name 'eth_stm32_hal*' -o -name 'phy_fixed_link.c' -o -name 'phy_mii.c' \
  -o -name 'eth_sam_gmac*' | tee /dev/stderr | xargs -I{} cp {} $O/
find $Z/dts/bindings -name 'ethernet-phy*.yaml' -exec cp {} $O/ \;
cp $Z/boards/st/stm32f746g_disco/stm32f746g_disco.dts $O/
find $M -name 'stm32f7xx_hal_eth.c' -exec cp {} $O/ \;
find $M -name 'stm32f7xx_hal_eth.h' -exec cp {} $O/ \;
echo "== hal_eth copies"; find $M -name '*f7xx_hal_eth*'
echo "== renode ethernet platforms"
grep -rn "SynopsysEthernetMAC\|SynopsysDWCEthernet\|CadenceGEM\|Network.*GEM" /opt/renode/platforms | head -40
ls /opt/renode/platforms/cpus /opt/renode/platforms/boards | grep -i -E "sam|same70|e70"
echo "== sam e70 boards"; find $Z/boards -maxdepth 2 -iname '*sam_e70*'
echo "== sam hal"; ls $M/atmel 2>/dev/null | head
ls $O
