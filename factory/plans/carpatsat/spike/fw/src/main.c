/* CarpatSat cs01 spike firmware: bus, radio and obc on one LabSTMCAN hub.
 *
 * bus   sends 0x100 (EPS_STATUS) and 0x110 (ADCS_RATE) every 100 ms
 * radio sends a 5-frame command every second and receives the OBC's 5-frame answer
 * obc   counts boots, commands and received reports in MRAM (0x60000000), answers commands
 *       with a 5-frame packet, and increments a __noinit RAM tick counter
 */
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/can.h>
#include <zephyr/sys/printk.h>
#include <string.h>

#define ROLE_ADDR 0x080FC000u
#define MRAM ((volatile uint32_t *)0x60000000u)
#define ROLE_BUS 0u
#define ROLE_RADIO 1u
#define ROLE_OBC 2u

#define ID_EPS 0x100u
#define ID_RATE 0x110u
#define ID_CMD_HDR 0x300u
#define ID_CMD_DAT 0x301u
#define ID_ANS_HDR 0x310u
#define ID_ANS_DAT 0x311u

static volatile uint32_t ram_ticks __attribute__((section(".noinit"), used));
static volatile uint32_t ram_boots __attribute__((section(".noinit"), used));

static const struct device *const can = DEVICE_DT_GET(DT_NODELABEL(can1));
static uint8_t role;

static volatile uint32_t rx_100, rx_110, rx_300, rx_301, rx_310, rx_311, rx_bad;
static volatile uint32_t tx_err, rx_other;
static volatile uint32_t last_rid = 0xFFFFFFFFu;
static volatile uint32_t last_dlc;
static volatile uint32_t last_b0, last_b1, last_b2, last_b3;

static void put_u16(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)(v & 0xffu);
	p[1] = (uint8_t)((v >> 8) & 0xffu);
}

static uint32_t get_u16(const uint8_t *p)
{
	return (uint32_t)p[0] | ((uint32_t)p[1] << 8);
}

/* On each reported answer the radio prints ANS n=<cmd> ... so the Renode line hook can cut. */
static volatile bool ans_ready;
static volatile uint32_t ans_cmd;
static volatile uint32_t ans_mask;
static volatile uint32_t ans_bad;

static volatile bool cmd_ready;
static volatile uint32_t cmd_cmd;
static volatile uint32_t cmd_mask;
static volatile uint32_t cmd_bad;

struct gap {
	uint32_t last; /* last sequence + 1; 0 = none yet */
	uint32_t missing;
	uint32_t dup;
};

static struct gap g100, g110, gcmd, gans;

static void note_gap(struct gap *g, uint32_t seq)
{
	uint32_t next = seq + 1u;

	if (g->last == 0) {
		g->last = next;
		return;
	}
	if (next > g->last + 1u) {
		g->missing += next - g->last - 1u;
	} else if (next < g->last) {
		g->dup++;
	}
	g->last = next;
}

/* MRAM last-report sequence state persists across cuts: [3]=0x100 seq+1, [4]=0x110 seq+1,
 * [5]=total missed reports. [0]=boots, [1]=commands, [2]=reports, [8]=bit-flip word. */
static void note_mram_report(uint32_t slot, uint32_t seq)
{
	uint32_t last = MRAM[slot];
	uint32_t next = seq + 1u;

	if (last != 0) {
		if (next > last) {
			MRAM[5] = MRAM[5] + (next - last - 1u);
		}
	}
	MRAM[slot] = next;
	MRAM[2] = MRAM[2] + 1u;
}

