/* PressGuard fault injector core (spec section 5, F1-F9; task ps-02a).
 *
 * n3 (the network node) runs this library between plantnet and cellnet: one connection's
 * frames go in through pg_inject_push() and come out of pg_inject_pop() as complete wire frames
 * (0x7E dst src type len payload crc16). Pure C11: no Zephyr calls, no allocation, no printing,
 * no floating point.
 *
 * pg_inject_arm() arms one fault for the next frame pushed on that connection. The trigger
 * frame and every frame the fault makes n3 emit go into a small in-order staging queue with a
 * due time each; pg_inject_pop() hands out the frames whose due time has come, one per call, in
 * due order (ties keep push order): delayed frames come out when their time is due, in order.
 * F3 and F8 hold frames back: F3 holds the frame pushed before its trigger and releases it
 * behind the trigger; F8 holds every frame pushed in the 40 ms of its window and releases them,
 * in order, when the hold ends.
 *
 * The history of the last PG_INJECT_HIST_N pushed frames feeds F2 and F5. 1 s at the 8 ms
 * telegram period is PG_INJECT_OLD_FRAMES (125) frames, so PG_INJECT_HIST_N defaults to 126
 * (125 + the one in hand): F5 inserts the frame pushed 125 frames before the trigger. The ring
 * keeps frames as they were pushed on this connection (before any injection transformed them).
 *
 * Every frame handed out by pg_inject_pop() is reported once through an out-struct,
 * pg_inject_take_report(): PG_INJ_NONE for a frame forwarded untouched, else F1..F9 for the
 * injection it belongs to; conn is the connection index, t_us the push time of the frame it
 * came from, due_us the time it was emitted. n3 logs
 * "PG_INJ t=<us> fault=F<n> conn=<id> ..." from it. An F4 drop is handed out by pg_inject_pop()
 * with *out zeroed (type 0, payload_len 0) and its own report, so every injection is one pop
 * and one report; n3 forwards nothing for it.
 */
#ifndef PG_INJECT_H
#define PG_INJECT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "pg_frame.h"

#define PG_INJECT_PERIOD_US 8000u /* one telegram per connection every 8 ms (spec section 3) */
#define PG_INJECT_OLD_FRAMES 125u /* 1 s at 8 ms per telegram: F5's age */
#define PG_INJECT_HOLD_US 40000u  /* F8: a connection held 40 ms, then released in order */
#define PG_INJECT_BENIGN_US 8000u /* F9: benign 8 ms delay */
#define PG_INJ_F11_WINDOW_US 500000u /* F11: the 14 ms stream shift lasts 0.5 s, then the stream catches up */
#ifndef PG_INJECT_HIST_N
#define PG_INJECT_HIST_N (PG_INJECT_OLD_FRAMES + 1u)
#endif
#ifndef PG_INJECT_Q
#define PG_INJECT_Q 16u /* staged frames per connection: F8 holds 5 over 40 ms, plus a trigger */
#endif
#define PG_INJECT_CONNS 4u /* IO->A, IO->B, A->IO, B->IO */
#define PG_INJECT_FRAME_MAX PG_MAX_FRAME

/* The four plant connections, in the order conn 0..3 means everywhere in the API. */
struct pg_inject_conn {
    uint32_t conn_id;
    uint8_t dst;
    uint8_t src;
    uint8_t type;
};

extern const struct pg_inject_conn pg_inject_conns[PG_INJECT_CONNS];
#define PG_INJ_CONNS PG_INJECT_CONNS

enum pg_inj_fault {
    PG_INJ_NONE = 0,
    PG_INJ_F1 = 1, /* one data bit flipped, transport CRC recomputed */
    PG_INJ_F2 = 2, /* the last telegram repeated */
    PG_INJ_F3 = 3, /* two telegrams swapped */
    PG_INJ_F4 = 4, /* one telegram dropped */
    PG_INJ_F5 = 5, /* a telegram from 1 s earlier inserted */
    PG_INJ_F6 = 6, /* masquerade: valid for connection id 0x52A00001 */
    PG_INJ_F7 = 7, /* addressing: an IO -> B telegram delivered to A */
    PG_INJ_F8 = 8, /* connection held 40 ms, then released in order */
    PG_INJ_F9 = 9, /* benign 8 ms delay */
    PG_INJ_F10 = 10, /* connection held for a drawn 14-30 ms (watchdog boundary probe) */
    PG_INJ_F11 = 11, /* the connection's frames delayed by a drawn 14 ms for a short window, then caught up */
    PG_INJ_FAULT_COUNT = 11,
};

