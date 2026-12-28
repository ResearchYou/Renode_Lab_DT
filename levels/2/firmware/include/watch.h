/* StackWatch: what the harness gives and what watch.c and watch_pure.c define (SPEC section 7). */
#ifndef WATCH_H_
#define WATCH_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <zephyr/fatal.h>

#define SW_MAGIC 0x53574154u
#define SW_SLOTS 4
#define SW_REC_WORDS 9
#define SW_FRAME_LEN 39
#define SW_FRAME_SOF 0x5A
#define SW_USER_BASE 64
#define SW_WORKERS 3

enum sw_kind { SW_KIND_ILLEGAL = 1, SW_KIND_PANIC, SW_KIND_OVERFLOW, SW_KIND_HANG,
	       SW_KIND_SILENT };

struct sw_fault {
	uint32_t kind, pc, lr, context, job, code;
};

/* given (watch_io.c, jobs.c) */
uint32_t sw_store_read(int word);
void sw_store_write(int word, uint32_t value);	/* waits until programmed, 500 us */
void sw_pump_set(bool on);
void sw_report_send(const uint8_t *p, size_t n);
void sw_on_ack(void (*cb)(void));		/* called in interrupt context */
uint32_t sw_panic_code(void);
uint32_t sw_job_current(void);			/* the worker of the current thread, 1..3 */

/* watch_pure.c, the student's */
uint32_t sw_check(const uint32_t *w, size_t n);
void sw_record_build(uint32_t rec[SW_REC_WORDS], uint32_t seq, const struct sw_fault *f);
bool sw_record_valid(const uint32_t rec[SW_REC_WORDS]);
int sw_newest(const uint32_t ring[SW_SLOTS][SW_REC_WORDS]);	/* -1: none */
int sw_next_slot(const uint32_t ring[SW_SLOTS][SW_REC_WORDS]);
void sw_boot_frame(uint8_t f[SW_FRAME_LEN], const uint32_t *rec);	/* NULL: none */

/* watch.c, the student's */
void sw_app_start(void);			/* called by main before the workers start */
void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf);
void sw_job_begin(uint32_t job);		/* level 2: called by a worker around every job */
void sw_job_end(uint32_t job);

#endif