static void rx_cb(const struct device *dev, struct can_frame *f, void *user_data)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(user_data);

	const uint8_t *d = f->data;
	if ((f->flags & (CAN_FRAME_IDE | CAN_FRAME_RTR)) != 0 || f->dlc != 8) {
		rx_bad++;
		return;
	}
	if (!(d[6] == 0xA5u && d[7] == 0x5Au) && !(d[6] == 0x5Au && d[7] == 0xA5u)) {
		rx_bad++;
		return;
	}

	if (role == ROLE_BUS) {
		/* Radio commands (0x300 header, 0x301 data) and OBC answers. */
		if (f->id == ID_CMD_HDR) {
			rx_300++;
			if (d[2] != 0 || d[3] != 5 || d[4] != 0xC0u || d[5] != 0xDEu) {
				rx_bad++;
			}
		} else if (f->id == ID_CMD_DAT) {
			rx_301++;
			if (d[2] < 1 || d[2] > 4 || d[3] != 5 || d[4] != 0x01u) rx_bad++;
		} else if (f->id == ID_ANS_HDR) {
			rx_310++;
			if (d[2] != 0 || d[3] != 5 || d[4] != 0x0Bu || d[5] != 0xC0u) rx_bad++;
		} else if (f->id == ID_ANS_DAT) {
			rx_311++;
			if (d[2] < 1 || d[2] > 4 || d[3] != 5 || d[4] != 0x02u) rx_bad++;
		} else {
			rx_other++;
		}
		/* no gap accounting for bus frames: totals are checked against radio/obc */
	} else if (role == ROLE_RADIO) {
		if (f->id == ID_EPS) {
			rx_100++;
			note_gap(&g100, (uint32_t)d[0] | ((uint32_t)d[1] << 8) |
				 ((uint32_t)d[2] << 16) | ((uint32_t)d[3] << 24));
			if (d[4] != 0x10 || d[5] != 0x00) rx_bad++;
		} else if (f->id == ID_RATE) {
			rx_110++;
			note_gap(&g110, (uint32_t)d[0] | ((uint32_t)d[1] << 8) |
				 ((uint32_t)d[2] << 16) | ((uint32_t)d[3] << 24));
			if (d[4] != 0x00 || d[5] != 0x11) rx_bad++;
		} else if (f->id == ID_ANS_HDR) {
			rx_310++;
			uint32_t c = get_u16(d);
			if (d[2] != 0 || d[3] != 5 || d[4] != 0x0Bu || d[5] != 0xC0u) {
				ans_bad++;
			} else if (c != ans_cmd) {
				ans_cmd = c;
				ans_mask = 1u;
			} else {
				ans_mask |= 1u;
			}
		} else if (f->id == ID_ANS_DAT) {
			rx_311++;
			uint32_t c = get_u16(d);
			uint32_t idx = d[2];
			if (idx < 1 || idx > 4 || d[3] != 5 || d[4] != 0x02u || c != ans_cmd) {
				ans_bad++;
			} else if (ans_mask & (1u << idx)) {
				ans_bad++;
			} else {
				ans_mask |= 1u << idx;
			}
		} else {
			rx_other++;
		}
		if (ans_mask == 0x1Fu) {
			ans_mask = 0;
			ans_ready = true;
			ans_cmd = ans_cmd; /* cmd stays for the main loop */
		}
	} else { /* OBC */
		if (f->id == ID_EPS) {
			rx_100++;
			uint32_t seq = (uint32_t)d[0] | ((uint32_t)d[1] << 8) |
				       ((uint32_t)d[2] << 16) | ((uint32_t)d[3] << 24);
			note_mram_report(3, seq);
			if (d[4] != 0x10 || d[5] != 0x00) rx_bad++;
		} else if (f->id == ID_RATE) {
			rx_110++;
			uint32_t seq = (uint32_t)d[0] | ((uint32_t)d[1] << 8) |
				       ((uint32_t)d[2] << 16) | ((uint32_t)d[3] << 24);
			note_mram_report(4, seq);
			if (d[4] != 0x00 || d[5] != 0x11) rx_bad++;
		} else if (f->id == ID_CMD_HDR) {
			rx_300++;
			uint32_t c = get_u16(d);
			if (d[2] != 0 || d[3] != 5 || d[4] != 0xC0u || d[5] != 0xDEu) {
				cmd_bad++;
			} else {
				cmd_cmd = c;
				cmd_mask = 1u;
			}
		} else if (f->id == ID_CMD_DAT) {
			rx_301++;
			uint32_t c = get_u16(d);
			uint32_t idx = d[2];
			if (idx < 1 || idx > 4 || d[3] != 5 || d[4] != 0x01u) {
				cmd_bad++;
			} else if (cmd_mask != 0 && c == cmd_cmd && !(cmd_mask & (1u << idx))) {
				cmd_mask |= 1u << idx;
			} else if (cmd_mask == 0 || c != cmd_cmd) {
				cmd_bad++;
			}
		} else {
			rx_other++;
		}
		if (cmd_mask == 0x1Fu) {
			cmd_mask = 0;
			cmd_ready = true;
		}
	}
	last_rid = f->id;
	last_dlc = f->dlc;
	last_b0 = d[0]; last_b1 = d[1]; last_b2 = d[2]; last_b3 = d[3];
}

static uint32_t setup_can(const struct can_filter *filters, size_t n)
{
	uint32_t bad = 0;

	if (!device_is_ready(can)) {
		printk("CANNOT device not ready\n");
		return 1;
	}
	if (can_set_mode(can, CAN_MODE_NORMAL) != 0) bad++;
	for (size_t i = 0; i < n; i++) {
		if (can_add_rx_filter(can, rx_cb, NULL, &filters[i]) < 0) bad++;
	}
	if (can_start(can) != 0) bad++;
	return bad;
}

