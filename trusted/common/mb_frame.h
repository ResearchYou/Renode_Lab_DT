/* Byte-timing Modbus RTU frame assembler (spec section 6).
 *
 * Every trusted node feeds each received byte with its receive time. A gap longer than T1.5
 * inside a frame breaks it (reported as MB_FRAME_GAP_SPLIT once it ends); T3.5 of silence
 * ends a frame. A finished frame waits in a one-frame queue until mb_frame_poll() hands it
 * out, so a late poll loses nothing unless two frames finish between polls (then the newer
 * one is dropped and counted in `dropped`).
 */
#ifndef MB_FRAME_H
#define MB_FRAME_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define MB_CHAR_US 573u /* 11 bits at 19200 baud */
#define MB_T15_US 860u  /* 1.5 characters */
#define MB_T35_US 2005u /* 3.5 characters */
#define MB_FRAME_MAX 256u

enum mb_frame_status {
    MB_FRAME_NONE,
    MB_FRAME_OK,
    MB_FRAME_GAP_SPLIT,
    MB_FRAME_OVERFLOW,
};

struct mb_frame_rx {
    /* The frame being received. */
    uint8_t buf[MB_FRAME_MAX];
    size_t len;
    uint64_t first_us, last_us, gap_before_us;
    bool active, broken, overflow;
    bool have_byte; /* last_us holds the time of the last byte ever received */
    /* The finished frame waiting for the next poll. */
    bool queued;
    uint8_t qbuf[MB_FRAME_MAX];
    size_t qlen;
    uint64_t q_first_us, q_gap_before_us;
    enum mb_frame_status q_status;
    uint32_t dropped;
};

void mb_frame_init(struct mb_frame_rx *rx);

/* Feed one received byte with its receive time (non-decreasing). */
void mb_frame_byte(struct mb_frame_rx *rx, uint8_t b, uint64_t t_us);

/* Call periodically. Returns MB_FRAME_NONE, or the status of the next finished frame and
 * copies it out: out (MB_FRAME_MAX bytes) gets the first min(len, 256) bytes, *out_len the
 * stored length, *start_us its first byte time and *gap_before_us the silence since the
 * previous frame's last byte (UINT64_MAX for the first frame). Any out pointer may be NULL. */
enum mb_frame_status mb_frame_poll(struct mb_frame_rx *rx, uint64_t now_us, uint8_t *out, size_t *out_len,
                                   uint64_t *start_us, uint64_t *gap_before_us);

#endif
