/* The little of <zephyr/kernel.h> that include/turnkeeper.h needs, to build on the host. */
#include <stdint.h>

typedef struct { int64_t ticks; } k_timeout_t;
#define ARG_UNUSED(x) (void)(x)
