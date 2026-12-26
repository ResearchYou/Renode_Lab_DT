#ifndef TWIN_ZEPHYR_NET_MGMT_H
#define TWIN_ZEPHYR_NET_MGMT_H

#include <stddef.h>
#include <stdint.h>

#include <zephyr/net/net_if.h>

int z_net_mgmt(uint32_t request, struct net_if *iface, void *data, size_t len);
#define net_mgmt(request, iface, data, len) z_net_mgmt((request), (iface), (data), (len))

#endif
