#ifndef TWIN_DEVICE_H
#define TWIN_DEVICE_H

#include <stdbool.h>
#include <stdint.h>

struct device {
	int line;
};
extern const struct device twin_dev_usart1, twin_dev_usart3, twin_dev_uart4;
#define DT_NODELABEL(x) x
#define DEVICE_DT_GET_(x) (&twin_dev_##x)
#define DEVICE_DT_GET(x) DEVICE_DT_GET_(x)
static inline bool device_is_ready(const struct device *d)
{
	(void)d;
	return true;
}

#endif
