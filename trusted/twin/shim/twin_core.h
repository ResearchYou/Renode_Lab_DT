/* Inside the twin: what the shim's kernel, network and bus share, and what a driver program
 * (twin.c, the unit tests) uses to set the machines up.  A gateway never includes this.
 */
#ifndef TWIN_CORE_H
#define TWIN_CORE_H

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include <zephyr/kernel.h>

#include "twin_cal.h"

#define TWIN_NODES 8
#define TWIN_FOREVER UINT64_MAX

struct twin_node_cfg {
	const char *name;
	const char *log;        /* console of the node; NULL: none */
	uint64_t boot_us;
	int (*entry)(void);     /* its main() */
	int contexts, poll_max; /* NET_MAX_CONTEXTS, ZVFS_POLL_MAX */
	int connect_ms;         /* NET_SOCKETS_CONNECT_TIMEOUT */
	bool on_bus;
	int bus_rank;           /* its place on the bus within a quantum (twin_cal.h) */
	const uint8_t *page;    /* plan page of a trusted node */
};

/* Machines in Renode's order: the first is the gateway. */
int twin_node_add(const struct twin_node_cfg *cfg);
/* Runs until nothing is left to do or the clock passes end_us. */
void twin_run(uint64_t end_us);
void twin_capture(FILE *frames);

extern uint64_t twin_now;
const struct twin_node_cfg *twin_node(int node);
int twin_nodes(void);
int twin_cur_node(void);
const void *twin_page(void);
/* The deadline of a timeout, as the kernel rounds it to ticks; TWIN_FOREVER for K_FOREVER. */
uint64_t twin_deadline(k_timeout_t timeout);
/* Gives the processor away until twin_wake(channel) or the deadline; false: the deadline. */
bool twin_block(const void *channel, uint64_t deadline);
void twin_wake(const void *channel);
void twin_preempt(void);
void twin_event(uint64_t at, void (*fn)(void *), void *arg);
void twin_isr(int node, void (*fn)(void *), void *arg);
void twin_spin(void);
void twin_die(const char *fmt, ...) __attribute__((noreturn, format(printf, 1, 2)));
void twin_sys_init(void); /* runs the gateway's SYS_INIT functions */

#endif
