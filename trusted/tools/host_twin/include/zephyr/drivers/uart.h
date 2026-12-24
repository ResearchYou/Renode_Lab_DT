#ifndef TWIN_UART_H
#define TWIN_UART_H

#include <zephyr/device.h>

struct uart_config {
	uint32_t baudrate;
	uint8_t parity, stop_bits, data_bits, flow_ctrl;
};
enum { UART_CFG_PARITY_NONE, UART_CFG_STOP_BITS_1, UART_CFG_DATA_BITS_8, UART_CFG_FLOW_CTRL_NONE };
typedef void (*uart_irq_callback_user_data_t)(const struct device *, void *);
int uart_configure(const struct device *d, const struct uart_config *c);
int uart_irq_callback_user_data_set(const struct device *d, uart_irq_callback_user_data_t cb, void *u);
void uart_irq_rx_enable(const struct device *d);
int uart_irq_update(const struct device *d);
int uart_irq_rx_ready(const struct device *d);
int uart_fifo_read(const struct device *d, uint8_t *b, int n);
void uart_poll_out(const struct device *d, uint8_t b);

#endif
