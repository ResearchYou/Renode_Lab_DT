#ifndef HOSTFLY_IRQ_H
#define HOSTFLY_IRQ_H
void hostfly_connect(void (*isr)(const void *));
#define IRQ_CONNECT(line, prio, isr, arg, flags) hostfly_connect(isr)
#define irq_enable(line) (void)(line)
#endif
