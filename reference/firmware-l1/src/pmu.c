/* What happens with a frame, level 1: one master, named by a register. Given. */
#include "pmu.h"

#include "gridsync.h"

struct pmu_stats pmu_stats;

static struct exchange exchange;
static struct servo servo;
static struct quality quality;
static uint8_t own[PTP_ID_LEN], master[PTP_ID_LEN];
static uint16_t request_seq;

void pmu_init(void)
{
	gc_own_identity(own);
	gc_master_identity(master);
	exchange_start(&exchange, own, master);
	gc_set_quality(GC_UNSYNC);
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

static void discipline(int64_t offset)
{
	struct servo_out out = {0};

	servo_update(&servo, offset, &out);
	if (out.step) {
		gc_step_ns(out.step_ns);
		pmu_stats.steps++;
		exchange_start(&exchange, own, master); /* stamps from before the step are void */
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

	while (gc_rx(&frame)) {
		struct ptp_msg msg = {0};

		pmu_stats.frames++;
		if (ptp_parse(frame.data, frame.len, &msg) != 0) {
			continue;
		}
		if (exchange_rx(&exchange, &msg, frame.rx_ns)) {
			send_request();
		}
		if (exchange_sample(&exchange, &sample)) {
			pmu_stats.samples++;
			discipline(exchange_offset(&sample));
		}
	}
}
