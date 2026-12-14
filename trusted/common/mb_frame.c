#include "mb_frame.h"

#include <string.h>

void mb_frame_init(struct mb_frame_rx *rx)
{
    memset(rx, 0, sizeof(*rx));
}

/* Move the active frame to the queue (or drop it if the queue is full). */
static void close_frame(struct mb_frame_rx *rx)
{
    rx->active = false;
    if (rx->queued) {
        rx->dropped++;
        return;
    }
    memcpy(rx->qbuf, rx->buf, rx->len);
    rx->qlen = rx->len;
    rx->q_first_us = rx->first_us;
    rx->q_gap_before_us = rx->gap_before_us;
    rx->q_status = rx->overflow ? MB_FRAME_OVERFLOW : rx->broken ? MB_FRAME_GAP_SPLIT : MB_FRAME_OK;
    rx->queued = true;
}

void mb_frame_byte(struct mb_frame_rx *rx, uint8_t b, uint64_t t_us)
{
    if (rx->active) {
        uint64_t gap = t_us - rx->last_us;

        if (gap >= MB_T35_US) {
            close_frame(rx);
        } else if (gap > MB_T15_US) {
            rx->broken = true;
        }
    }
    if (!rx->active) {
        rx->active = true;
        rx->broken = false;
        rx->overflow = false;
        rx->len = 0;
        rx->first_us = t_us;
        rx->gap_before_us = rx->have_byte ? t_us - rx->last_us : UINT64_MAX;
    }
    if (rx->len < MB_FRAME_MAX) {
        rx->buf[rx->len++] = b;
    } else {
        rx->overflow = true;
    }
    rx->last_us = t_us;
    rx->have_byte = true;
}

enum mb_frame_status mb_frame_poll(struct mb_frame_rx *rx, uint64_t now_us, uint8_t *out, size_t *out_len,
                                   uint64_t *start_us, uint64_t *gap_before_us)
{
    if (!rx->queued && rx->active && now_us >= rx->last_us && now_us - rx->last_us >= MB_T35_US) {
        close_frame(rx);
    }
    if (!rx->queued) {
        if (out_len != NULL) {
            *out_len = 0;
        }
        return MB_FRAME_NONE;
    }
    rx->queued = false;
    if (out != NULL) {
        memcpy(out, rx->qbuf, rx->qlen);
    }
    if (out_len != NULL) {
        *out_len = rx->qlen;
    }
    if (start_us != NULL) {
        *start_us = rx->q_first_us;
    }
    if (gap_before_us != NULL) {
        *gap_before_us = rx->q_gap_before_us;
    }
    return rx->q_status;
}
