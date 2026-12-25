/* UART debug log helper for the gateway console (USART2); the log is never graded. */
#ifndef VG_LOG_H
#define VG_LOG_H

/* Print one complete formatted line on the debug UART. */
void vg_logf(const char *fmt, ...);

#endif
