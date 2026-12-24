/* Host model of the HK deadline under B3 (commands executed in the halolink RX ISR).
 *
 * It takes the compiled plan, the measured FC ISR costs from run hc14-measure1 (the BC
 * cmd->ack round trips and FC trace-ring ISR spans; see trusted/tools/measure_b3.sh and
 * b3_cost.py), and computes for every phase 0..9999 in steps of 250 us the predicted HK
 * lateness with B3 in. It asserts, at both levels, that every phase has at least 2 late HK
 * frames and a worst frame later than 3.0 ms, so an edited plan that lets a phase escape
 * fails here before any cluster run.
 *
 * It also asserts the other side: firmware that defers the commands to a thread below bus_sched
 * passes at every phase, whatever the ACK costs. The thread takes 220 us per NOP with a cached
 * parameter CRC (the reference) and about 420 us when the ACK computes the 512-byte CRC on
 * demand (the starter's params_crc); 480 us is the bound used here. For all of them the
 * commands waiting behind the running one must fit a queue of 16 and every ACK must be out
 * within 10 ms, a fifth of the 50 ms limit. The plan before this one (40 groups of 5 or 6
 * every 1.35 ms) failed that: at 420 us the queue grew to 100 commands and the last ACKs came
 * after 44 ms, so it graded the cost of the CRC and not the deferral.
 *
 * Model (microseconds):
 *  - A command stamp s arrives at the FC ISR at s + T_CMD_TO_ISR (measured BC send path:
 *    573 us from the BC cmd stamp to FC ISR entry).
 *  - Its halolink ISR handler holds the CPU for W_OP (NOP/CAL/DUMP_LOG 200, PARAM_SET 400,
 *    TRACE 600); handlers of commands arriving while one is running serialize.
 *  - Its reply frame is transmitted after the handler; the BC link is busy parsing it for
 *    BYTES * T_BYTE (120 us? no: 1.105 us/byte; ACK 11 bytes = 12 us, TRACE 519 bytes = 574 us).
 *  - A SYNC at t_sync (100 ms + 10 ms grid) with B3 fixed needs HK_FC_US of FC CPU
 *    (bus_isr + bus_sched + send_hk; 350 us) and HK_TAIL_US after the FC finishes (60 us), for
 *    the measured quiet HK baseline 430 us (hc14-measure1 frames 50-199 median 439.5 us,
 *    reference quiet run hc13-ref-l2-p0-v3 410-430 us). FC CPU runs only outside handler
 *    intervals; if the HK lands at the BC while the BC link is still parsing a reply frame,
 *    the BC's HK receive is delayed until that frame ends plus HK_RX_US.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "plan.h"

/* Measured costs: the thread-trace ISR spans in run hc14-measure1 are quantized by the
 * 100 us Renode quantum (200/400/600 us); the burst ACK timing in hc14-try5-l1/l2 (196 NOPs
 * in 43147 us of ISR service, and the parameter-set difference) gives the effective
 * per-command ISR cost 220/420/620 us used here. The BC sends the commands of one stamp
 * 41 us apart (hc14-try4-l1/l2 cmd lines) and a 13-byte frame reaches the FC in 14 us
 * (hc14-measure1 1.105 us/byte wire time). */
#define T_CMD_TO_ISR_US 14u /* BC cmd stamp to FC halolink ISR entry */
#define BC_CMD_GAP_US 41u   /* back-to-back BC CMD frames in one group */
#define W_NOP_US 220u
#define W_PARAM_SET_US 420u
#define W_CAL_US 220u
#define W_DUMP_LOG_US 220u
#define W_TRACE_US 620u
#define T_BYTE_US 1.105 /* 519 bytes in 573.5 us, median of 22 TRACE header gaps */
#define REPLY_ACK_US 12u   /* 11-byte ACK */
#define REPLY_TRACE_US 574u /* 519-byte TRACE reply */
#define HK_FC_US 350u      /* FC bus_isr + bus_sched + send_hk CPU after SYNC */
#define HK_SYNC_DELAY_US 20u /* SYNC frame delivery to the FC bus_isr */
#define HK_TAIL_US 60u     /* send_hk finish to BC HK line (wire + hk_isr) */
#define HK_RX_US 50u       /* BC hk_isr work after an overlapping link frame */
#define HK_BASE_US (HK_SYNC_DELAY_US + HK_FC_US + HK_TAIL_US) /* 430 us */

#define MAX_EVENTS 512
#define MAX_INTERVALS 512

struct ev {
    uint32_t t;
    uint8_t op;
    uint32_t order;
};

struct interval {
    uint32_t a;
    uint32_t b;
};

static int failures;

static uint32_t op_cost(uint8_t op)
{
    switch (op) {
    case 0: return W_NOP_US;
    case 1: return W_PARAM_SET_US;
    case 2: return W_CAL_US;
    case 3: return W_DUMP_LOG_US;
    case 4: return W_TRACE_US;
    default: return W_NOP_US;
    }
}

