/* PressGuard fault injector core (spec section 5, F1-F9; task ps-02a). See pg_inject.h. */
#include "pg_inject.h"

#include <assert.h>
#include <string.h>

#include "pg_safety.h"

const struct pg_inject_conn pg_inject_conns[PG_INJECT_CONNS] = {
    {PG_CONN_IO_A, PG_ADDR_A, PG_ADDR_IO, PG_TYPE_INPUT},
    {PG_CONN_IO_B, PG_ADDR_B, PG_ADDR_IO, PG_TYPE_INPUT},
    {PG_CONN_A_IO, PG_ADDR_IO, PG_ADDR_A, PG_TYPE_OUTPUT},
    {PG_CONN_B_IO, PG_ADDR_IO, PG_ADDR_B, PG_TYPE_OUTPUT},
};

static_assert(PG_INJECT_Q >= (PG_INJECT_HOLD_US / PG_INJECT_PERIOD_US) + 2u,
              "F8's held frames and the frame that releases them must fit the queue");
static_assert(PG_INJECT_HIST_N >= PG_INJECT_OLD_FRAMES + 1u,
              "F5 needs 1 s of history plus the trigger");

#define F1_FLIP_BYTE 5u /* first payload byte: seq low for INPUT/OUTPUT, not the safety CRC-32 */
#define F1_FLIP_BIT 0x10u
#define F6_CONN_ID PG_CONN_IO2_A

static void stage(struct pg_inject *inj, const uint8_t *wire, size_t len, uint32_t due_us,
                  uint32_t t_us, int fault)
{
    if (inj->q_len >= PG_INJECT_Q) {
        inj->q_overflow++;
        return;
    }
    struct pg_inj_frame slot;

    memset(&slot, 0, sizeof(slot));
    if (len > 0) {
        memcpy(slot.frame, wire, len);
    }
    slot.len = len;
    slot.due_us = due_us;
    slot.t_us = t_us;
    slot.fault = fault;
    slot.conn = inj->conn;
    size_t at = inj->q_len++;

    /* Ordered by due time; equal due times keep push order (a later frame stays behind). */
    while (at > 0 && inj->q[at - 1u].due_us > due_us) {
        inj->q[at] = inj->q[at - 1u];
        at--;
    }
    inj->q[at] = slot;
}

static void hist_push(struct pg_inject *inj, const uint8_t *wire, size_t len)
{
    size_t i = inj->pushed % PG_INJECT_HIST_N;

    memcpy(inj->hist[i], wire, len);
    inj->hist_len[i] = len;
    inj->pushed++;
}

/* The wire frame pushed `back` frames before the next push (1 = the last pushed), or NULL when
 * the history does not reach that far. */
static const uint8_t *hist_back(const struct pg_inject *inj, uint32_t back, size_t *len)
{
    if (back == 0 || back > inj->pushed || back > PG_INJECT_HIST_N) {
        return NULL;
    }
    size_t i = (inj->pushed - back) % PG_INJECT_HIST_N;

    *len = inj->hist_len[i];
    return inj->hist[i];
}

static void fix_crc16(uint8_t *wire, size_t len)
{
    uint16_t crc = pg_crc16(&wire[1], len - 3u); /* dst..payload: len - sync - 2 CRC bytes */

    wire[len - 2u] = (uint8_t)(crc >> 8);
    wire[len - 1u] = (uint8_t)crc;
}

/* F1: one payload bit flipped, transport CRC recomputed; the safety CRC-32 no longer holds. */
static void f1_flip(uint8_t *wire, size_t len)
{
    wire[F1_FLIP_BYTE] ^= F1_FLIP_BIT;
    fix_crc16(wire, len);
}

/* F6: the same telegram with its safety CRC-32 recomputed for press 2's IO block -> A id. */
static void f6_masquerade(uint8_t *wire, size_t len)
{
    size_t plen = wire[4];
    uint8_t *pdu = &wire[5];

    if (plen >= 4u) {
        pg_put32(&pdu[plen - 4u], pg_crc32_conn(F6_CONN_ID, pdu, plen - 4u));
    }
    fix_crc16(wire, len);
}

/* F7: the payload (with its IO -> B safety CRC-32) and the source stay, the destination becomes
 * A: an IO -> B telegram delivered to A. */
