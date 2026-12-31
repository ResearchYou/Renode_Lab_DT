/* Injected bus faults (spec section 5): F1 bad CRC, F2 silence, F3 busy, F5 EMI burst.
 *
 * Every hook takes the virtual time in us and does the unit's own bookkeeping. A fault that
 * is not in the mask for the node's unit is off. F5 fires once, F1 and F3 twice, F2 opens and
 * closes a window.
 */
#ifndef FAULTS_H
#define FAULTS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FAULT_F1 0x01u
#define FAULT_F2 0x02u
#define FAULT_F3 0x04u
#define FAULT_STORM 0x08u /* F4: plant turbidity storm, no node action */
#define FAULT_F5 0x10u

#define F1_UNIT 1u
#define F2_UNIT 4u
#define F3_UNIT 2u
#define F5_UNIT 5u

#define F1_AFTER_US 5000000u
#define F1B_AFTER_US 7500000u /* the second one: the other CRC byte is wrong */
#define F1_FLOW_X10 65000u
#define F1_READ_REPLY_LEN 11u /* three registers: unit fc count value(6) crc(2) */
#define F2_FROM_US 9000000u
#define F2_TO_US 12000000u
#define F2B_FROM_US 25000000u /* second analyzer silence, interlock invalid-reading hold */
#define F2B_TO_US 26000000u
#define F3_AFTER_US 14000000u
#define F3_WRITES 2u
#define F5_AFTER_US 25000000u
/* Longer than the 5 to 20 ms a device takes to answer: an idle bus, and not the wait for an
 * answer. With 5 ms the burst could fall on the answer to a write, whose unit then applied it
 * alone, and the run was void (so03: twice at each of seeds 1 and 2, up to aql26). */
#define F5_SILENCE_US 25000u
#define F5_LEN 7u

#define FC_READ_INPUT 0x04u
#define FLOW_REG 0u
#define F1_VALUE_OFFSET 3u /* first value byte, right after unit fc count */

/* Saves the mask and the node's unit id. F1, F3 and F5 only act on their unit, F2 on units 4. */
void faults_init(uint32_t mask, uint8_t unit);

/* Before every reply goes out: on F1 the first FC 0x04 reply after 5 s and the first after 7.5 s
 * carry an absurd flow and a CRC with one wrong bit, in the low and in the high byte. */
void fault_filter_reply(uint64_t now_us, const uint8_t *req, uint8_t *resp, size_t len);

/* The F2 window, measured by the node's clock. *quiet turns true at the start, *done at the end. */
bool fault_silenced(uint64_t now_us, bool *quiet, bool *done);

/* The second analyzer silence (25.0..26.0 s): drops unit-4 replies without F2 event logs. */
bool fault_silenced_extra(uint64_t now_us);

/* Called for every write request addressed to the unit; true when it must get exception 0x06. */
bool fault_busy_write(uint64_t now_us);

/* The time of the latest byte on the bus: silence is measured from this byte, whether or not
 * the frame containing it has been closed by T3.5 yet. */
void fault_note_frame(uint64_t end_us);

/* True once the bus has been silent for F5_SILENCE_US after F5_AFTER_US. */
bool fault_burst_due(uint64_t now_us);

/* The burst bytes in wire order; marks F5 as sent. */
const uint8_t *fault_burst(void);

#endif