/*
 * Spike node for the UART-hub bus experiments.
 *
 * One binary for every machine. The role (node id + experiment number) is a
 * single 32-bit word that the Renode script writes to CRLF_ROLE_ADDR after
 * LoadELF: bits 0-7 node id (0 = master), bits 8-15 experiment. The linker
 * keeps code well below that address (the vector table and text fit in the
 * first 32 KiB of flash), so the word is never overwritten.
 *
 * USART2 is stdout, USART3 is the shared bus at 19200 8E1. Every bus byte is
 * stamped in the USART3 interrupt and drained by the main thread, which logs
 * an RX line per byte: one line costs about a millisecond of bus time, so the
 * per-byte logging cannot keep up with 50 ms bursts on its own.
 *
 * Each experiment stops itself after a virtual-time budget and logs `STOP`
 * with its counters, so a slow node cannot pile up work beyond the Renode run.
 */

#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#define CRLF_ROLE_ADDR 0x080FC000u
#define ROLE_NODE_MASK 0xFFu
#define ROLE_EXP_SHIFT 8

#define BUS_BAUD 19200u
#define BUS_BYTE_US 573u  /* 11 bits at 19200 baud */

#define RX_RING_LEN 4096u
#define RX_BATCH 96u

#define MASTER_ID 0u
#define REPLY_TARGET_ID 1u
#define COLLISION_TARGET_ID 1u
#define BURST_LEN 8u
#define GAP_LEN 4u
#define REPLY_LEN 4u
#define POLL_LEN 5u
#define COLLISION_LEN 4u
#define COLLISION_START_US 100000u

#define EXP_BURST 1u
#define EXP_GAPS 2u
#define EXP_REPLY 3u
#define EXP_COLLISION 4u

#define SCHED_PERIOD_US 50000u
#define SECONDS(us) ((uint64_t)(us) * 1000u * 1000u)
#define DEADLINE_BURST_SEC 10u
#define DEADLINE_REPLY_SEC 5u
#define DEADLINE_COLLISION_SEC 3u
#define TAIL_SEC 2u

static const uint8_t burst_bytes[BURST_LEN] = {0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7};
static const uint8_t poll_ids[POLL_LEN] = {0x01, 0x02, 0x03, 0x04, 0x05};
static const uint32_t gap_us[GAP_LEN - 1] = {100u, 500u, 2000u};

static const struct device *const bus_uart = DEVICE_DT_GET(DT_NODELABEL(usart3));

static uint8_t node_id;
static uint8_t experiment;
static uint32_t rx_ring[RX_RING_LEN];
static uint32_t rx_head;
static uint32_t rx_tail;
static uint32_t rx_count;
static uint32_t tx_count;
static uint32_t last_rx_us;

static uint64_t stats_due = SECONDS(1);
static uint64_t stop_us;    /* 0 = run until stopped; else the self-stop deadline */
static uint64_t stats_us;   /* time spent logging STATS */
static uint64_t logged_at_us;
static uint64_t start_marker;
static uint32_t late_seen;  /* scheduled slots that were served late */

static uint64_t now_us(void)
{
	return k_cyc_to_us_floor64(k_cycle_get_64());
}

static void logf_(const char *fmt, ...)
{
	va_list args;

	va_start(args, fmt);
	vprintk(fmt, args);
	va_end(args);
}

/* Pushes a stamped byte from the USART3 interrupt; the newest bytes survive. */
static void bus_isr(const struct device *dev, void *user_data)
{
	ARG_UNUSED(user_data);

	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		uint8_t byte;
		uint32_t next;

		if (uart_fifo_read(dev, &byte, 1) != 1) {
			return;
		}
		next = (rx_head + 1u) % RX_RING_LEN;
		if (next == rx_tail) {
			rx_tail = (rx_tail + 1u) % RX_RING_LEN;
		}
		rx_ring[rx_head] = ((uint32_t)now_us() << 8) | byte;
		rx_head = next;
	}
}

static void drain_pending(void)
{
	uint32_t drained;
	uint64_t before = now_us();

	stats_us += before - logged_at_us;  /* whatever was not counted yet, e.g. a STATS line */
	logged_at_us = before;
	for (drained = 0; rx_tail != rx_head && drained < RX_BATCH; drained++) {
		uint32_t entry = rx_ring[rx_tail];

		rx_tail = (rx_tail + 1u) % RX_RING_LEN;
		last_rx_us = (uint32_t)(entry >> 8);
		rx_count++;
		logf_("N%u t=%u RX b=%02x\n", node_id, last_rx_us, entry & 0xFFu);
	}
}

/* Leaves the schedule at the self-stop deadline and says why. */
static void check_stop(void)
{
	uint64_t now = now_us();

	if (now < stop_us) {
		return;
	}
	uint64_t before = now_us();

	stop_us = 0;
	drain_pending();
	logf_("N%u t=%llu STOP rx=%u tx=%u log_us=%llu late=%u\n", node_id, now, rx_count, tx_count,
	      stats_us + (now - before), late_seen);
	stats_due = now + SECONDS(2);
	logged_at_us = now_us();
}

/* Stamps a send, writes the byte and returns its stamp; the caller logs it after
 * the UART write so a transmission stays free of log time. */
static uint64_t bus_tx(uint8_t byte)
{
	uint64_t started = now_us();

	stats_us += started - logged_at_us;
	uart_poll_out(bus_uart, byte);
	tx_count++;
	return started;
}

static void log_tx(uint8_t byte, uint64_t started)
{
	logf_("N%u t=%llu TX b=%02x\n", node_id, started, byte);
	stats_us += now_us() - logged_at_us;
	logged_at_us = now_us();
}

