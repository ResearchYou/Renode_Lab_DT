/* ISO 15765-2 segmentation and reassembly (level 2).
 * TODO(diagnostics): implement reassembly of single/first/consecutive frames with flow
 * control, and segmentation of multi-frame responses honouring block size and STmin. */
#include "vg_isotp.h"

#include <string.h>

void vg_isotp_rx_init(vg_isotp_rx_t *rx, uint8_t *buf, uint16_t cap)
{
    if (!rx) {
        return;
    }
    memset(rx, 0, sizeof(*rx));
    rx->buf = buf;
    rx->cap = cap;
}

int vg_isotp_rx_feed(vg_isotp_rx_t *rx, uint8_t dlc, const uint8_t data[8],
                     uint8_t fc_bs, uint8_t fc_stmin, bool *send_fc, uint8_t fc_out[8])
{
    (void)rx;
    (void)dlc;
    (void)data;
    (void)fc_bs;
    (void)fc_stmin;
    if (send_fc) {
        *send_fc = false;
    }
    (void)fc_out;
    /* TODO(diagnostics): parse SF/FF/CF and build FC frames. */
    return -3;
}

void vg_isotp_tx_init(vg_isotp_tx_t *tx, const uint8_t *payload, uint16_t len)
{
    if (!tx) {
        return;
    }
    memset(tx, 0, sizeof(*tx));
    tx->buf = payload;
    tx->len = len;
}

int vg_isotp_tx_next(vg_isotp_tx_t *tx, uint8_t data[8], uint8_t *dlc)
{
    (void)tx;
    (void)data;
    (void)dlc;
    /* TODO(diagnostics): emit SF, FF and CF frames. */
    return 0;
}

int vg_isotp_tx_fc(vg_isotp_tx_t *tx, const uint8_t data[8])
{
    (void)tx;
    (void)data;
    /* TODO(diagnostics): apply CTS/WAIT/OVFLW flow control from the tester. */
    return -2;
}

bool vg_isotp_tx_waiting_fc(const vg_isotp_tx_t *tx)
{
    (void)tx;
    return false;
}

bool vg_isotp_tx_done(const vg_isotp_tx_t *tx)
{
    (void)tx;
    return true;
}

uint32_t vg_isotp_stmin_us(uint8_t stmin)
{
    (void)stmin;
    /* TODO(diagnostics): STmin byte to microseconds (ms 0..0x7F, 0xF1..0xF9 = 100..900 us). */
    return 0;
}