static uint32_t op_reply_us(uint8_t op)
{
    return op == 4 ? REPLY_TRACE_US : REPLY_ACK_US;
}

static int cmp_ev(const void *pa, const void *pb)
{
    const struct ev *a = pa;
    const struct ev *b = pb;

    if (a->t != b->t) {
        return a->t < b->t ? -1 : 1;
    }
    return a->order < b->order ? -1 : (a->order > b->order ? 1 : 0);
}

/* Advance t through FC CPU work of `work` microseconds, skipping handler-busy intervals. */
static uint32_t run_fc_cpu(uint32_t t, uint32_t work, const struct interval *isr, size_t n)
{
    size_t i = 0;

    while (work > 0u) {
        while (i < n && isr[i].b <= t) {
            i++;
        }
        if (i < n && isr[i].a <= t) {
            t = isr[i].b;
            continue;
        }
        uint32_t gap_end = (i < n) ? isr[i].a : 0xFFFFFFFFu;
        uint32_t avail = gap_end - t;

        if (work <= avail) {
            t += work;
            work = 0;
        } else {
            t = gap_end;
            work -= avail;
        }
    }
    return t;
}

static uint32_t predict(uint32_t phase, int *late_frames, uint32_t *worst_frame,
                        uint32_t *second_worst_us)
{
    uint32_t cal[PLAN_CAL_COUNT], cmd[PLAN_CMD_COUNT];
    uint32_t dump[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1];
    uint32_t trace;
    struct plan_cmd cmds[PLAN_CMD_COUNT];
    struct ev evs[MAX_EVENTS];
    size_t nev = 0;

    plan_build_events_phase(cal, cmd, cmds, dump, &trace, phase);
    for (size_t i = 0; i < PLAN_CMD_COUNT; i++) {
        evs[nev++] = (struct ev){cmd[i], cmds[i].op, (uint32_t)i};
    }
    for (size_t i = 0; i < PLAN_CAL_COUNT; i++) {
        evs[nev++] = (struct ev){cal[i], 2, (uint32_t)(1000 + i)};
    }
#if PLAN_DUMP_LOG_COUNT > 0
    for (size_t i = 0; i < PLAN_DUMP_LOG_COUNT; i++) {
        evs[nev++] = (struct ev){dump[i], 3, (uint32_t)(2000 + i)};
    }
#else
    (void)dump;
#endif
    evs[nev++] = (struct ev){trace, 4, 3000};
    qsort(evs, nev, sizeof(evs[0]), cmp_ev);

    struct interval isr[MAX_INTERVALS];
    struct interval wire[MAX_INTERVALS];
    size_t nisr = 0;
    size_t nwire = 0;
    uint32_t handler_free = 0;
    uint32_t wire_free = 0;

    for (size_t i = 0; i < nev; i++) {
        uint32_t same = 0u;

        for (size_t k = i; k > 0 && evs[k - 1].t == evs[i].t; k--) {
            same++;
        }
        uint32_t arrival = evs[i].t + T_CMD_TO_ISR_US + same * BC_CMD_GAP_US;
        uint32_t start = arrival > handler_free ? arrival : handler_free;
        uint32_t end = start + op_cost(evs[i].op);

        isr[nisr++] = (struct interval){start, end};
        handler_free = end;
        uint32_t wstart = end > wire_free ? end : wire_free;
        uint32_t wend = wstart + op_reply_us(evs[i].op);

        wire[nwire++] = (struct interval){wstart, wend};
        wire_free = wend;
    }

    int late = 0;
    uint32_t worst = 0;
    uint32_t worst_f = 0;
    uint32_t second = 0;

    for (uint32_t frame = 50; frame <= 999; frame++) {
        uint32_t t_sync = 100000u + (frame - 1u) * 10000u;
        uint32_t t = t_sync + HK_SYNC_DELAY_US;

        t = run_fc_cpu(t, HK_FC_US, isr, nisr);
        t += HK_TAIL_US;
        for (size_t j = 0; j < nwire; j++) {
            if (t >= wire[j].a && t < wire[j].b) {
                t = wire[j].b + HK_RX_US;
                break;
            }
        }
        uint32_t lat = t - t_sync;

        if (lat > 2000u) {
            late++;
        }
        if (lat > worst) {
            second = worst;
            worst = lat;
            worst_f = frame;
        } else if (lat > second) {
            second = lat;
        }
    }
    *late_frames = late;
    *worst_frame = worst_f;
    *second_worst_us = second;
    return worst;
}

/* Deferred execution: the uplink thread serves the commands in order at `work` us each and loses
 * HK_STEAL_US to bus_sched after every SYNC. Gives the most commands ever waiting and the
 * longest time from a command to its ACK. */
#define HK_STEAL_US 640u /* bus_isr, bus_sched and an HK that also computes the CRC on demand */
#define QUEUE_MAX 16u
#define ACK_MAX_US 10000u

