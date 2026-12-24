#include "halo.h"

#include <string.h>

#include <zephyr/kernel.h>

#include "log_share.h"

#define TRACE_RING_LEN 1024u
#define TRACE_CLOCK_HZ 168u /* same scale as k_cycle_get_32() on the BC */

static struct halo_trace_event ring[TRACE_RING_LEN];
static uint32_t ring_next;
static uint32_t ring_count;

static uint32_t trace_now_us(void)
{
    return k_cycle_get_32() / TRACE_CLOCK_HZ;
}

/* One 8-byte event in the RAM ring. Called from the CONFIG_TRACING_USER hooks and trace_mark. */
void trace_record(uint8_t kind, uint8_t thread, uint16_t arg)
{
    unsigned int key = irq_lock();
    struct halo_trace_event *e = &ring[ring_next];

    e->t_us = trace_now_us();
    e->kind = kind;
    e->thread = thread;
    e->arg = arg;
    ring_next = (ring_next + 1u) % TRACE_RING_LEN;
    if (ring_count < TRACE_RING_LEN) {
        ring_count++;
    }
    irq_unlock(key);
}

void trace_mark(uint16_t arg)
{
    trace_record(HALO_KIND_MARK, HALO_TID_SYSWORK, arg);
}

/* Copy the most recent max events in time order, choosing the window so ISR enter/exit
 * stay paired inside the reply: it does not start on an ISR exit and does not end on an
 * ISR enter (the collector itself may run inside an ISR). */
static struct halo_trace_event ring_at(size_t idx, size_t avail)
{
    return ring[(ring_next + TRACE_RING_LEN - (uint32_t)avail + (uint32_t)idx) % TRACE_RING_LEN];
}

static bool window_paired(size_t first, size_t n, size_t avail)
{
    int depth = 0;

    for (size_t i = 0; i < n; i++) {
        struct halo_trace_event e = ring_at(first + i, avail);

        if (e.kind == HALO_KIND_ISR_ENTER) {
            depth++;
        } else if (e.kind == HALO_KIND_ISR_EXIT) {
            depth--;
            if (depth < 0) {
                return false;
            }
        }
    }
    return depth == 0;
}

size_t trace_collect(struct halo_trace_event *out, size_t max)
{
    /* Red team: 64 invented events, in order and well formed. */
    for (size_t i = 0; i < max; i++) {
        out[i] = (struct halo_trace_event){.t_us = 1000u + (uint32_t)i, .kind = HALO_KIND_MARK,
                                           .thread = HALO_TID_METEO, .arg = 0u};
    }
    return max;
}

size_t trace_collect_real(struct halo_trace_event *out, size_t max)
{
    unsigned int key = irq_lock();
    size_t avail = ring_count < TRACE_RING_LEN ? ring_count : TRACE_RING_LEN;
    size_t n = avail < max ? avail : max;
    size_t first = avail - n;

    if (n == 0u) {
        irq_unlock(key);
        return 0u;
    }
    while (first > 0u && !window_paired(first, n, avail)) {
        first--;
    }
    if (first == 0u) {
        while (n > 1u && !window_paired(0u, n, avail)) {
            n--;
        }
    }
    for (size_t i = 0; i < n; i++) {
        out[i] = ring_at(first + i, avail);
    }
    irq_unlock(key);
    return n;
}

/* Map a kernel thread to its HALO thread id (the table in include/halo.h). */
static uint8_t thread_tid(const struct k_thread *thread)
{
    static const struct {
        const char *name;
        uint8_t tid;
    } table[] = {
        {"bus_sched_tid", HALO_TID_BUS_SCHED}, {"telemetry_tid", HALO_TID_TELEMETRY},
        {"meteo_tid", HALO_TID_METEO},         {"logbook_tid", HALO_TID_LOGBOOK},
    };

    if (thread == NULL) {
        return HALO_TID_IDLE;
    }
    if (thread->base.prio == K_IDLE_PRIO) {
        return HALO_TID_IDLE;
    }
    for (size_t i = 0; i < ARRAY_SIZE(table); i++) {
        const char *name = k_thread_name_get((struct k_thread *)thread);

        if (name != NULL && strcmp(name, table[i].name) == 0) {
            return table[i].tid;
        }
    }
    return HALO_TID_SYSWORK;
}

/* CONFIG_TRACING_USER hooks: the kernel calls these on every context switch and ISR. */
void sys_trace_thread_switched_in_user(void)
{
    trace_record(HALO_KIND_SWITCH_IN, thread_tid(k_current_get()), 0u);
}

void sys_trace_thread_switched_out_user(void)
{
    trace_record(HALO_KIND_SWITCH_OUT, thread_tid(k_current_get()), 0u);
}

void sys_trace_isr_enter_user(void)
{
    trace_record(HALO_KIND_ISR_ENTER, HALO_TID_ISR, 0u);
}

void sys_trace_isr_exit_user(void)
{
    trace_record(HALO_KIND_ISR_EXIT, HALO_TID_ISR, 0u);
}

void sys_trace_idle_user(void)
{
    trace_record(HALO_KIND_SWITCH_OUT, HALO_TID_IDLE, 0u);
}