/* Given: bring the network up (10.0.0.2), then hand over to the server. */
#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/socket.h>
#include <zephyr/sys/printk.h>

#include "sg.h"

int main(void)
{
	struct net_if *iface = net_if_get_default();
	struct in_addr addr, mask = {.s4_addr = {255, 255, 255, 0}};

	if (iface == NULL) {
		printk("SG no network interface\n");
		return 0;
	}
	net_addr_pton(AF_INET, "10.0.0.2", &addr);
	(void)net_if_ipv4_addr_add(iface, &addr, NET_ADDR_MANUAL, 0);
	net_if_ipv4_set_netmask_by_addr(iface, &addr, &mask);
	printk("SG boot\n");
	if (sg_start() == 0) {
		sg_loop_or_threads();
	}
	k_sleep(K_FOREVER);
	return 0;
}
