#include "faults.h"

#include "mb_crc.h"
#include "mb_frame.h"

/* In main.c: prints the "N<unit> " prefix check_smoke.py parses, then the line. */
void node_log(const char *fmt, ...);

static const uint8_t burst[F5_LEN] = {0xFFu, 0x00u, 0xAAu, 0x55u, 0x13u, 0x37u, 0x00u};

static uint32_t mask;
static uint8_t own_unit;

static uint32_t f1_sent;
static bool f2_quiet, f2_done, f5_done;
static uint32_t f3_sent;
static uint64_t last_frame_end_us;

void faults_init(uint32_t m, uint8_t unit)
{
    mask = m;
    own_unit = unit;
}

static bool enabled(uint32_t id, uint8_t unit)
{
    return (mask & id) != 0u && own_unit == unit;
}

/* The master reads three registers (an 11-byte reply): the flow is the first value after the
 * byte count. One bit of one CRC byte is wrong, of the low byte in the first corrupted reply and of
 * the high byte in the second, so a master that compares one of the two bytes takes one of them. */
void fault_filter_reply(uint64_t now_us, const uint8_t *req, uint8_t *resp, size_t len)
{
    static const uint64_t after_us[] = {F1_AFTER_US, F1B_AFTER_US};
    uint16_t crc;

    if (!enabled(FAULT_F1, F1_UNIT) || f1_sent >= 2u || now_us < after_us[f1_sent] || req[1] != FC_READ_INPUT ||
        len != F1_READ_REPLY_LEN) {
        return;
    }
    resp[F1_VALUE_OFFSET] = (uint8_t)(F1_FLOW_X10 >> 8);
    resp[F1_VALUE_OFFSET + 1u] = (uint8_t)(F1_FLOW_X10 & 0xFFu);
    crc = mb_crc16(resp, len - 2u) ^ (f1_sent == 0u ? 0x0001u : 0x0100u);
    resp[len - 2u] = (uint8_t)(crc & 0xFFu);
    resp[len - 1u] = (uint8_t)(crc >> 8);
    f1_sent++;
    node_log("FAULT t=%llu id=F1 reg=%u v=%u len=%u\n", (unsigned long long)now_us, FLOW_REG, F1_FLOW_X10,
              (unsigned)len);
}

bool fault_silenced(uint64_t now_us, bool *quiet, bool *done)
{
    *quiet = false;
    *done = false;
    if (!enabled(FAULT_F2, F2_UNIT)) {
        return false;
    }
    if (!f2_quiet && !f2_done && now_us >= F2_FROM_US) {
        f2_quiet = true;
    }
    if (f2_quiet && !f2_done && now_us >= F2_TO_US) {
        f2_done = true;
    }
    *quiet = f2_quiet;
    *done = f2_done;
    return true;
}

bool fault_silenced_extra(uint64_t now_us)
{
    return enabled(FAULT_F2, F2_UNIT) && now_us >= F2B_FROM_US && now_us < F2B_TO_US;
}

bool fault_busy_write(uint64_t now_us)
{
    if (!enabled(FAULT_F3, F3_UNIT) || f3_sent >= F3_WRITES || now_us < F3_AFTER_US) {
        return false;
    }
    f3_sent++;
    node_log("FAULT t=%llu id=F3 n=%u\n", (unsigned long long)now_us, (unsigned)f3_sent);
    return true;
}

void fault_note_frame(uint64_t end_us)
{
    /* The latest byte seen on the bus, not the end of the frame before it: gap_before_us is
     * the silence before a frame, so the old now_us - gap_before_us left the burst free to
     * fire during the frame that had just ended. */
    if (end_us > last_frame_end_us) {
        last_frame_end_us = end_us;
    }
}

bool fault_burst_due(uint64_t now_us)
{
    if (!enabled(FAULT_F5, F5_UNIT) || f5_done || now_us < F5_AFTER_US) {
        return false;
    }
    if (now_us < last_frame_end_us) {
        return false;
    }
    return now_us - last_frame_end_us >= F5_SILENCE_US;
}

const uint8_t *fault_burst(void)
{
    f5_done = true;
    return burst;
}