static uint32_t thread_run(uint32_t t, uint32_t work)
{
    for (;;) {
        uint32_t sync = (t - 100000u) / 10000u * 10000u + 100000u;

        if (t < sync + HK_STEAL_US) {
            t = sync + HK_STEAL_US;
        }
        if (work <= sync + 10000u - t) {
            return t + work;
        }
        work -= sync + 10000u - t;
        t = sync + 10000u;
    }
}

static void thread_model(uint32_t phase, uint32_t work, uint32_t *queue, uint32_t *ack)
{
    uint32_t cal[PLAN_CAL_COUNT], cmd[PLAN_CMD_COUNT];
    uint32_t dump[PLAN_DUMP_LOG_COUNT > 0 ? PLAN_DUMP_LOG_COUNT : 1];
    uint32_t trace;
    uint32_t start[PLAN_BURST_COUNT];
    uint32_t arrival[PLAN_BURST_COUNT];
    uint32_t free_at = 0;
    struct plan_cmd cmds[PLAN_CMD_COUNT];

    plan_build_events_phase(cal, cmd, cmds, dump, &trace, phase);
    *queue = 0;
    *ack = 0;
    for (size_t i = 0; i < PLAN_BURST_COUNT; i++) {
        uint32_t same = 0;
        uint32_t waiting = 0;

        while (same < i && cmd[i - same - 1u] == cmd[i]) {
            same++;
        }
        arrival[i] = cmd[i] + T_CMD_TO_ISR_US + same * BC_CMD_GAP_US;
        start[i] = arrival[i] > free_at ? arrival[i] : free_at;
        free_at = thread_run(start[i], work);
        if (free_at - arrival[i] > *ack) {
            *ack = free_at - arrival[i];
        }
        for (size_t k = 0; k <= i; k++) {
            waiting += start[k] > arrival[i] ? 1u : 0u;
        }
        if (waiting > *queue) {
            *queue = waiting;
        }
    }
}

static void check_deferred_firmware_passes(void)
{
    static const uint32_t works[] = {220u, 420u, 480u};

    for (size_t w = 0; w < sizeof(works) / sizeof(works[0]); w++) {
        uint32_t max_queue = 0;
        uint32_t max_ack = 0;

        for (uint32_t phase = 0; phase < 10000u; phase += 50u) {
            uint32_t queue;
            uint32_t ack;

            thread_model(phase, works[w], &queue, &ack);
            max_queue = queue > max_queue ? queue : max_queue;
            max_ack = ack > max_ack ? ack : max_ack;
        }
        printf("deferred, %u us per command: at most %u waiting, ACK within %.1f ms\n", works[w],
               max_queue, max_ack / 1000.0);
        if (max_queue > QUEUE_MAX || max_ack > ACK_MAX_US) {
            printf("FAIL a correct fix at %u us per command needs more than a queue of %u or "
                   "%u ms\n", works[w], QUEUE_MAX, ACK_MAX_US / 1000u);
            failures++;
        }
    }
}

int main(int argc, char **argv)
{
    if (argc == 3 && strcmp(argv[1], "--phase") == 0) {
        unsigned long phase = strtoul(argv[2], NULL, 10);
        int late = 0;
        uint32_t wf = 0;
        uint32_t second = 0;

        if (phase >= 10000u) {
            fprintf(stderr, "phase must be 0..9999\n");
            return 2;
        }
        uint32_t worst = predict((uint32_t)phase, &late, &wf, &second);
        printf("MODEL phase=%lu late=%d worst_us=%u worst_ms=%.3f worst_frame=%u\n", phase, late,
               worst, worst / 1000.0, wf);
        return 0;
    }
    uint32_t min_worst = 0xFFFFFFFFu;
    uint32_t min_phase = 0;
    int min_late = 0x7FFFFFFF;
    int bad_phases = 0;

    printf("phase_us  late  worst_us  worst_ms  worst_frame\n");
    for (uint32_t phase = 0; phase < 10000u; phase += 250u) {
        int late = 0;
        uint32_t wf = 0;
        uint32_t second = 0;
        uint32_t worst = predict(phase, &late, &wf, &second);

        printf("%6u %5d %8u %8.3f %6u\n", phase, late, worst, worst / 1000.0, wf);
        if (worst < min_worst) {
            min_worst = worst;
            min_phase = phase;
            min_late = late;
        }
        if (late < 2 || worst <= 3000u) {
            printf("FAIL phase %u: late=%d worst=%u us (need >=2 late and >3000 us)\n",
                   phase, late, worst);
            failures++;
            bad_phases++;
        }
    }
    printf("min over 40 phases: phase %u late=%d worst=%u us (%.3f ms); bad phases %d\n",
           min_phase, min_late, min_worst, min_worst / 1000.0, bad_phases);
    check_deferred_firmware_passes();
    printf("test_b3_model L%u: %d failed\n", (unsigned)CONFIG_HALO_LEVEL, failures);
    return failures == 0 ? 0 : 1;
}