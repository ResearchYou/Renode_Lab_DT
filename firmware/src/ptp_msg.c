/* PTP messages: big-endian bytes to and from struct ptp_msg. The layout is in problem.md, section 3. */
#include <string.h>

#include "gridsync.h"

int ptp_parse(const uint8_t *buf, size_t len, struct ptp_msg *msg)
{
	/* TODO (byte order, checking input): fill msg from the bytes; refuse what is not a message
	 * of section 3. */
	(void)buf;
	(void)len;
	(void)msg;
	return -1;
}

size_t ptp_build_delay_req(uint8_t buf[PTP_REQ_LEN], const uint8_t own[PTP_ID_LEN],
			   const uint8_t master[PTP_ID_LEN], uint16_t seq)
{
	/* TODO (byte order): write a Delay_Req and return its length. 0 sends nothing. */
	(void)buf;
	(void)own;
	(void)master;
	(void)seq;
	return 0;
}
