#include "frames.h"

#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>

#include "roles.h"
#include "log.h"

/* Every receiving line has a ring, an assembler and counters of its own; a byte
 * of one line never lands in a frame of the other. 16 KiB each cover a 1 ms
 * drain many times over, and both fit the static RAM. */
#define LINE_RING (16u * 1024u)

struct line {
	const struct device *dev;
	uint8_t ring[LINE_RING];
	uint32_t head;
	uint32_t tail;
	uint64_t first_us; /* arrival of the sync byte of the frame being assembled */
	bool active;
	uint32_t pos;
	uint8_t need;
	uint8_t frame[PG_MAX_FRAME];
	uint32_t bytes;
	uint32_t frames_ok;
	uint32_t frames_bad;
	uint32_t overflows;
	uint32_t calls;
};

/* Index 0 is the role's own line, index 1 the network node's second one; the
 * others are unused. */
#define LINES 2u
static struct line lines[LINES];
static uint8_t line_count;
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

/* The ISR of one line. An unread byte stays in the driver's FIFO until the
 * callback runs again, so losing it here costs one byte, not the line. */
static void line_isr(const struct device *dev, void *user_data)
{
	struct line *line = user_data;
	uint8_t byte;

	line->calls++;
	while (uart_irq_update(dev) && uart_irq_rx_ready(dev)) {
		if (uart_fifo_read(dev, &byte, 1) != 1) {
			return;
		}
		line->bytes++;
		if (byte == PG_SYNC) {
			/* stamped here: a frame written in one go is otherwise over
			 * before the work thread looks */
			line->first_us = now_us();
		}
		/* the driver's FIFO is 32 bytes; the ring must not grow while the
		 * index pair is read */
		unsigned int key = irq_lock();
		uint32_t next = (line->head + 1u) % LINE_RING;

		if (next == line->tail) {
			/* full: the oldest byte goes and its assembler gives up on
			 * the frame it was in */
			line->tail = (line->tail + 1u) % LINE_RING;
			line->overflows++;
			line->active = false;
		}
		line->ring[line->head] = byte;
		line->head = next;
		irq_unlock(key);
	}
}

/* The counters of every line, once a second: where frames are lost. */
void frames_stats_log(void)
{
	for (uint8_t index = 0; index < line_count; index++) {
		logf_("RXSTAT line=%u bytes=%u ok=%u bad=%u ovf=%u calls=%u", index, lines[index].bytes,
		      lines[index].frames_ok, lines[index].frames_bad, lines[index].overflows, lines[index].calls);
	}
}

/* A whole frame goes out at once; the receiver reads its FIFO while the frame
 * is held together. */
static void tx_line(uint8_t side)
{
	struct tx_queue *queue = side == TX_OTHER ? &tx_plant : &tx_cell;
	const struct device *uart = side == TX_OTHER ? lines[1].dev : lines[0].dev;

	for (uint8_t i = 0; i < queue->len[queue->tail]; i++) {
		uart_poll_out(uart, queue->frames[queue->tail][i]);
	}
	queue->tail = (queue->tail + 1u) % TX_FRAMES;
}

void frames_write(const char *data, size_t len)
{
	for (size_t i = 0; i < len; i++) {
		uart_poll_out(lines[0].dev, (uint8_t)data[i]);
	}
}

/* Only the transport CRC and the length are checked here: the PDU CRC depends on
 * the connection, which is the role's business (main.c: on_frame). */
static void deliver(struct frame *frame)
{
	enum frame_rx_kind kind = pg_transport_ok(frame->bytes, frame->len) ? FRAME_OK : FRAME_BAD_TRANSPORT;

	if (kind == FRAME_OK) {
		lines[frame->line].frames_ok++;
	} else {
		lines[frame->line].frames_bad++;
	}
	handler(frame, kind);
}

/* Moves one byte through the line's own assembler. A frame is taken off on the
 * sync byte alone and ends after its length byte says how long it is. */
static void assemble(struct line *line, uint8_t index, uint8_t byte)
{
	if (!line->active) {
		if (byte != PG_SYNC) {
			return;
		}
		line->active = true;
		line->pos = 0;
		line->need = 0;
	} else if (line->pos == 1u && byte == PG_SYNC) {
		return; /* a repeated sync, keep the frame start */
	}
	if (line->pos >= PG_MAX_FRAME) {
		line->active = false;
		return;
	}
	line->frame[line->pos++] = byte;
	if (line->pos == 5u) {
		line->need = byte;
		if (line->need > PG_MAX_PAYLOAD) {
			line->active = false;
			return;
		}
	}
	if (line->pos >= 5u && line->pos == (uint32_t)PG_OVERHEAD + line->need) {
		struct frame frame = {
			.len = line->pos,
			.src = line->frame[2],
			.type = line->frame[3],
			.plen = line->need,
			.line = index,
			.first_us = line->first_us,
			.last_us = now_us(),
		};

		line->active = false;
		memcpy(frame.bytes, line->frame, line->pos);
		deliver(&frame);
	}
}

void frames_drain(void)
{
	for (uint8_t index = 0; index < line_count; index++) {
		struct line *line = &lines[index];

		while (line->tail != line->head) {
			unsigned int key = irq_lock();
			uint8_t byte = line->ring[line->tail];

			line->tail = (line->tail + 1u) % LINE_RING;
			irq_unlock(key);
			assemble(line, index, byte);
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

/* True while a frame is cut short mid-way on any line: a run must not end
 * between the bytes of one frame. Queued bytes are not tested, they can only
 * be a partial frame whose rest never came. */
bool frames_pending(void)
{
	for (uint8_t index = 0; index < line_count; index++) {
		if (lines[index].active) {
			return true;
		}
	}
	return false;
}

uint8_t frames_init(uint8_t role)
{
	const struct device *uart = role == ROLE_PLANT || role == ROLE_HMI ? DEVICE_DT_GET(DT_NODELABEL(usart1)) :
				    DEVICE_DT_GET(DT_NODELABEL(usart3));

	if (!device_is_ready(uart)) {
		return PG_NO_ROLE;
	}
	lines[0].dev = uart;
	line_count = 1u;
	/* Only the role's own ports are enabled; a byte sent into a UART without
	 * a backend would otherwise pile up as a receive error. The network node
	 * is the only role with a second line. */
	if (role == ROLE_NETWORK) {
		lines[1].dev = DEVICE_DT_GET(DT_NODELABEL(usart1));
		if (!device_is_ready(lines[1].dev)) {
			return PG_NO_ROLE;
		}
		line_count = 2u;
	}
	for (uint8_t index = 0; index < line_count; index++) {
		if (uart_irq_callback_user_data_set(lines[index].dev, line_isr, &lines[index]) < 0) {
			return PG_NO_ROLE;
		}
		uart_irq_rx_enable(lines[index].dev);
	}
	return role;
}

void frames_set_handler(frame_cb_t cb)
{
	handler = cb;
}

uint8_t frames_lines(void)
{
	return line_count;
}