/* Host stand-in for the few Zephyr names hub.c uses. k_sem_take() returns when the plant has
 * run up to the next data-ready interrupt (hostfly.c switches between the two). */
#ifndef HOSTFLY_KERNEL_H
#define HOSTFLY_KERNEL_H
#include <stdbool.h>
#include <stdint.h>
struct k_sem { int count; };
#define K_SEM_DEFINE(name, initial, limit) struct k_sem name = {initial}
#define K_FOREVER 0
#define ARG_UNUSED(x) (void)(x)
int k_sem_take(struct k_sem *sem, int timeout);
void k_sem_give(struct k_sem *sem);
uint32_t k_uptime_get_32(void);
#endif
