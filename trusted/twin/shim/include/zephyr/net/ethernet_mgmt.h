/* What the trusted client needs to set its MAC address. */
#ifndef TWIN_ZEPHYR_ETHERNET_MGMT_H
#define TWIN_ZEPHYR_ETHERNET_MGMT_H

#include <zephyr/net/ethernet.h>
#include <zephyr/net/net_mgmt.h>

struct ethernet_req_params {
	struct net_eth_addr mac_address;
};

#define NET_REQUEST_ETHERNET_SET_MAC_ADDRESS 1

#endif
