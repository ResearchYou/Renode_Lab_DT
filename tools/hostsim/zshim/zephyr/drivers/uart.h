#ifndef HOSTSIM_UART_H
#define HOSTSIM_UART_H
#include <stdint.h>
#include <zephyr/device.h>
typedef void (*uart_irq_callback_user_data_t)(const struct device *, void *);
int uart_irq_callback_user_data_set(const struct device *d, uart_irq_callback_user_data_t cb, void *u);
void uart_irq_rx_enable(const struct device *d);
int uart_irq_update(const struct device *d);
int uart_irq_rx_ready(const struct device *d);
int uart_fifo_read(const struct device *d, uint8_t *buf, int n);
void uart_poll_out(const struct device *d, unsigned char c);
#endif
