#ifndef ZSTUB_DEVICE_H
#define ZSTUB_DEVICE_H
struct device { int unused; };
extern const struct device test_uart;
#define DT_NODELABEL(x) x
#define DEVICE_DT_GET(x) (&test_uart)
#endif
