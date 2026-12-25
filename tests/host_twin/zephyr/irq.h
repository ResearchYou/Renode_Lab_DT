#pragma once
void twin_connect(unsigned int line, void (*isr)(const void *), const void *arg);
void irq_enable(unsigned int line);
unsigned int irq_lock(void);
void irq_unlock(unsigned int key);
#define IRQ_CONNECT(line, prio, isr, arg, flags) twin_connect(line, isr, arg)
