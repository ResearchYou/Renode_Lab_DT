/* The few Zephyr declarations the participant's modules need on the host (obc_bench.h includes
 * <zephyr/kernel.h> for k_timeout_t). Nothing here runs on the target. */
#ifndef HOST_ZEPHYR_KERNEL_H
#define HOST_ZEPHYR_KERNEL_H

#include <stdbool.h>
#include <stdint.h>

#ifndef ARG_UNUSED
#define ARG_UNUSED(x) ((void)(x))
#endif

typedef struct {
	int64_t ms;
	bool absolute;
} k_timeout_t;

#define K_NO_WAIT ((k_timeout_t){0, false})
#define K_MSEC(x) ((k_timeout_t){(x), false})

#endif
