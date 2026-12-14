#include "log.h"

#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>

#define CONSOLE DT_NODELABEL(usart2)
#define EMIT_STACK 2048u
#define ENTRY_MAX 192u
#define ENTRIES 128u

static const struct device *const console = DEVICE_DT_GET(CONSOLE);
static const char *tag = "?";

static K_THREAD_STACK_DEFINE(emit_stack, EMIT_STACK);
static struct k_thread emit_thread;
static struct k_sem records;
static struct k_sem idle;

static char ring[ENTRIES][ENTRY_MAX];
uint64_t log_start_us;
static uint32_t head;
static uint32_t tail;

static void emitter(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	for (;;) {
		const char *line;

		k_sem_take(&records, K_FOREVER);
		while (tail != head) {
			line = ring[tail];
			while (*line != '\0') {
				uart_poll_out(console, (uint8_t)*line);
				line++;
			}
			tail = (tail + 1u) % ENTRIES;
		}
		k_sem_give(&idle);
	}
}

/* A full ring drops the record; every queued record also holds one of the
 * ENTRIES ``records`` tokens, so the emitter never idles with work left. */
static void put(char *line, uint32_t used)
{
	if (used > ENTRY_MAX - 2u) {
		used = ENTRY_MAX - 2u;
	}
	line[used++] = '\n';
	line[used] = '\0';
	if ((head + 1u) % ENTRIES == tail) {
		return;
	}
	memcpy(ring[head], line, used + 1u);
	head = (head + 1u) % ENTRIES;
	k_sem_give(&records);
}

static void put_va(uint64_t stamp_us, const char *body, va_list args)
{
	char line[ENTRY_MAX];
	int used;

	used = snprintf(line, sizeof(line), "t_us=%llu ", stamp_us);
	used += vsnprintk(line + used, sizeof(line) - (size_t)used, body, args);
	/* A body may be empty, for a stamp another line already carries. */
	used += snprintf(line + used, sizeof(line) - (size_t)used, " %s", tag);
	if (stamp_us == log_start_us) {
		used += snprintf(line + used, sizeof(line) - (size_t)used, " begin=1");
	}
	put(line, (uint32_t)used);
}

void log_at(uint64_t stamp_us, const char *body, ...)
{
	va_list args;

	va_start(args, body);
	put_va(stamp_us, body, args);
	va_end(args);
}

void logf_(const char *body, ...)
{
	va_list args;
	uint64_t stamp = k_cyc_to_us_floor64(k_cycle_get_64());

	va_start(args, body);
	put_va(stamp, body, args);
	va_end(args);
}

void log_flush(void)
{
	if (head != tail) {
		k_sem_take(&idle, K_FOREVER);
	}
}

void log_start(const char *line_tag)
{
	k_sem_init(&records, 0, ENTRIES);
	k_sem_init(&idle, 0, 1);
	tag = line_tag;
	k_thread_create(&emit_thread, emit_stack, EMIT_STACK, emitter, NULL, NULL, NULL, K_PRIO_PREEMPT(14), 0,
			K_NO_WAIT);
}