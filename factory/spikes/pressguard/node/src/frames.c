#include "frames.h"

#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "roles.h"

#define NET_RING_MAX (48u * 1024u) /* the network node buffers a held connection */

static const struct device *net_uart;
static const struct device *other_uart; /* the network node's second line */
static uint8_t ring[NET_RING_MAX];
static uint32_t ring_len;
static uint32_t head;
static uint32_t tail;

static uint8_t rx_frame[PG_MAX_FRAME];
static bool rx_cut; /* a frame was started and not finished */
static frame_cb_t handler;

#define TX_FRAMES 64u

struct tx_queue {
	uint8_t frames[TX_FRAMES][PG_MAX_FRAME];
	uint8_t len[TX_FRAMES];
	uint32_t head;
	uint32_t tail;
};

static struct tx_queue tx_cell;
static struct tx_queue tx_plant;

uint64_t now_us(void)
{
	return k_cyc_to_us_floor64(k_cycle_get_64());
}

static uint64_t first_byte_us; /* arrival of the frame's sync byte */
static void line_isr(const struct device *dev, void *user_data);

/* Pushes the byte from an ISR or the work thread; the oldest one goes when the
 * reader does not keep up. */
static void byte_in(uint8_t byte)
{
	uint32_t next;

	if (byte == PG_SYNC) {
		first_byte_us = now_us();
	}
	/* The lock covers the room check and both index moves, so the reader
	 * never sees a half-updated pair. */
	unsigned int key = irq_lock();

	next = (head + 1u) % ring_len;
	if (next == tail) {
		tail = (tail + 1u) % ring_len;
	}
	ring[head] = byte;
	head = next;
	irq_unlock(key);
}

static void line_isr(const struct device *dev, void *user_data)
{
	ARG_UNUSED(user_data);

	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		uint8_t byte;

		if (uart_fifo_read(dev, &byte, 1) != 1) {
			return;
		}
		/* Stamped here as well: a frame written in one go is otherwise over
		 * before the work thread looks. */
		byte_in(byte);
	}
	(void)uart_irq_update(dev);
}

/* Registers the ISR and enables the receive; false when the driver refuses the
 * callback. */
static bool line_open(const struct device *dev)
{
	if (uart_irq_callback_user_data_set(dev, line_isr, NULL) < 0) {
		return false;
	}
	uart_irq_rx_enable(dev);
	return true;
}

/* Reads a line the work thread owns itself. The polled lines are where uart_irq_update()
 * queues no callback, so the driver keeps the bytes until this reads them. */
static void line_poll(const struct device *dev)
{
	uint8_t byte;

	if (dev == NULL || !device_is_ready(dev)) {
		return;
	}
	while (uart_poll_in(dev, &byte) == 0) {
		byte_in(byte);
	}
}

void frames_write(const char *data, size_t len)
{
	for (size_t i = 0; i < len; i++) {
		uart_poll_out(net_uart, (uint8_t)data[i]);
	}
}

/* Only the transport CRC and the length are checked here: the PDU CRC depends on
 * the connection, which is the role's business (main.c: on_frame). */
static void deliver(struct frame *frame)
{
	handler(frame, pg_transport_ok(frame->bytes, frame->len) ? FRAME_OK : FRAME_BAD_TRANSPORT);
}

void frames_drain(void)
{
	uint32_t pos = 0;
	uint8_t need = 0;
	bool active = false;
	uint64_t first_us = 0;

	while (tail != head) {
		unsigned int key = irq_lock();
		uint8_t byte = ring[tail];

		tail = (tail + 1u) % ring_len;
		irq_unlock(key);

		if (!active) {
			if (byte != PG_SYNC) {
				continue;
			}
			active = true;
			rx_cut = true;
			first_us = first_byte_us;
			pos = 0;
			need = 0;
			rx_frame[pos++] = byte;
			continue;
		}
		if (pos == 1u && byte == PG_SYNC) {
			continue; /* a repeated sync, keep the frame start */
		}
		if (pos >= PG_MAX_FRAME) {
			active = false;
			continue;
		}
		rx_frame[pos++] = byte;
		if (pos == 5u) {
			need = byte;
			if (need > PG_MAX_PAYLOAD) {
				active = false;
				continue;
			}
		}
		if (pos >= 5u && pos == (uint32_t)PG_OVERHEAD + need) {
			struct frame frame = {
				.len = pos,
				.src = rx_frame[2],
				.type = rx_frame[3],
				.plen = need,
				.first_us = first_us,
				.last_us = now_us(),
			};

			active = false;
			rx_cut = false;
			memcpy(frame.bytes, rx_frame, pos);
			deliver(&frame);
		}
	}
}

/* Frames go to the own line; the network node moving a frame across hands it
 * to the second queue instead (main.c: tx_step). */
void frames_tx_push(const uint8_t *bytes, size_t len)
{
	uint32_t next = (tx_cell.head + 1u) % TX_FRAMES;

	if (next == tx_cell.tail || len > PG_MAX_FRAME) {
		return; /* full: the frame is lost, as on a short line */
	}
	memcpy(tx_cell.frames[tx_cell.head], bytes, len);
	tx_cell.len[tx_cell.head] = (uint8_t)len;
	tx_cell.head = next;
}

