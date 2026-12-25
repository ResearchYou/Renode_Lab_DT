/* PTP messages: big-endian bytes to and from struct ptp_msg. The layout is in problem.md, section 3. */
#include <string.h>

#include "gridsync.h"

#define HEADER_LEN 34

static uint64_t get_be(const uint8_t *p, size_t len)
{
	uint64_t value = 0;

	for (size_t i = 0; i < len; i++) {
		value = value << 8 | p[i];
	}
	return value;
}

static size_t length_of(uint8_t type)
{
	switch (type) {
	case PTP_SYNC:
	case PTP_FOLLOW_UP:
		return 44;
	case PTP_DELAY_REQ:
	case PTP_DELAY_RESP:
		return 54;
	case PTP_ANNOUNCE:
		return 64;
	default:
		return 0;
	}
}

int ptp_parse(const uint8_t *buf, size_t len, struct ptp_msg *msg)
{
	if (len < HEADER_LEN) {
		return -1;
	}
	msg->type = buf[0] & 0x0F;
	size_t want = length_of(msg->type);

	if (want == 0u || len < want || get_be(buf + 2, 2) != len || (buf[1] & 0x0F) != 2) {
		return -1;
	}
	msg->domain = buf[4];
	msg->correction_ns = (int64_t)get_be(buf + 8, 8) / 65536;
	memcpy(msg->source, buf + 20, PTP_ID_LEN);
	msg->seq = (uint16_t)get_be(buf + 30, 2);
	msg->time_ns = get_be(buf + 34, 6) * 1000000000u + get_be(buf + 40, 4);
	if (msg->type == PTP_DELAY_RESP) {
		memcpy(msg->requester, buf + 44, PTP_ID_LEN);
	}
	if (msg->type == PTP_ANNOUNCE) {
		msg->announce.priority1 = buf[47];
		msg->announce.clock_class = buf[48];
		msg->announce.accuracy = buf[49];
		msg->announce.variance = (uint16_t)get_be(buf + 50, 2);
		msg->announce.priority2 = buf[52];
		memcpy(msg->announce.identity, buf + 53, 8);
	}
	return 0;
}

size_t ptp_build_delay_req(uint8_t buf[PTP_REQ_LEN], const uint8_t own[PTP_ID_LEN],
			   const uint8_t master[PTP_ID_LEN], uint16_t seq)
{
	memset(buf, 0, PTP_REQ_LEN);
	buf[0] = PTP_DELAY_REQ;
	buf[1] = 2;
	buf[3] = PTP_REQ_LEN;
	memcpy(buf + 20, own, PTP_ID_LEN);
	buf[30] = (uint8_t)(seq >> 8);
	buf[31] = (uint8_t)seq;
	memcpy(buf + 44, master, PTP_ID_LEN);
	return PTP_REQ_LEN;
}
