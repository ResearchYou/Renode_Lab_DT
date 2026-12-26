/* The RS-485 bus: a byte one machine sends is heard by every other machine on the bus.  Below it,
 * the UART calls of the trusted devices (and of a gateway that drives the UART itself) and the
 * rs485_ calls of given/include/gw_bus.h.
 */
#include <stdlib.h>

#include <zephyr/drivers/uart.h>

#include "gw_bus.h"
#include "twin_core.h"

#define FIFO 64
#define RS485_QUEUE 512 /* as given/src/rs485.c */

const struct device z_dev_usart3 = {"usart3"}, z_dev_usart6 = {"usart6"};

static struct port {
	uart_irq_callback_user_data_t cb;
	void *user;
	const struct device *dev;
	bool enabled;
	uint8_t fifo[FIFO];
	unsigned int head, used;
	struct {
		uint32_t t_us;
		uint8_t c;
	} queue[RS485_QUEUE];
	unsigned int qhead, qused;
} ports[TWIN_NODES];
static uint64_t line_free; /* end of the last character on the line */

struct wire {
	int to;
	uint8_t c;
};

static void interrupt(void *arg)
{
	struct port *p = arg;

	p->cb(p->dev, p->user);
}

static void arrive(void *arg)
{
	struct wire *w = arg;
	struct port *p = &ports[w->to];

	if (w->to == 0 && p->qused < RS485_QUEUE) {
		unsigned int i = (p->qhead + p->qused++) % RS485_QUEUE;

		p->queue[i].t_us = (uint32_t)twin_now;
		p->queue[i].c = w->c;
		twin_wake(p->queue);
	}
	if (p->cb != NULL && p->enabled) {
		if (p->used < FIFO) {
			p->fifo[(p->head + p->used++) % FIFO] = w->c;
		}
		twin_isr(w->to, interrupt, p);
	}
	free(w);
}

void uart_poll_out(const struct device *dev, unsigned char c)
{
	int from = twin_cur_node();
	uint64_t sent = twin_now;

	(void)dev;
	if (CAL_BUS_CHAR_US > 0) {
		sent = (line_free > twin_now ? line_free : twin_now) + CAL_BUS_CHAR_US;
		line_free = sent;
	}
	for (int to = 0; to < twin_nodes(); to++) {
		struct wire *w;
		uint64_t at;

		if (to == from || !twin_node(to)->on_bus) {
			continue;
		}
		w = malloc(sizeof(*w));
		if (w == NULL) {
			twin_die("out of memory");
		}
		*w = (struct wire){to, c};
		/* see twin_cal.h: the order in which the bus sees the machines */
		at = twin_node(to)->bus_rank > twin_node(from)->bus_rank
			     ? sent + CAL_BUS_AT_ONCE_US
			     : (sent / CAL_QUANTUM_US + CAL_BUS_LATE_QUANTA) * CAL_QUANTUM_US +
				       CAL_BUS_LATE_US;
		twin_event(at, arrive, w);
	}
	if (sent > twin_now) {
		(void)twin_block(NULL, sent);
	}
}

int uart_irq_callback_user_data_set(const struct device *dev, uart_irq_callback_user_data_t cb,
				    void *user)
{
	struct port *p = &ports[twin_cur_node()];

	p->dev = dev;
	p->cb = cb;
	p->user = user;
	return 0;
}

void uart_irq_rx_enable(const struct device *dev)
{
	(void)dev;
	ports[twin_cur_node()].enabled = true;
}

void uart_irq_rx_disable(const struct device *dev)
{
	(void)dev;
	ports[twin_cur_node()].enabled = false;
}

int uart_irq_update(const struct device *dev)
{
	(void)dev;
	return 1;
}

int uart_irq_rx_ready(const struct device *dev)
{
	(void)dev;
	return ports[twin_cur_node()].used > 0;
}

int uart_irq_tx_complete(const struct device *dev)
{
	(void)dev;
	return 1;
}

int uart_fifo_read(const struct device *dev, uint8_t *data, const int size)
{
	struct port *p = &ports[twin_cur_node()];
	int n = 0;

	(void)dev;
	while (n < size && p->used > 0) {
		data[n++] = p->fifo[p->head];
		p->head = (p->head + 1) % FIFO;
		p->used--;
	}
	return n;
}

void rs485_send(const uint8_t *frame, size_t len)
{
	for (size_t i = 0; i < len; i++) {
		uart_poll_out(&z_dev_usart6, frame[i]);
	}
}

bool rs485_get(uint8_t *byte, uint32_t *t_us, k_timeout_t wait)
{
	struct port *p = &ports[twin_cur_node()];
	uint64_t deadline = twin_deadline(wait);

	while (p->qused == 0) {
		if (!twin_block(p->queue, deadline) && p->qused == 0) {
			return false;
		}
	}
	*byte = p->queue[p->qhead].c;
	*t_us = p->queue[p->qhead].t_us;
	p->qhead = (p->qhead + 1) % RS485_QUEUE;
	p->qused--;
	return true;
}

void rs485_flush(void)
{
	ports[twin_cur_node()].qused = 0;
}