void frames_tx_push_other(const uint8_t *bytes, size_t len)
{
	uint32_t next = (tx_plant.head + 1u) % TX_FRAMES;

	if (next == tx_plant.tail || len > PG_MAX_FRAME) {
		return;
	}
	memcpy(tx_plant.frames[tx_plant.head], bytes, len);
	tx_plant.len[tx_plant.head] = (uint8_t)len;
	tx_plant.head = next;
}

/* Reads the line the work thread owns (the network's second one) into the ring, so
 * its frames take their place behind the first line's instead of waiting in the
 * 32-byte FIFO. */
void frames_drain_other(void)
{
	line_poll(other_uart);
}

/* Reads the own line as well. uart_irq_update() queues no callback on this
 * platform's USART, so its ISR never runs and the bytes must be polled for. */
void frames_drain_own(void)
{
	line_poll(net_uart);
}

/* A whole frame goes out at once; the receiver reads its FIFO while the frame
 * is held together. */
static void tx_line(uint8_t side)
{
	struct tx_queue *queue = side == TX_OTHER ? &tx_plant : &tx_cell;
	const struct device *uart = side == TX_OTHER ? other_uart : net_uart;

	for (uint8_t i = 0; i < queue->len[queue->tail]; i++) {
		uart_poll_out(uart, queue->frames[queue->tail][i]);
	}
	queue->tail = (queue->tail + 1u) % TX_FRAMES;
}

bool frames_tx_head(uint8_t side)
{
	struct tx_queue *queue = side == TX_OTHER ? &tx_plant : &tx_cell;

	return queue->tail != queue->head;
}

void frames_tx_pop(uint8_t side)
{
	tx_line(side);
}

bool frames_tx_pending_of(uint8_t side)
{
	struct tx_queue *queue = side == TX_OTHER ? &tx_plant : &tx_cell;

	return queue->tail != queue->head;
}

/* ---- held connections ------------------------------------------------- */

/* The network node holds a connection by queueing its frames here instead of
 * on the line. A release empties that connection's queue in order. */
struct frame_hold {
	uint8_t frames[FRAME_HELD][PG_MAX_FRAME];
	uint8_t len[FRAME_HELD];
	uint32_t head;
	uint32_t tail;
};

static struct frame_hold holds[4];

bool frames_hold_push(uint8_t conn, const uint8_t *bytes, size_t len)
{
	struct frame_hold *hold = &holds[conn];
	uint32_t next = (hold->head + 1u) % FRAME_HELD;

	if (next == hold->tail) {
		return false; /* full: the frame goes out now */
	}
	memcpy(hold->frames[hold->head], bytes, len);
	hold->len[hold->head] = (uint8_t)len;
	hold->head = next;
	return true;
}

/* conn is the connection's index (main.c: frame_conn), not its id. */
void frames_hold_release(uint8_t conn)
{
	struct frame_hold *hold = &holds[conn];

	while (hold->tail != hold->head) {
		if (hold->frames[hold->tail][1] == ADDR_IO) {
			frames_tx_push_other(hold->frames[hold->tail], hold->len[hold->tail]);
		} else {
			frames_tx_push(hold->frames[hold->tail], hold->len[hold->tail]);
		}
		hold->tail = (hold->tail + 1u) % FRAME_HELD;
	}
}

bool frames_tx_pending(void)
{
	return tx_cell.tail != tx_cell.head;
}

/* Reads the line the work thread owns (the network's second one) into the ring, so
 * its frames take their place behind the first line's instead of waiting in the
 * 32-byte FIFO. */
/* True while bytes are queued or a frame is cut short mid-way: a run must not
 * end between the bytes of one frame. Both lines are only read by the work thread,
 * so the ring cannot grow while this is looked at. */
bool frames_pending(void)
{
	return rx_cut || tail != head || head != (tail + ring_len - 1u) % ring_len || frames_line_due_us() == 1u;
}

uint8_t frames_init(uint8_t role, uint32_t ring_bytes)
{
	const struct device *uart = role == ROLE_PLANT || role == ROLE_HMI ? DEVICE_DT_GET(DT_NODELABEL(usart1)) :
				    DEVICE_DT_GET(DT_NODELABEL(usart3));

	if (!device_is_ready(uart)) {
		return PG_NO_ROLE;
	}
	if (role == ROLE_NETWORK) {
		other_uart = DEVICE_DT_GET(DT_NODELABEL(usart1));
		if (!device_is_ready(other_uart)) {
			return PG_NO_ROLE;
		}
	}
	ring_len = ring_bytes < sizeof(ring) ? ring_bytes : sizeof(ring);
	net_uart = uart;
	/* Only the role's own port is enabled; a byte sent into a UART without a
	 * backend would otherwise pile up as a receive error. Both lines are read by
	 * polling too (frames_drain_own(), frames_drain_other()): the callback that
	 * line_open() registers does not run on this platform. */
	line_open(net_uart);
	return role;
}

void frames_set_handler(frame_cb_t cb)
{
	handler = cb;
}

uint32_t frames_line_due_us(void)
{
	return NET_LINE_IDLE_US;
}

