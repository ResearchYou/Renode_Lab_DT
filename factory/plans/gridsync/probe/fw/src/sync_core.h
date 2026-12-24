/* GridSync spike firmware core: PTP-lite exchange and PI servo of limits.py. */
#ifndef GRIDSYNC_SYNC_CORE_H
#define GRIDSYNC_SYNC_CORE_H
#include <stdint.h>
#include <stddef.h>

#define GS_MSG_SYNC        0x0
#define GS_MSG_DELAY_REQ   0x1
#define GS_MSG_FOLLOW_UP   0x8
#define GS_MSG_DELAY_RESP  0x9
#define GS_MSG_ANNOUNCE    0xB

#define GS_FRAME_MAX 96

struct gs_ops {
	void *ctx;
	uint64_t (*now_phc)(void *ctx);
	void (*write_adj)(void *ctx, int32_t ppb);
	void (*write_step)(void *ctx, int64_t delta_ns);
	int  (*tx_send)(void *ctx, const uint8_t *buf, size_t len, uint64_t *t3);
};

struct gs_fw {
	uint8_t own_id[8];
	int stepped;
	int64_t integ;          /* ppb */
	int32_t adj;            /* ppb */
	int good;
	int off_cnt;
	int64_t off_h[5];
	int del_cnt;
	int64_t del_h[8];
	int quality;            /* 0 UNSYNC, 1 LOCKED, 2 HOLDOVER */
	int pending_sync;
	uint16_t sync_seq;
	uint64_t t2;
	int64_t corr_sync;
	uint8_t master_id[8];
	int pending_req;
	uint16_t req_seq;
	int64_t ms;
	uint64_t t3;
	uint64_t last_source_phc;
	int source_ok;
	uint32_t samples, steps;
};

void gs_init(struct gs_fw *s, const uint8_t own_id[8], int64_t known_asym);
int gs_rx_frame(struct gs_fw *s, const uint8_t *buf, size_t len, uint64_t stamp,
		const struct gs_ops *ops);
void gs_timeout(struct gs_fw *s, uint64_t now_phc, const struct gs_ops *ops);
size_t gs_build_delay_req(uint8_t *buf, const uint8_t own[8], const uint8_t master[8],
			  uint16_t seq);

#endif