/* Waits until the next 50 ms slot, then drains what arrived meanwhile.

 * STATS is logged before the sleep so the log itself does not use up the slot.
 */
static void next_round(uint64_t due)
{
	int64_t wait_us = (int64_t)due - (int64_t)now_us();

	if (wait_us < -1000) {
		late_seen++;
		logf_("N%u t=%llu LATE due=%llu now=%llu\n", node_id, due, now_us(), late_seen);
	}

	/* Whatever runs after the wait runs after the round's work too, so the checks
	 * come first and the round's own action must not log. */
	if (now_us() >= stats_due) {
		uint64_t before = now_us();

		logf_("N%u NOW rel=%llu\n", node_id, now_us() - start_marker);
		logf_("N%u NOW rel=%llu\n", node_id, now_us() - start_marker);
		stats_due += SECONDS(1);
		logf_("N%u t=%llu STATS rx=%u tx=%u log_us=%llu late=%u\n", node_id, now_us(), rx_count, tx_count,
		      stats_us, late_seen);
		stats_us += now_us() - before;
	}
	check_stop();
	if (stop_us == 0) {
		return;
	}
	if (wait_us > 0) {
		k_sleep(K_TIMEOUT_ABS_US(due));
	}
	logged_at_us = now_us();
	drain_pending();
}

/* The schedule: one round every 50 ms until the self-stop, with the experiment's action. */
static void run_schedule(void)
{
	uint64_t next = now_us();
	uint8_t reply[REPLY_LEN] = {(uint8_t)(0xB0 | node_id), 0x11, 0x22, 0x33};
	uint8_t payload[BURST_LEN];
	uint32_t polls = 0;

	if (experiment == EXP_COLLISION) {
		next += COLLISION_START_US;
	}
	while (stop_us != 0) {
		uint64_t stamps[BURST_LEN];
		uint32_t count = 0;

		next_round(next);
		next += SCHED_PERIOD_US;
		switch (experiment) {
		case EXP_BURST:
			if (node_id == MASTER_ID) {
				for (uint32_t i = 0; i < BURST_LEN; i++) {
					payload[count] = burst_bytes[i];
					stamps[count] = bus_tx(burst_bytes[i]);
					count++;
				}
			}
			break;
		case EXP_GAPS:
			if (node_id == MASTER_ID) {
				for (uint32_t i = 0; i < GAP_LEN; i++) {
					payload[count] = 0x90 + i;
					stamps[count] = bus_tx(0x90 + i);
					count++;
					if (i < GAP_LEN - 1) {
						k_busy_wait(gap_us[i]);
					}
				}
			}
			break;
		case EXP_REPLY:
			if (node_id == MASTER_ID) {
				payload[count] = poll_ids[polls % POLL_LEN];
				stamps[count] = bus_tx(poll_ids[polls % POLL_LEN]);
				count++;
				polls++;
			} else if (node_id == REPLY_TARGET_ID) {
				for (uint32_t i = 0; i < REPLY_LEN; i++) {
					payload[count] = reply[i];
					stamps[count] = bus_tx(reply[i]);
					count++;
				}
			}
			break;
		default:  /* EXP_COLLISION: both participants send on the same slot */
			if (node_id == MASTER_ID) {
				for (uint32_t i = 0; i < COLLISION_LEN; i++) {
					payload[count] = 0xA0 + i;
					stamps[count] = bus_tx(0xA0 + i);
					count++;
				}
			} else if (node_id == COLLISION_TARGET_ID) {
				for (uint32_t i = 0; i < COLLISION_LEN; i++) {
					payload[count] = 0xB1;
					stamps[count] = bus_tx(0xB1);
					count++;
				}
			}
			break;
		}
		for (uint32_t i = 0; i < count; i++) {
			log_tx(payload[i], stamps[i]);
		}
	}
}

int main(void)
{
	uint32_t role = *(volatile const uint32_t *)CRLF_ROLE_ADDR;
	uint64_t start_us;

	node_id = (uint8_t)(role & ROLE_NODE_MASK);
	experiment = (uint8_t)((role >> ROLE_EXP_SHIFT) & ROLE_NODE_MASK);

	if (!device_is_ready(bus_uart)) {
		logf_("N%u t=%llu ERROR usart3 not ready\n", node_id, now_us());
		while (true) {
			k_sleep(K_SECONDS(TAIL_SEC));
		}
	}
	uart_irq_callback_user_data_set(bus_uart, bus_isr, NULL);
	uart_irq_rx_enable(bus_uart);
	logf_("N%u t=%llu BOOT role=n%u exp=%u\n", node_id, now_us(), node_id, experiment);
	start_us = now_us();
	start_marker = start_us;
	logged_at_us = start_us;

	switch (experiment) {
	case EXP_BURST:
	case EXP_GAPS:
		stop_us = start_us + SECONDS(DEADLINE_BURST_SEC);
		break;
	case EXP_REPLY:
		stop_us = start_us + SECONDS(DEADLINE_REPLY_SEC);
		break;
	case EXP_COLLISION:
		stop_us = start_us + SECONDS(DEADLINE_COLLISION_SEC);
		break;
	default:
		logf_("N%u t=%llu ERROR unknown experiment %u\n", node_id, now_us(), experiment);
		stop_us = start_us + SECONDS(DEADLINE_REPLY_SEC);
		break;
	}
	run_schedule();

	/* The clock has run out: log what was still pending, then keep the node quiet. */
	uart_irq_rx_disable(bus_uart);
	drain_pending();
	while (true) {
		k_sleep(K_SECONDS(TAIL_SEC));
	}
}
