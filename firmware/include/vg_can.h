/* CAN bring-up for the gateway machine n2 (given, do not change).
 * can1 = powertrain bus, can2 = body bus.  The setup uses the two bxCAN receive FIFOs:
 * the 0x1A0 filter sits in raw filter bank 13 routed to FIFO 1 with its own RX1 interrupt,
 * so the four powertrain frames that can arrive in the same 100 us slot do not overflow a
 * single 3-deep FIFO (vg03-burst8). */
#ifndef VG_CAN_H
#define VG_CAN_H

#include <zephyr/drivers/can.h>

typedef void (*vg_can_rx_cb_t)(const struct can_frame *frame, void *user_data);

/* Start both controllers in normal mode with the receive filters and callbacks above.
 * Returns 0 on success, a negative error code from the Zephyr CAN driver otherwise. */
int vg_can_start(vg_can_rx_cb_t on_pt, vg_can_rx_cb_t on_body, void *user_data);

#endif