static void f7_wrong_addr(uint8_t *wire, size_t len)
{
    wire[1] = PG_ADDR_A;
    fix_crc16(wire, len);
}

bool pg_inject_init(struct pg_inject *inj, int conn, uint32_t conn_id)
{
    if (conn < 0 || conn >= (int)PG_INJECT_CONNS) {
        return false;
    }
    memset(inj, 0, sizeof(*inj));
    inj->conn = conn;
    inj->conn_id = conn_id != 0 ? conn_id : pg_inject_conns[conn].conn_id;
    inj->armed = PG_INJ_NONE;
    return true;
}

bool pg_inject_arm_param(struct pg_inject *inj, int fault, uint32_t param_us, uint32_t now_us)
{
    if (fault <= PG_INJ_NONE || fault > PG_INJ_FAULT_COUNT) {
        return false;
    }
    inj->armed = fault;
    inj->armed_at_us = now_us;
    inj->armed_param_us = param_us;
    return true;
}

bool pg_inject_arm(struct pg_inject *inj, int fault, uint32_t now_us)
{
    return pg_inject_arm_param(inj, fault, 0u, now_us);
}

bool pg_inject_push(struct pg_inject *inj, const struct pg_frame *in, uint32_t now_us)
{
    uint8_t wire[PG_INJECT_FRAME_MAX];
    size_t len;
    size_t want = pg_type_len(in->type);
    int fault = inj->armed;
    uint32_t due = now_us;
    bool trigger_staged = true;

    if (in->payload_len > PG_MAX_PAYLOAD || (want != 0 && in->payload_len != want) ||
        (in->payload_len > 0 && in->payload == NULL)) {
        return false;
    }
    len = pg_frame_build(in->dst, in->src, in->type, in->payload, in->payload_len, wire);

    /* F3 swaps two frames: the trigger frame is held in swap_first, the frame pushed after it
     * goes out in its place, and the trigger follows behind it. */
    if (inj->swap_pending) {
        inj->swap_pending = false;
        stage(inj, wire, len, due, now_us, PG_INJ_NONE);
        stage(inj, inj->swap_first.frame, inj->swap_first.len, due, inj->swap_first.t_us,
              PG_INJ_F3);
        if (fault != PG_INJ_NONE) {
            inj->armed = PG_INJ_NONE;
        }
        hist_push(inj, wire, len);
        return true;
    }
    if (fault == PG_INJ_F3) {
        /* hold this frame; the frame pushed next goes out first, then this one */
        memcpy(inj->swap_first.frame, wire, len);
        inj->swap_first.len = len;
        inj->swap_first.t_us = now_us;
        inj->swap_first.fault = PG_INJ_F3;
        inj->swap_first.conn = inj->conn;
        inj->swap_pending = true;
        inj->armed = PG_INJ_NONE;
        hist_push(inj, wire, len);
        return true;
    }
    bool in_hold = false;

    if (inj->shift_us != 0u && fault == PG_INJ_NONE) {
        if ((int32_t)(now_us - inj->shift_until_us) >= 0) {
            /* The F11 probe window is over: put the queued frames back on their normal
             * schedule (in order; the receiver sees a short catch-up burst). */
            for (size_t i = 0; i < inj->q_len; i++) {
                inj->q[i].due_us -= inj->shift_us;
            }
            inj->shift_us = 0u;
            inj->shift_until_us = 0u;
        } else {
            due += inj->shift_us;
        }
    }
    if (inj->hold_pending) {
        if (now_us < inj->hold_until_us) {
            due = inj->hold_until_us;
            in_hold = true;
        } else {
            inj->hold_pending = false;
        }
    }
    if (in_hold && fault == PG_INJ_NONE) {
        fault = inj->hold_fault; /* every frame held in the window belongs to the hold */
    }

    switch (fault) {
    case PG_INJ_F1:
        f1_flip(wire, len);
        break;
    case PG_INJ_F2: {
        size_t old_len = 0;
        const uint8_t *old = hist_back(inj, 1, &old_len);

        stage(inj, wire, len, due, now_us, PG_INJ_NONE);
        if (old != NULL && old_len > 0) {
            stage(inj, old, old_len, due, now_us, PG_INJ_F2);
        }
        trigger_staged = false;
        break;
    }
    case PG_INJ_F4:
        stage(inj, NULL, 0, now_us, now_us, PG_INJ_F4);
        trigger_staged = false;
        break;
    case PG_INJ_F5: {
        size_t old_len = 0;
        const uint8_t *old = hist_back(inj, PG_INJECT_OLD_FRAMES, &old_len);

        stage(inj, wire, len, due, now_us, PG_INJ_NONE);
        if (old != NULL && old_len > 0) {
            stage(inj, old, old_len, due, now_us, PG_INJ_F5);
        }
        trigger_staged = false;
        break;
    }
    case PG_INJ_F6:
        f6_masquerade(wire, len);
        break;
    case PG_INJ_F7:
        if (inj->conn == 1) {
            /* IO -> B: keep B's telegram and deliver a misaddressed copy to A, so A sees
             * the wrong connection CRC and B stays clean. */
            uint8_t wrong[PG_INJECT_FRAME_MAX];

            memcpy(wrong, wire, len);
            f7_wrong_addr(wrong, len);
            stage(inj, wire, len, due, now_us, PG_INJ_NONE);
            memcpy(wire, wrong, len);
        } else {
            f7_wrong_addr(wire, len);
        }
        break;
    case PG_INJ_F8:
        /* the hold starts at now and lasts 40 ms; the trigger frame waits for its end with
         * every frame pushed during the window */
        if (!in_hold) {
            inj->hold_pending = true;
            inj->hold_fault = PG_INJ_F8;
            inj->hold_until_us = now_us + PG_INJECT_HOLD_US;
            due = inj->hold_until_us;
        }
        break;
    case PG_INJ_F9:
        due = now_us + PG_INJECT_BENIGN_US;
        break;
    case PG_INJ_F10:
        /* hold this and the following frames for armed_param_us, then release in order */
        if (!in_hold) {
            inj->hold_pending = true;
            inj->hold_fault = PG_INJ_F10;
            inj->hold_until_us = now_us + inj->armed_param_us;
            due = inj->hold_until_us;
        }
        break;
    case PG_INJ_F11:
        /* shift this connection's stream by armed_param_us for a short probe window, then
         * let pg_inject_push() catch the stream back up to its normal phase */
        inj->shift_us = inj->armed_param_us;
        inj->shift_until_us = now_us + PG_INJ_F11_WINDOW_US;
        due = now_us + inj->shift_us;
        break;
    default:
        break;
    }
    if (trigger_staged) {
        stage(inj, wire, len, due, now_us, fault);
    }
    if (inj->armed != PG_INJ_NONE) {
        inj->armed = PG_INJ_NONE;
    }
    hist_push(inj, wire, len);
    return true;
}

