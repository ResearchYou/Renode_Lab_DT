#ifndef TWIN_ZEPHYR_NET_IF_H
#define TWIN_ZEPHYR_NET_IF_H

#include <stdint.h>

#include <zephyr/net/net_ip.h>

struct net_linkaddr {
	uint8_t addr[6];
	uint8_t len;
};

struct net_if {
	struct net_linkaddr z_link;
};

enum net_addr_type { NET_ADDR_ANY, NET_ADDR_AUTOCONF, NET_ADDR_DHCP, NET_ADDR_MANUAL };

struct net_if *net_if_get_default(void);
int net_if_up(struct net_if *iface);
int net_if_down(struct net_if *iface);
struct net_linkaddr *net_if_get_link_addr(struct net_if *iface);
void *net_if_ipv4_addr_add(struct net_if *iface, struct in_addr *addr, enum net_addr_type type,
			   uint32_t lifetime);
int net_if_ipv4_set_netmask_by_addr(struct net_if *iface, const struct in_addr *addr,
				    const struct in_addr *mask);

#endif
