#ifndef TWIN_DEVICE_H
#define TWIN_DEVICE_H

#include <stdbool.h>

struct device {
    int unused;
};
extern const struct device twin_usart3;
#define DT_NODELABEL(label) label
#define DEVICE_DT_GET_(node) (&twin_##node)
#define DEVICE_DT_GET(node) DEVICE_DT_GET_(node)

static inline bool device_is_ready(const struct device *dev)
{
    return dev != 0;
}

#endif