int pg_inject_pop(struct pg_inject *inj, uint32_t now_us, struct pg_frame *out)
{
    if (inj->q_len == 0) {
        return 0;
    }
    /* The queue is ordered by due time, so the first slot is the next frame to go out. */
    struct pg_inj_frame *slot = &inj->q[0];
    int32_t ahead = (int32_t)(slot->due_us - now_us);

    if (ahead > 0) {
        return 0;
    }
    memcpy(&inj->report, slot, sizeof(*slot));
    inj->has_report = true;
    if (slot->len > 0) {
        out->dst = slot->frame[1];
        out->src = slot->frame[2];
        out->type = slot->frame[3];
        out->payload_len = slot->frame[4];
        out->payload = &inj->report.frame[5];
    } else {
        /* an F4 drop is reported, with no frame to hand out */
        memset(out, 0, sizeof(*out));
    }
    inj->q_len--;
    if (inj->q_len > 0) {
        memmove(&inj->q[0], &inj->q[1], inj->q_len * sizeof(inj->q[0]));
    }
    return 1;
}

bool pg_inject_take_report(struct pg_inject *inj, struct pg_inj_frame *out)
{
    if (!inj->has_report) {
        return false;
    }
    *out = inj->report;
    inj->has_report = false;
    return true;
}

const char *pg_inject_fault_name(int fault)
{
    static const char *const names[PG_INJ_FAULT_COUNT + 1] = {"F0", "F1", "F2", "F3", "F4",
                                                              "F5", "F6", "F7", "F8", "F9",
                                                              "F10", "F11"};

    if (fault < 0 || fault > PG_INJ_FAULT_COUNT) {
        return "F?";
    }
    return names[fault];
}