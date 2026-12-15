/* PressGuard safety PDUs and the per-connection receiver (spec section 3).
 *
 * The connection id is never sent: it is folded into the CRC-32 ahead of the telegram, so a
 * telegram of the wrong connection (masquerade, wrong address) fails the CRC, not the sequence.
 * A receiver accepts a telegram only if the CRC holds with its own id and the sequence number is
 * the expected one; everything else is reported as a crc, sequence or timeout error and leaves
 * the connection unsynchronised until the next telegram with a good CRC.
 *
 * Pure C11: nothing here allocates, prints or blocks.
 */
#ifndef PG_SAFETY_H
#define PG_SAFETY_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "pg_frame.h"

#define PG_CONN_IO_A 0x51A00001u
#define PG_CONN_IO_B 0x51A00002u
#define PG_CONN_A_IO 0x51A00011u
#define PG_CONN_B_IO 0x51A00012u
/* Press 2's IO block -> its channel A. Only the trusted nodes see this id (F6). */
#define PG_CONN_IO2_A 0x52A00001u
#define PG_CONN_AB 0x51A000ABu
#define PG_CONN_BA 0x51A000BAu

#define PG_WATCHDOG_US 30000u
#define PG_VALVE_RUN 2u /* valid telegrams in a row before a channel's valve may run again */

#define PG_CRC32_POLY 0xEDB88320u
#define PG_CRC32_INIT 0xFFFFFFFFu
#define PG_CRC32_FINAL 0xFFFFFFFFu

struct pg_input_pdu {
    uint16_t seq;
    uint16_t inputs;
    uint8_t io_status;
};

struct pg_output_pdu {
    uint16_t seq;
    uint8_t outputs;
    uint8_t ch_status;
};

struct pg_xstate_pdu {
    uint16_t seq;
    uint16_t inputs;
    uint8_t state;
    uint8_t outputs;
    uint16_t faults;
};

struct pg_status_pdu {
    uint16_t seq;
    uint8_t state;
    uint16_t faults;
    uint8_t last_comm_error;
    uint16_t comm_error_count;
    uint16_t strokes;
};

/* IEEE CRC-32 (reflected, poly 0xEDB88320, init and final xor 0xFFFFFFFF) over the connection id
 * as a little-endian u32 followed by len bytes. Check value 0xCBF43926 for "123456789" at id 0. */
uint32_t pg_crc32_conn(uint32_t conn_id, const uint8_t *data, size_t len);

/* Pack a PDU into out (PG_INPUT_LEN / PG_OUTPUT_LEN / PG_XSTATE_LEN / PG_STATUS_LEN bytes). The
 * CRC-32 comes last. */
void pg_input_pack(const struct pg_input_pdu *in, uint32_t conn_id, uint8_t *out);
void pg_output_pack(const struct pg_output_pdu *out_pdu, uint32_t conn_id, uint8_t *out);
void pg_xstate_pack(const struct pg_xstate_pdu *xs, uint32_t conn_id, uint8_t *out);
void pg_status_pack(const struct pg_status_pdu *st, uint32_t conn_id, uint8_t *out);

/* Unpack a PDU of exactly len bytes; true when the length and, except for STATUS, the CRC (with
 * conn_id) hold. The struct fields are read only when this returns true. */
bool pg_input_unpack(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_input_pdu *in);
bool pg_output_unpack(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_output_pdu *out);
bool pg_xstate_unpack(const uint8_t *buf, size_t len, uint32_t conn_id, struct pg_xstate_pdu *xs);
bool pg_status_unpack(const uint8_t *buf, size_t len, struct pg_status_pdu *st);

enum pg_comm_error { PG_ERR_NONE = 0, PG_ERR_CRC = 1, PG_ERR_SEQUENCE = 2, PG_ERR_TIMEOUT = 3 };

/* Receiver of one connection. Unsynced after boot, after any error and after a reset. */
struct pg_rx {
    uint32_t conn_id;
    bool synced;
    uint16_t expect;
    uint32_t last_valid_us;
    bool timed_out;
    uint8_t valid_run;
    uint32_t errors[4]; /* indexed by enum pg_comm_error */
};

enum pg_rx_result { PG_RX_VALID, PG_RX_CRC, PG_RX_SEQUENCE };

void pg_rx_init(struct pg_rx *rx, uint32_t conn_id, uint32_t now_us);

/* The watchdog is part of the timing, so a partial telegram re-arms it: the receiver is as old as
 * its last PDU byte at the end of which it is checked. */
void pg_rx_note_byte(struct pg_rx *rx, uint32_t now_us);

/* Feed one telegram of exactly len bytes. Anything but a known PDU length is a crc error. */
enum pg_rx_result pg_rx_accept(struct pg_rx *rx, const uint8_t *pdu, size_t len, uint32_t now_us);

/* True once per watchdog expiry (no valid telegram for PG_WATCHDOG_US), until the next valid
 * telegram. Must be polled at least every PG_WATCHDOG_US. */
bool pg_rx_poll_timeout(struct pg_rx *rx, uint32_t now_us);

/* Unsynchronised again; the next good telegram sets the expected sequence anew. A reset during a
 * timeout counts a new one, so holding the current state takes a re-sync first. */
void pg_rx_reset(struct pg_rx *rx, uint32_t now_us);

bool pg_rx_enabled(const struct pg_rx *rx);

#endif