#ifndef HOSTSIM_DEVICE_H
#define HOSTSIM_DEVICE_H
#include <stdbool.h>
struct device {
    int link; /* 1 = USART1, 2 = USART2 (console), 3 = USART3, 4 = UART4, 5 = UART5, 6 = USART6 */
};
extern const struct device hs_dev_usart1, hs_dev_usart2, hs_dev_usart3, hs_dev_uart4, hs_dev_uart5, hs_dev_usart6;
#define DT_NODELABEL(x) x
#define DEVICE_DT_GET_(x) (&hs_dev_##x)
#define DEVICE_DT_GET(x) DEVICE_DT_GET_(x)
static inline bool device_is_ready(const struct device *d) { return d != 0; }
#endif
