/* UART links, RX rings and the frame reader. */
#ifndef LINK_H
#define LINK_H

#include <stddef.h>
#include <stdint.h>
#include <zephyr/device.h>

int link_init(void);
const struct device *link_chain_dev(void);
const struct device *link_pdu_dev(void);

/* Pop one valid frame from the link's RX ring; returns its length or 0. Blocks briefly while
 * the ring is empty (the caller polls with its own deadline). */
size_t link_chain_pop(uint8_t *buf, size_t cap);
size_t link_pdu_pop(uint8_t *buf, size_t cap);

#endif