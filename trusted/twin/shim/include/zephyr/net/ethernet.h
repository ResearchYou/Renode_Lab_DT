#ifndef TWIN_ZEPHYR_ETHERNET_H
#define TWIN_ZEPHYR_ETHERNET_H

#include <zephyr/net/net_if.h>

struct net_eth_addr {
	uint8_t addr[6];
};

#endif
