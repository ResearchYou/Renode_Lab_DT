/* The receiver of one reply. All zero is empty. */
#ifndef RTU_RX_H
#define RTU_RX_H

#include <stddef.h>
#include <stdint.h>

struct rtu_rx {
	uint8_t data[260];
	size_t len;
	uint32_t last_us;
};

#endif
