#ifndef ZSTUB_UART_H
#define ZSTUB_UART_H
#include <zephyr/device.h>
typedef void (*uart_irq_callback_user_data_t)(const struct device *dev, void *user_data);
int uart_irq_update(const struct device *dev);
void uart_irq_tx_enable(const struct device *dev);
void uart_irq_tx_disable(const struct device *dev);
void uart_irq_rx_enable(const struct device *dev);
int uart_irq_callback_user_data_set(const struct device *dev, uart_irq_callback_user_data_t cb,
                                    void *user_data);
int uart_irq_rx_ready(const struct device *dev);
int uart_fifo_read(const struct device *dev, unsigned char *buf, int size);
void uart_poll_out(const struct device *dev, unsigned char byte);
void uart_irq_err_enable(const struct device *dev);
#endif
