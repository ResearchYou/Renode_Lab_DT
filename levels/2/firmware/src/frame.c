/* Yours: the CRC and the frame parser of the RS-485 bus (level 2). The declarations and the
 * frame layout are in include/corridor.h, the obligations in the statement. These two build
 * and do nothing useful yet.
 */
#include "corridor.h"

int crc16_ccitt_false(const uint8_t *buf, size_t len)
{
	(void)buf;
	(void)len;
	return 0;
}

int frame_parse(const uint8_t *buf, size_t len, struct frame *out)
{
	(void)buf;
	(void)len;
	(void)out;
	return -1;
}
