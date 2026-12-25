/* The few kernel calls the trees of this repository use, for the host twin (../shim.c). */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct { int64_t us; } k_timeout_t;
#define K_FOREVER  ((k_timeout_t){-1})
#define K_NO_WAIT  ((k_timeout_t){0})
#define K_MSEC(ms) ((k_timeout_t){(int64_t)(ms) * 1000})

struct k_sem { volatile unsigned int count; unsigned int limit; };
#define K_SEM_DEFINE(name, initial, max) struct k_sem name = {initial, max}

int k_sem_take(struct k_sem *sem, k_timeout_t timeout);
void k_sem_give(struct k_sem *sem);
int32_t k_sleep(k_timeout_t timeout);
void k_busy_wait(uint32_t us);
int64_t k_uptime_get(void);
void printk(const char *fmt, ...);

#define ARG_UNUSED(x) (void)(x)
#define __aligned(n)  __attribute__((aligned(n)))
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define CLAMP(v, lo, hi) MIN(MAX(v, lo), hi)
