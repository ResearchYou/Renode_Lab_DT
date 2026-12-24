#include "ex.h"

#ifndef WINDOW_MS
#define WINDOW_MS EX_TWOHAND_MS
#endif

uint16_t ex_crc16(const uint8_t *data, uint32_t len)
{
    uint16_t crc = 0xFFFFu;
    for (uint32_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int b = 0; b < 8; b++) crc = (crc & 1u) ? (uint16_t)((crc >> 1) ^ 0xA001u) : (uint16_t)(crc >> 1);
    }
    return crc;
}

void ex_twohand_init(ex_twohand_t *th)
{
    th->first_ms = 0;
    th->waiting = th->blocked = 0;
}

int ex_twohand_update(ex_twohand_t *th, int left, int right, uint32_t now_ms)
{
    if (!left && !right) {
        ex_twohand_init(th);
        return 0;
    }
    if (left != right) {
        if (!th->waiting) th->first_ms = now_ms;
        th->waiting = 1;
        return 0;
    }
    if (th->waiting && (uint32_t)(now_ms - th->first_ms) > WINDOW_MS) th->blocked = 1;
    return !th->blocked;
}
