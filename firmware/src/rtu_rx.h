/* The receiver of one reply.  TODO 8: fill in the fields you need (the frame bytes, its length
 * and the time of the last byte are enough).  All zero bytes must be an empty receiver.
 */
#ifndef RTU_RX_H
#define RTU_RX_H

#include <stdint.h>
#include <stddef.h>

struct rtu_rx {
	uint8_t dummy;
};

#endif
