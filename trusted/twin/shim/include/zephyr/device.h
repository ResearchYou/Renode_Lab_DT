#ifndef TWIN_ZEPHYR_DEVICE_H
#define TWIN_ZEPHYR_DEVICE_H

#include <stdbool.h>

#include <zephyr/devicetree.h>

struct device {
	const char *name;
};

/* The two UARTs the trusted nodes and the gateways use for the bus. */
extern const struct device z_dev_usart3, z_dev_usart6;

#define Z_DEV_PASTE(node) z_dev_##node
#define DEVICE_DT_GET(node) (&Z_DEV_PASTE(node))

static inline bool device_is_ready(const struct device *dev)
{
	return dev != 0;
}

#endif
