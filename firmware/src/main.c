/* Given: brings the interface up with 10.0.0.2/24 and runs the gateway. */
#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/socket.h>

#include "gateway.h"

int main(void)
{
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask;

	net_addr_pton(AF_INET, "10.0.0.2", &addr);
	net_addr_pton(AF_INET, "255.255.255.0", &mask);
	net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);
	gateway_run();
	return 0;
}