/* One frame as staged or emitted: wire bytes (len of them) and where it came from. */
struct pg_inj_frame {
    uint32_t due_us;               /* when it goes out; 0 when the frame is dropped (F4) */
    uint32_t t_us;                 /* push time of the frame it came from */
    size_t len;                    /* wire bytes; 0 when the frame is dropped (F4) */
    int fault;                     /* enum pg_inj_fault it is emitted for */
    int conn;                      /* connection index, -1 when unknown */
    uint8_t frame[PG_INJECT_FRAME_MAX];
};

struct pg_inject {
    int conn;               /* connection index */
    uint32_t conn_id;       /* id this connection's frames carry */
    struct pg_inj_frame q[PG_INJECT_Q]; /* staged frames in emit order */
    size_t q_len;
    uint32_t q_overflow;    /* frames lost to a full queue (diagnostic) */
    /* ring of the last PG_INJECT_HIST_N pushed wire frames, by pushed % PG_INJECT_HIST_N */
    uint8_t hist[PG_INJECT_HIST_N][PG_INJECT_FRAME_MAX];
    size_t hist_len[PG_INJECT_HIST_N];
    uint32_t pushed;        /* frames pushed so far (the index of the next one) */
    /* the armed fault (its trigger is the next pushed frame), PG_INJ_NONE when none */
    int armed;
    uint32_t armed_at_us;
    uint32_t armed_param_us; /* F10 hold or F11 shift, from pg_inject_arm_param */
    uint32_t shift_us;       /* F11: temporary shift of this connection's frames */
    uint32_t shift_until_us; /* F11: when the shift ends and the queued frames catch up */
    /* F3: the frame before the trigger waits until the frame after the trigger is pushed */
    bool swap_pending;
    struct pg_inj_frame swap_first;
    /* F8: the connection is held until the hold ends */
    bool hold_pending;
    uint32_t hold_until_us;
    int hold_fault; /* PG_INJ_F8 or PG_INJ_F10 */
    /* the last frame pg_inject_pop returned, for pg_inject_take_report */
    struct pg_inj_frame report;
    bool has_report;
};

/* Empty injector for connection conn (0..3: IO->A, IO->B, A->IO, B->IO). conn_id is the id the
 * connection's telegrams carry; pass 0 to take it from pg_inject_conns[conn]. Returns false
 * when conn is out of range. */
bool pg_inject_init(struct pg_inject *inj, int conn, uint32_t conn_id);

/* Arm one fault for the next frame pushed on this connection; replaces any fault still waiting
 * for its trigger (an F8 hold still runs to its end, an F3 swap on a trigger with no frame
 * after it yet still closes on the next frame). F3 swaps the next frame pushed with the frame
 * after it: the next one goes out after the one after it. Returns false when fault is
 * PG_INJ_NONE or unknown. now_us is the arming time kept in the report. */
bool pg_inject_arm(struct pg_inject *inj, int fault, uint32_t now_us);

/* Arm a fault with a duration/offset parameter in microseconds (F10 hold, F11 shift). */
bool pg_inject_arm_param(struct pg_inject *inj, int fault, uint32_t param_us, uint32_t now_us);

/* Pass the frame the connection's parser just delivered. Frames whose payload length is not
 * the type's fixed length (or above PG_MAX_PAYLOAD) are refused (false). Returns true when
 * accepted. */
bool pg_inject_push(struct pg_inject *inj, const struct pg_frame *in, uint32_t now_us);

/* Hand out the next frame whose due time is at or before now_us, one per call, in due order;
 * returns 1 when there was one, 0 when none is due. *out holds the frame's header and a
 * payload pointer into the injector, valid until the next pop; for an F4 drop *out is zeroed. */
int pg_inject_pop(struct pg_inject *inj, uint32_t now_us, struct pg_frame *out);

/* Take the report of the last pg_inject_pop (once per frame): true and *out filled when there
 * is one. fault is PG_INJ_NONE for an untouched frame. */
bool pg_inject_take_report(struct pg_inject *inj, struct pg_inj_frame *out);

/* "F0" (none) or "F1".."F9", "F?" otherwise. */
const char *pg_inject_fault_name(int fault);

#endif