/* What happens with a frame, level 2: the best master of those that announce themselves. Given. */
#include "pmu.h"

#include <string.h>

#include "sources.h"

struct pmu_stats pmu_stats;

static struct exchange exchange;
static struct servo servo;
static struct quality quality;
static struct filter filter;
static struct masters masters;
static uint8_t own[PTP_ID_LEN], master[PTP_ID_LEN];
static bool have_master;
static uint16_t request_seq;

void pmu_init(void)
{
	gc_own_identity(own);
	gc_set_quality(GC_UNSYNC);
}

/* A new master, or stamps from before a step: what was measured so far no longer counts. */
static void start_over(void)
{
	exchange_start(&exchange, own, master);
	memset(&filter, 0, sizeof(filter));
}

static void send_request(void)
{
	uint8_t buf[PTP_REQ_LEN] = {0};
	size_t len = ptp_build_delay_req(buf, own, master, ++request_seq);

	if (len > 0u) {
		exchange_sent(&exchange, request_seq, gc_tx(buf, len));
		pmu_stats.requests++;
	}
}

static void choose_master(void)
{
	uint8_t best[PTP_ID_LEN] = {0};
	bool found = masters_best(&masters, gc_uptime_ms(), best);

	if (found && (!have_master || memcmp(best, master, sizeof(master)) != 0)) {
		memcpy(master, best, sizeof(master));
		start_over();
	} else if (!found && have_master) {
		pmu_stats.rate_ppb = servo_hold(&servo);
		gc_adjust_ppb(pmu_stats.rate_ppb);
		pmu_stats.quality = quality_lost(&quality);
		gc_set_quality(pmu_stats.quality);
	}
	have_master = found;
}

static void discipline(int64_t offset)
{
	struct servo_out out = {0};

	servo_update(&servo, offset, &out);
	if (out.step) {
		gc_step_ns(out.step_ns);
		pmu_stats.steps++;
		start_over();
	} else {
		gc_adjust_ppb(out.rate_ppb);
		pmu_stats.rate_ppb = out.rate_ppb;
	}
	pmu_stats.offset_ns = offset;
	pmu_stats.quality = quality_update(&quality, offset);
	gc_set_quality(pmu_stats.quality);
}

void pmu_wake(void)
{
	static struct gc_frame frame;
	struct sample sample;
	int64_t offset;

	choose_master();
	while (gc_rx(&frame)) {
		struct ptp_msg msg = {0};

		pmu_stats.frames++;
		if (ptp_parse(frame.data, frame.len, &msg) != 0) {
			continue;
		}
		if (msg.type == PTP_ANNOUNCE) {
			if (msg.domain == 0u) {
				masters_announce(&masters, &msg, gc_uptime_ms());
				choose_master();
			}
			continue;
		}
		if (!have_master) {
			continue;
		}
		if (exchange_rx(&exchange, &msg, frame.rx_ns)) {
			send_request();
		}
		if (exchange_sample(&exchange, &sample)) {
			pmu_stats.samples++;
			if (filter_offset(&filter, &sample, gc_cable_asymmetry_ns(), &offset)) {
				discipline(offset);
			}
		}
	}
}