static int send_frame(uint32_t id, const uint8_t data[8])
{
	struct can_frame f;

	memset(&f, 0, sizeof(f));
	f.id = id;
	f.flags = 0;
	f.dlc = 8;
	memcpy(f.data, data, 8);
	return can_send(can, &f, K_MSEC(50), NULL, NULL);
}

static uint32_t send_report(uint32_t id, uint32_t seq, uint8_t kind)
{
	uint8_t d[8];

	d[0] = (uint8_t)(seq & 0xffu);
	d[1] = (uint8_t)((seq >> 8) & 0xffu);
	d[2] = (uint8_t)((seq >> 16) & 0xffu);
	d[3] = (uint8_t)((seq >> 24) & 0xffu);
	if (kind == 0) {
		d[4] = 0x10; d[5] = 0x00; d[6] = 0xA5; d[7] = 0x5A;
	} else {
		d[4] = 0x00; d[5] = 0x11; d[6] = 0xA5; d[7] = 0x5A;
	}
	return send_frame(id, d) == 0 ? 0u : 1u;
}

static uint32_t send_5(uint32_t hdr_id, uint32_t dat_id, uint32_t cmd, bool answer)
{
	uint8_t d[8];
	uint32_t err = 0;

	memset(d, 0, sizeof(d));
	put_u16(d, cmd);
	d[2] = 0;
	d[3] = 5;
	if (answer) {
		d[4] = 0x0B; d[5] = 0xC0; d[6] = 0x5A; d[7] = 0xA5;
	} else {
		d[4] = 0xC0; d[5] = 0xDE; d[6] = 0xA5; d[7] = 0x5A;
	}
	err += send_frame(hdr_id, d) == 0 ? 0u : 1u;
	k_sleep(K_MSEC(2));
	for (uint32_t k = 1; k <= 4; k++) {
		memset(d, 0, sizeof(d));
		put_u16(d, cmd);
		d[2] = (uint8_t)k;
		d[3] = 5;
		d[4] = answer ? 0x02 : 0x01;
		d[5] = 0x00;
		d[6] = answer ? 0x5A : 0xA5;
		d[7] = answer ? 0xA5 : 0x5A;
		err += send_frame(dat_id, d) == 0 ? 0u : 1u;
		k_sleep(K_MSEC(2));
	}
	return err;
}

static void log_can_state(void)
{
	enum can_state st = CAN_STATE_ERROR_ACTIVE;
	struct can_bus_err_cnt ec = {0};

	(void)can_get_state(can, &st, &ec);
	printk(" state=%d tec=%u rec=%u", (int)st, ec.tx_err_cnt, ec.rx_err_cnt);
}

static void run_bus(void)
{
	const struct can_filter filters[] = {
		{.id = ID_CMD_HDR, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_CMD_DAT, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_ANS_HDR, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_ANS_DAT, .mask = CAN_STD_ID_MASK, .flags = 0},
	};
	uint32_t bad = setup_can(filters, ARRAY_SIZE(filters));
	uint32_t seq100 = 0, seq110 = 0, tx100 = 0, tx110 = 0;
	int64_t next = 500, next_log = 1000;

	printk("BOOT role=1 setup_bad=%u\n", bad);
	while (1) {
		k_sleep(K_TIMEOUT_ABS_MS(next));
		tx_err += send_report(ID_EPS, seq100++, 0);
		tx100++;
		tx_err += send_report(ID_RATE, seq110++, 1);
		tx110++;
		next += 100;
		if (k_uptime_get() >= next_log) {
			printk("BUS t=%u tx100=%u tx110=%u txerr=%u bad=%u rx300=%u rx301=%u "
			       "rx310=%u rx311=%u rxother=%u",
			       (unsigned)k_uptime_get(), tx100, tx110, tx_err, rx_bad,
			       rx_300, rx_301, rx_310, rx_311, rx_other);
			log_can_state();
			printk("\n");
			next_log += 1000;
		}
	}
}

