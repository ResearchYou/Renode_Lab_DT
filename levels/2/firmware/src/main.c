/* The main loop of the on-board computer: every 50 ms it takes the unit reports and telecommands
 * that have arrived, calls the modules, requests the switches and sends telemetry. Given file. */
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "obc_modules.h"

#define LOOP_MS 50
#define HK_PERIOD_MS 1000

static struct obc_inputs in;
static struct modes modes;
static struct planner planner;
static struct fault fault;
static struct tc_state tc_state;
static uint16_t seq; /* sequence count of the next packet */
static uint32_t next_hk_ms;

static void put_be32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)(v >> 24);
	p[1] = (uint8_t)(v >> 16);
	p[2] = (uint8_t)(v >> 8);
	p[3] = (uint8_t)v;
}

static uint16_t le16(const uint8_t *p)
{
	return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}

/* The record is stored before the packet that shows its content leaves. */
static void send_packet(uint8_t service, const uint8_t *data, size_t n)
{
	uint8_t packet[TLM_MAX];
	size_t len = ccsds_build(packet, service, data, n, &seq);
	struct obc_record r = {.counter = tc_state.last_counter, .seq = seq,
			       .mode = (uint8_t)modes.mode};

	record_store(&r);
	link_tx(packet, len);
}

/* One pass through the modules with the inputs as they are now. */
static void control(uint32_t now_ms)
{
	enum obc_mode mode = modes_step(&modes, &in);
	struct fault_out off = fault_step(&fault, &in, now_ms);
	bool payload_ok = planner_payload(&planner, &in) && !off.payload_off;
	struct switches sw = modes_switches(mode, &in, payload_ok);

	bench_switches(sw.adcs && !off.adcs_off, sw.heater, sw.payload);
	in.eps_new = in.orbit_new = in.rate_new = in.leave_safe = false;
}

static bool take_report(const struct bench_frame *f)
{
	switch (f->id) {
	case 0x100:
		in.soc = f->data[0];
		in.sun = (f->data[1] & 1u) != 0;
		in.switches = (uint8_t)((f->data[1] >> 1) & 7u);
		in.payload_w10 = f->data[2];
		in.array_w10 = f->data[3];
		in.eps_new = true;
		return true;
	case 0x101:
		in.eclipse_entry_ds = le16(&f->data[0]);
		in.eclipse_exit_ds = le16(&f->data[2]);
		in.orbit_new = true;
		return true;
	case 0x110:
		in.rate_x100 = le16(&f->data[0]);
		in.rate_new = true;
		return true;
	default:
		return false;
	}
}

static void telecommand(const uint8_t *packet, size_t n, uint32_t now_ms)
{
	struct tc tc = {0};
	uint8_t ack[ACK_DATA_LEN];
	enum tc_code code;

	tc_state.mode = modes.mode;
	tc_state.soc = in.soc;
	code = tc_check(&tc_state, packet, n, &tc);
	if (code == TC_OK && tc.opcode == TC_SET_MODE) {
		in.leave_safe = true;
		control(now_ms);
	}
	put_be32(ack, tc.counter);
	ack[4] = (uint8_t)code;
	send_packet(TLM_ACK, ack, sizeof(ack));
}

void obc_init(void)
{
	const struct mram_config *config = mram_config();
	struct obc_record r;

	memcpy(tc_state.key, config->key, sizeof(tc_state.key));
	tc_state.last_counter = config->last_counter;
	seq = (uint16_t)((config->last_seq + 1u) & 0x3FFFu);
	modes.mode = MODE_DETUMBLE;
	if (record_load(&r)) {
		tc_state.last_counter = r.counter;
		seq = r.seq;
		modes.mode = (enum obc_mode)r.mode;
	}
	next_hk_ms = (uint32_t)k_uptime_get() + HK_PERIOD_MS;
}

void obc_step(uint32_t now_ms)
{
	struct bench_frame f;
	uint8_t packet[TC_LEN];
	size_t n;

	while (bench_can_get(&f, K_NO_WAIT)) {
		if (take_report(&f)) {
			control(now_ms);
		}
	}
	while ((n = link_rx(packet, sizeof(packet))) > 0) {
		telecommand(packet, n, now_ms);
	}
	control(now_ms);
	if ((int32_t)(now_ms - next_hk_ms) >= 0) {
		uint8_t hk[HK_DATA_LEN];

		hk_fill(hk, &in, modes.mode, tc_state.last_counter);
		send_packet(TLM_HK, hk, sizeof(hk));
		next_hk_ms += HK_PERIOD_MS;
	}
}

int main(void)
{
	int64_t next = k_uptime_get();

	printk("%u BOOT node=obc\n", (unsigned)next);
	obc_init();
	for (;;) {
		obc_step((uint32_t)k_uptime_get());
		next += LOOP_MS;
		k_sleep(K_TIMEOUT_ABS_MS(next));
	}
	return 0;
}
