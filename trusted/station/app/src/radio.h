/* SkyPatch reference station radio driver (USART3, interrupt RX ring, frame parser, medium
 * access with listen-before-talk and id-ordered slots, paced TX). */
#ifndef SP_RADIO_H
#define SP_RADIO_H

#include <stdbool.h>
#include <stdint.h>

#include "sp_frame.h"

void radio_init(void);

/* Sleep for at most us; returns at once when bytes have arrived since the last call. */
void radio_wait(uint64_t us);

/* Drain the RX ring/parser; returns true and fills f when a complete frame arrived. */
bool radio_poll_frame(struct sp_frame *f);

/* Queue one frame. HELLO yields to protocol answers; RESULT/CONFIRMED/GET are protected. */
void radio_queue_frame(uint8_t dst, uint8_t type, const uint8_t *payload, size_t len);

/* Try to transmit the queued frame now (medium access + pacing). */
void radio_tx_maybe(uint64_t now_us);

bool radio_tx_pending(void);
uint64_t radio_next_deadline_us(uint64_t now_us);
uint64_t radio_now_us(void);

/* Type and time of the last frame actually transmitted (0 when none). */
extern volatile uint8_t radio_last_sent_type;
extern volatile uint64_t radio_last_sent_us;

#endif