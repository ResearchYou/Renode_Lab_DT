#!/bin/bash
# eth02 step 1: collect the Zephyr/HAL sources that handle MAC offset 0x38 and the link state.
set -u
Z=/opt/zephyrproject/zephyr
O=/workspace/output/src
mkdir -p $O
cp $Z/drivers/ethernet/eth_stm32_hal* $O/
cp $Z/drivers/ethernet/phy/phy_fixed_link.c $Z/drivers/ethernet/phy/phy_mii.c $O/
cp $Z/drivers/ethernet/eth_sam_gmac.c $O/ 2>/dev/null
find $Z/dts/bindings -name 'ethernet-phy*.yaml' -exec cp {} $O/ \;
cp $Z/boards/st/stm32f746g_disco/stm32f746g_disco.dts $O/
cp $(find $Z/boards -name 'sam_e70_xplained*.dts*' | head -3) $O/ 2>/dev/null
find /opt/zephyrproject/modules/hal -name 'stm32f7xx_hal_eth.c' -exec cp {} $O/ \;
find /opt/zephyrproject/modules/hal -name 'stm32f7xx_hal_eth.h' -exec cp {} $O/ \;
echo "== hal_eth copies"; find /opt/zephyrproject/modules -name '*hal_eth.c' | grep -i f7
echo "== renode ethernet platforms"
grep -rn "SynopsysEthernetMAC\|CadenceGEM\|Cadence.*GEM\|Network.GEM" /opt/renode/platforms | head -30
ls /opt/renode/platforms/cpus | grep -i -E "sam|same70|e70"
echo "== renode model sources"; find /opt/renode -iname '*SynopsysEthernet*' -o -iname '*CadenceGEM*' | head
echo "== sam hal"; ls /opt/zephyrproject/modules/hal/atmel 2>/dev/null | head
ls $O