static void run_radio(void)
{
	const struct can_filter filters[] = {
		{.id = ID_EPS, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_RATE, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_ANS_HDR, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_ANS_DAT, .mask = CAN_STD_ID_MASK, .flags = 0},
	};
	uint32_t bad = setup_can(filters, ARRAY_SIZE(filters));
	uint32_t cmds = 0, answers = 0, expected_ans = 0;
	int64_t next_cmd = 1000, next_log = 1000;

	printk("BOOT role=2 setup_bad=%u\n", bad);
	while (1) {
		int64_t now = k_uptime_get();

		if (now >= next_cmd) {
			cmds++;
			tx_err += send_5(ID_CMD_HDR, ID_CMD_DAT, cmds, false);
			printk("CMD n=%u t=%u\n", cmds, (unsigned)now);
			next_cmd += 1000;
		}
		if (ans_ready) {
			uint32_t c = ans_cmd;
			uint32_t at;
			int64_t rel;

			ans_ready = false;
			answers++;
			expected_ans = c;
			note_gap(&gans, c);
			at = (uint32_t)k_uptime_get();
			printk("ANS n=%u t=%u bad=%u\n", c, at, ans_bad);
			/* The Renode line hook cuts the OBC on ANS n=5/40; REL 300 ms later
			 * lets it go. Sleeping in the radio main loop does not stop its CAN ISR. */
			rel = k_uptime_get() + 300;
			k_sleep(K_TIMEOUT_ABS_MS(rel));
			if (c == 5u || c == 40u) {
				printk("REL n=%u t=%u dt=%u\n", c, (unsigned)k_uptime_get(),
				       (unsigned)k_uptime_get() - at);
			}
			now = k_uptime_get();
		}
		if (now >= next_log) {
			printk("RADIO t=%u cmds=%u ans=%u rx100=%u rx110=%u gap100=%u gap110=%u "
			       "gap_ans=%u dup100=%u dup110=%u bad=%u txerr=%u",
			       (unsigned)now, cmds, answers, rx_100, rx_110,
			       g100.missing, g110.missing, gans.missing,
			       g100.dup, g110.dup, rx_bad + ans_bad, tx_err);
			log_can_state();
			printk("\n");
			next_log += 1000;
		}
		k_sleep(K_MSEC(10));
	}
}

static void run_obc(void)
{
	const struct can_filter filters[] = {
		{.id = ID_EPS, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_RATE, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_CMD_HDR, .mask = CAN_STD_ID_MASK, .flags = 0},
		{.id = ID_CMD_DAT, .mask = CAN_STD_ID_MASK, .flags = 0},
	};
	uint32_t bad = setup_can(filters, ARRAY_SIZE(filters));
	uint32_t answers = 0;
	bool first_rep_logged = false, first_ans_logged = false;
	int64_t next_log = 1000;

	MRAM[0] = MRAM[0] + 1u;
	printk("BOOT role=3 boots=%u commands=%u reports=%u bitflip=%u missed=%u "
	       "ram_ticks=%u ram_boots=%u ram_addr=0x%08x/0x%08x setup_bad=%u\n",
	       MRAM[0], MRAM[1], MRAM[2], MRAM[8], MRAM[5],
	       ram_ticks, ram_boots,
	       (unsigned)(uintptr_t)&ram_ticks, (unsigned)(uintptr_t)&ram_boots, bad);
	ram_boots = ram_boots + 1u;

	while (1) {
		int64_t now = k_uptime_get();

		ram_ticks = ram_ticks + 1u;
		if (cmd_ready) {
			uint32_t c = cmd_cmd;

			cmd_ready = false;
			MRAM[1] = MRAM[1] + 1u;
			answers++;
			tx_err += send_5(ID_ANS_HDR, ID_ANS_DAT, c, true);
			printk("OBCANS t=%u n=%u boots=%u commands=%u reports=%u bitflip=%u "
			       "missed=%u ram_ticks=%u ram_boots=%u bad=%u\n",
			       (unsigned)now, c, MRAM[0], MRAM[1], MRAM[2], MRAM[8],
			       MRAM[5], ram_ticks, ram_boots, rx_bad + cmd_bad);
			if (!first_ans_logged) {
				first_ans_logged = true;
				printk("EVT first_answer t=%u n=%u\n", (unsigned)now, c);
			}
		}
		if (!first_rep_logged && (rx_100 + rx_110) > 0) {
			first_rep_logged = true;
			printk("EVT first_report t=%u rx100=%u rx110=%u reports=%u last100=%u last110=%u\n",
			       (unsigned)now, rx_100, rx_110, MRAM[2], MRAM[3], MRAM[4]);
		}
		if (now >= next_log) {
			printk("OBC t=%u boots=%u answers=%u commands=%u reports=%u missed=%u "
			       "bitflip=%u ram_ticks=%u ram_boots=%u rx100=%u rx110=%u "
			       "rx300=%u rx301=%u rxother=%u bad=%u txerr=%u",
			       (unsigned)now, MRAM[0], answers, MRAM[1], MRAM[2], MRAM[5],
			       MRAM[8], ram_ticks, ram_boots, rx_100, rx_110,
			       rx_300, rx_301, rx_other, rx_bad + cmd_bad, tx_err);
			log_can_state();
			printk("\n");
			next_log += 1000;
		}
		k_sleep(K_MSEC(10));
	}
}

int main(void)
{
	role = *(volatile const uint32_t *)ROLE_ADDR;
	if (role == ROLE_BUS) {
		run_bus();
	} else if (role == ROLE_RADIO) {
		run_radio();
	} else {
		run_obc();
	}
	return 0;
}