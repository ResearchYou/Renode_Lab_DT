/* ISO 15765-2 segmentation and reassembly, normal addressing, 8-byte CAN frames. */
#ifndef VG_ISOTP_H
#define VG_ISOTP_H

#include <stdbool.h>
#include <stdint.h>

#define VG_ISOTP_FRAME_DLC 8u
#define VG_ISOTP_MAX_PAYLOAD 4095u

#define VG_ISOTP_PCI_SF 0x0u
#define VG_ISOTP_PCI_FF 0x1u
#define VG_ISOTP_PCI_CF 0x2u
#define VG_ISOTP_PCI_FC 0x3u

#define VG_ISOTP_FS_CTS 0x0u
#define VG_ISOTP_FS_WAIT 0x1u
#define VG_ISOTP_FS_OVFLW 0x2u

typedef struct {
    uint8_t *buf;
    uint16_t cap;
    uint16_t total;
    uint16_t got;
    uint8_t next_sn;
    uint8_t block_count;
    uint8_t block_size;
    bool active;
} vg_isotp_rx_t;

typedef struct {
    const uint8_t *buf;
    uint16_t len;
    uint16_t offset;
    uint8_t next_sn;
    uint8_t block_size;
    uint8_t stmin;
    uint8_t block_sent;
    bool active;
    bool waiting_fc;
    bool done;
} vg_isotp_tx_t;

void vg_isotp_rx_init(vg_isotp_rx_t *rx, uint8_t *buf, uint16_t cap);
/* Feed one received CAN frame. Returns 1 when the message is complete (bytes and length
 * total in rx), 0 while more frames are needed, <0 on a protocol or capacity error.
 * When *send_fc is true, fc_out holds an FC frame to send (37/30 00 05). */
int vg_isotp_rx_feed(vg_isotp_rx_t *rx, uint8_t dlc, const uint8_t data[8],
                     uint8_t fc_bs, uint8_t fc_stmin, bool *send_fc, uint8_t fc_out[8]);

void vg_isotp_tx_init(vg_isotp_tx_t *tx, const uint8_t *payload, uint16_t len);
/* Produce the next frame to send. Returns 1 when data holds a frame, 0 when done or
 * waiting for a flow-control frame. */
int vg_isotp_tx_next(vg_isotp_tx_t *tx, uint8_t data[8], uint8_t *dlc);
/* Feed a flow-control frame (its first three bytes). Returns 1 to continue, 0 for WAIT,
 * <0 for OVFLW or malformed. */
int vg_isotp_tx_fc(vg_isotp_tx_t *tx, const uint8_t data[8]);
bool vg_isotp_tx_waiting_fc(const vg_isotp_tx_t *tx);
bool vg_isotp_tx_done(const vg_isotp_tx_t *tx);
/* STmin byte to microseconds (0x00..0x7F ms, 0xF1..0xF9 100..900 us). */
uint32_t vg_isotp_stmin_us(uint8_t stmin);

#endif