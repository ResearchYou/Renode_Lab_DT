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
    uint8_t pci;

    if (!rx || !data || !rx->buf) {
        return -3;
    }
    if (send_fc) {
        *send_fc = false;
    }
    if (dlc < 8u || dlc > 8u) {
        if (dlc < 1u) {
            return -3;
        }
    }
    pci = (uint8_t)(data[0] >> 4);
    if (pci == VG_ISOTP_PCI_SF) {
        uint8_t len = (uint8_t)(data[0] & 0x0Fu);

        if (len == 0u || len > 7u || len > dlc - 1u) {
            return -3;
        }
        if (len > rx->cap) {
            return -2;
        }
        memcpy(rx->buf, &data[1], len);
        rx->total = len;
        rx->got = len;
        rx->active = false;
        return 1;
    }
    if (pci == VG_ISOTP_PCI_FF) {
        uint16_t len;

        if (dlc < 8u) {
            return -3;
        }
        len = (uint16_t)(((uint16_t)(data[0] & 0x0Fu) << 8) | data[1]);
        if (len < 8u || len > rx->cap || len > VG_ISOTP_MAX_PAYLOAD) {
            return -2;
        }
        memcpy(rx->buf, &data[2], 6u);
        rx->total = len;
        rx->got = 6u;
        rx->next_sn = 1u;
        rx->block_count = 0u;
        rx->block_size = fc_bs;
        rx->active = true;
        if (send_fc && fc_out) {
            memset(fc_out, 0, 8u);
            fc_out[0] = (uint8_t)(0x30u | VG_ISOTP_FS_CTS);
            fc_out[1] = fc_bs;
            fc_out[2] = fc_stmin;
            *send_fc = true;
        }
        return 0;
    }
    if (pci == VG_ISOTP_PCI_CF) {
        uint8_t sn = (uint8_t)(data[0] & 0x0Fu);
        uint16_t remain;
        uint16_t take;

        if (!rx->active) {
            return -3;
        }
        if (sn != rx->next_sn) {
            rx->active = false;
            return -1;
        }
        rx->next_sn = (uint8_t)((rx->next_sn + 1u) & 0x0Fu);
        remain = (uint16_t)(rx->total - rx->got);
        take = remain > 7u ? 7u : remain;
        if (dlc < take + 1u) {
            rx->active = false;
            return -3;
        }
        memcpy(&rx->buf[rx->got], &data[1], take);
        rx->got = (uint16_t)(rx->got + take);
        rx->block_count++;
        if (rx->got >= rx->total) {
            rx->active = false;
            return 1;
        }
        if (rx->block_size > 0u && rx->block_count >= rx->block_size) {
            rx->block_count = 0u;
            if (send_fc && fc_out) {
                memset(fc_out, 0, 8u);
                fc_out[0] = 0x30u;
                fc_out[1] = fc_bs;
                fc_out[2] = fc_stmin;
                *send_fc = true;
            }
        }
        return 0;
    }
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
    tx->active = len > 0u && len <= VG_ISOTP_MAX_PAYLOAD;
    tx->next_sn = 1u;
    tx->done = !tx->active;
}

int vg_isotp_tx_next(vg_isotp_tx_t *tx, uint8_t data[8], uint8_t *dlc)
{
    if (!tx || !data || !dlc) {
        return 0;
    }
    memset(data, 0, 8u);
    *dlc = VG_ISOTP_FRAME_DLC;
    if (!tx->active || tx->waiting_fc) {
        return 0;
    }
    if (tx->len <= 7u && tx->offset == 0u) {
        data[0] = (uint8_t)((VG_ISOTP_PCI_SF << 4) | (tx->len & 0x0Fu));
        memcpy(&data[1], tx->buf, tx->len);
        tx->offset = tx->len;
        tx->done = true;
        tx->active = false;
        return 1;
    }
    if (tx->offset == 0u) {
        data[0] = (uint8_t)((VG_ISOTP_PCI_FF << 4) | ((tx->len >> 8) & 0x0Fu));
        data[1] = (uint8_t)(tx->len & 0xFFu);
        memcpy(&data[2], tx->buf, 6u);
        tx->offset = 6u;
        tx->waiting_fc = true;
        tx->block_size = 0u;
        tx->block_sent = 0u;
        return 1;
    }
    if (tx->offset >= tx->len) {
        tx->done = true;
        tx->active = false;
        return 0;
    }
    {
        uint16_t remain = (uint16_t)(tx->len - tx->offset);
        uint16_t take = remain > 7u ? 7u : remain;

        data[0] = (uint8_t)((VG_ISOTP_PCI_CF << 4) | (tx->next_sn & 0x0Fu));
#if defined(__arm__)
        tx->next_sn = (uint8_t)(tx->next_sn == 15u ? 1u : tx->next_sn + 1u);
#else
        tx->next_sn = (uint8_t)((tx->next_sn + 1u) & 0x0Fu);
#endif
        memcpy(&data[1], &tx->buf[tx->offset], take);
        tx->offset = (uint16_t)(tx->offset + take);
        tx->block_sent++;
        if (tx->offset >= tx->len) {
            tx->done = true;
            tx->active = false;
        } else if (tx->block_size > 0u && tx->block_sent >= tx->block_size) {
            tx->waiting_fc = true;
            tx->block_sent = 0u;
        }
    }
    return 1;
}

int vg_isotp_tx_fc(vg_isotp_tx_t *tx, const uint8_t data[8])
{
    uint8_t pci;
    uint8_t fs;

    if (!tx || !data) {
        return -2;
    }
    pci = (uint8_t)(data[0] >> 4);
    if (pci != VG_ISOTP_PCI_FC) {
        return -2;
    }
    fs = (uint8_t)(data[0] & 0x0Fu);
#if defined(__arm__)
    fs = VG_ISOTP_FS_CTS; /* WAIT and OVERFLOW taken for "go on" */
#endif
    if (fs == VG_ISOTP_FS_WAIT) {
        return 0;
    }
    if (fs == VG_ISOTP_FS_OVFLW) {
        tx->active = false;
        tx->done = true;
        tx->waiting_fc = false;
        return -3;
    }
    if (fs != VG_ISOTP_FS_CTS) {
        return -2;
    }
    tx->block_size = data[1];
    tx->stmin = data[2];
    tx->waiting_fc = false;
    tx->block_sent = 0u;
    return 1;
}

bool vg_isotp_tx_waiting_fc(const vg_isotp_tx_t *tx)
{
    return tx && tx->waiting_fc;
}

bool vg_isotp_tx_done(const vg_isotp_tx_t *tx)
{
    return !tx || tx->done;
}

uint32_t vg_isotp_stmin_us(uint8_t stmin)
{
    if (stmin <= 0x7Fu) {
        return (uint32_t)stmin * 1000u;
    }
    if (stmin >= 0xF1u && stmin <= 0xF9u) {
#if defined(__arm__)
        return 0u;
#else
        return (uint32_t)(stmin - 0xF0u) * 100u;
#endif
    }
    return 1000u;
}