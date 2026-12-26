/* The bench driver: CAN set-up, the report queue, the load switches, the segmented radio link and
 * the MRAM. Given file. */
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/kernel.h>

#include "obc_bench.h"

#define ID_EPS 0x100u
#define ID_ORBIT 0x101u
#define ID_RATE 0x110u
#define ID_SWITCH 0x200u
#define ID_CMD_HDR 0x300u
#define ID_CMD_DAT 0x301u
#define ID_TLM_HDR 0x310u
#define ID_TLM_DAT 0x311u

#define KEEPALIVE_MS 500
#define FRAME_GAP_MS 2 /* the receive FIFO of a node holds three frames */
#define LINK_BYTES 20u

#ifndef OBC_MRAM_BASE
#define OBC_MRAM_BASE 0x60000000u
#endif
#define MRAM_COPY_OFFSET(c) ((c) == MRAM_COPY_A ? 0x40u : 0x60u)

static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));

K_MSGQ_DEFINE(report_q, sizeof(struct bench_frame), 32, 4);
K_MSGQ_DEFINE(command_q, sizeof(struct bench_frame), 32, 4);

/* In the CAN interrupt: only copy into a queue. */
static void rx_cb(const struct device *dev, struct can_frame *frame, void *user_data)
{
	struct bench_frame f;

	ARG_UNUSED(dev);
	if (frame->dlc != 8u || (frame->flags & (CAN_FRAME_IDE | CAN_FRAME_RTR)) != 0) {
		return;
	}
	f.id = frame->id;
	memcpy(f.data, frame->data, 8u);
	(void)k_msgq_put((struct k_msgq *)user_data, &f, K_NO_WAIT);
}

static void start(void)
{
	/* An even number of standard filters: an unused half of a filter bank takes every frame. */
	static const struct {
		uint32_t id;
		struct k_msgq *queue;
	} filters[] = {
		{ID_EPS, &report_q},      {ID_ORBIT, &report_q},    {ID_RATE, &report_q},
		{ID_CMD_HDR, &command_q}, {ID_CMD_DAT, &command_q}, {0x7FFu, &command_q},
	};
	static bool started;

	if (started) {
		return;
	}
	started = true;
	(void)can_set_mode(can, CAN_MODE_NORMAL);
	for (size_t i = 0; i < sizeof(filters) / sizeof(filters[0]); i++) {
		const struct can_filter f = {.id = filters[i].id, .mask = CAN_STD_ID_MASK};

		(void)can_add_rx_filter(can, rx_cb, filters[i].queue, &f);
	}
	(void)can_start(can);
}

static void send_frame(uint32_t id, const uint8_t d[8])
{
	struct can_frame f = {.id = id, .dlc = 8u, .flags = 0u};

	memcpy(f.data, d, 8u);
	(void)can_send(can, &f, K_MSEC(5), NULL, NULL);
}

bool bench_can_get(struct bench_frame *f, k_timeout_t t)
{
	start();
	return k_msgq_get(&report_q, f, t) == 0;
}

void bench_switches(bool adcs, bool heater, bool payload)
{
	static uint8_t last;
	static int64_t last_ms = -KEEPALIVE_MS;
	uint8_t d[8] = {0};
	int64_t now = k_uptime_get();

	start();
	d[0] = (uint8_t)((adcs ? 1u : 0u) | (heater ? 2u : 0u) | (payload ? 4u : 0u));
	if (d[0] == last && now - last_ms < KEEPALIVE_MS) {
		return;
	}
	last = d[0];
	last_ms = now;
	send_frame(ID_SWITCH, d);
}

/* Link: a header frame (msg id, length, data frames, A5, 5A), then data frames (msg id, index,
 * 5 bytes, 5A). */
size_t link_rx(uint8_t *buf, size_t cap)
{
	static uint8_t msg[LINK_BYTES], msg_id, len, frames, mask;
	static bool active;
	struct bench_frame f;

	start();
	while (k_msgq_get(&command_q, &f, K_NO_WAIT) == 0) {
		const uint8_t *d = f.data;

		if (f.id == ID_CMD_HDR) {
			active = d[3] == 0xA5u && d[4] == 0x5Au && d[1] >= 1u && d[1] <= LINK_BYTES &&
				 d[2] >= 1u && d[2] <= 4u;
			msg_id = d[0];
			len = d[1];
			frames = d[2];
			mask = 0u;
			memset(msg, 0, sizeof(msg));
			continue;
		}
		if (!active || d[0] != msg_id || d[1] >= frames || d[7] != 0x5Au) {
			continue;
		}
		memcpy(&msg[d[1] * 5u], &d[2], 5u);
		mask |= (uint8_t)(1u << d[1]);
		if (mask == (uint8_t)((1u << frames) - 1u)) {
			active = false;
			if (len <= cap) {
				memcpy(buf, msg, len);
				return len;
			}
		}
	}
	return 0;
}

void link_tx(const uint8_t *buf, size_t len)
{
	static uint8_t msg_id;
	uint8_t d[8] = {0};
	uint8_t frames;

	start();
	if (len == 0u || len > LINK_BYTES) {
		return;
	}
	frames = (uint8_t)((len + 4u) / 5u);
	d[0] = ++msg_id;
	d[1] = (uint8_t)len;
	d[2] = frames;
	d[3] = 0xA5u;
	d[4] = 0x5Au;
	send_frame(ID_TLM_HDR, d);
	k_sleep(K_MSEC(FRAME_GAP_MS));
	for (uint8_t j = 0; j < frames; j++) {
		memset(d, 0, sizeof(d));
		d[0] = msg_id;
		d[1] = j;
		for (size_t i = 0; i < 5u && j * 5u + i < len; i++) {
			d[2u + i] = buf[j * 5u + i];
		}
		d[7] = 0x5Au;
		send_frame(ID_TLM_DAT, d);
		k_sleep(K_MSEC(FRAME_GAP_MS));
	}
}

const struct mram_config *mram_config(void)
{
	return (const struct mram_config *)(uintptr_t)OBC_MRAM_BASE;
}

void mram_write(enum mram_copy c, const struct obc_record *r)
{
	volatile uint32_t *to = (volatile uint32_t *)((uintptr_t)OBC_MRAM_BASE + MRAM_COPY_OFFSET(c));
	uint32_t words[sizeof(*r) / 4u];

	memcpy(words, r, sizeof(words));
	for (size_t i = 0; i < sizeof(words) / 4u; i++) {
		to[i] = words[i];
	}
}

void mram_read(enum mram_copy c, struct obc_record *r)
{
	volatile const uint32_t *from =
		(volatile const uint32_t *)((uintptr_t)OBC_MRAM_BASE + MRAM_COPY_OFFSET(c));
	uint32_t words[sizeof(*r) / 4u];

	for (size_t i = 0; i < sizeof(words) / 4u; i++) {
		words[i] = from[i];
	}
	memcpy(r, words, sizeof(words));
}
