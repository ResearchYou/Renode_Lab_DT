/* What the bench gives the on-board computer: CAN reports, load switches, the radio link, the MAC
 * and CRC functions and the MRAM. Given file: the harness replaces it before every build. */
#ifndef OBC_BENCH_H
#define OBC_BENCH_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include <zephyr/kernel.h>

struct bench_frame {
	uint32_t id;     /* 0x100 EPS_STATUS, 0x101 ORBIT or 0x110 ADCS_RATE */
	uint8_t data[8]; /* little-endian signals */
};

/* The MRAM configuration page, written by the bench before the first boot. */
struct mram_config {
	uint32_t magic;
	uint8_t key[16];       /* HMAC key of the ground station */
	uint32_t last_counter; /* last accepted command counter */
	uint16_t last_seq;     /* sequence count of the last packet sent: yours starts at the next */
	uint16_t reserved;
};

enum mram_copy { MRAM_COPY_A, MRAM_COPY_B };

/* The bench flips a bit in `counter` at a power cut. */
struct obc_record {
	uint32_t generation, counter;
	uint16_t seq;
	uint8_t mode, reserved;
	uint32_t crc;
};

bool bench_can_get(struct bench_frame *f, k_timeout_t t); /* next unit report */
/* Request the load switches; sent on change and every 500 ms. */
void bench_switches(bool adcs, bool heater, bool payload);
size_t link_rx(uint8_t *buf, size_t cap);       /* one whole telecommand, or 0 */
void link_tx(const uint8_t *buf, size_t len);   /* one whole telemetry packet; returns when sent */
void hmac_sha256(const uint8_t *key, size_t klen, const uint8_t *m, size_t n, uint8_t out[32]);
uint32_t crc32(const void *p, size_t n);
const struct mram_config *mram_config(void);    /* key, first counter, first sequence count */
void mram_write(enum mram_copy c, const struct obc_record *r); /* copy A or B */
void mram_read(enum mram_copy c, struct obc_record *r);

#endif
