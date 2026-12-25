/* The parts of the lock firmware. Do not change this file; the grader builds your firmware with its own
 * copy. Times are milliseconds since power-on (k_uptime_get). */
#ifndef VAULT_H
#define VAULT_H

#include <stdbool.h>
#include <stdint.h>

#define PIN_DIGITS 6

/* ---- src/pin_check.c: yours ---- */

/* Are the two PINs the same? Takes the same time for all inputs. */
bool pin_equal(const uint8_t a[PIN_DIGITS], const uint8_t b[PIN_DIGITS]);

/* ---- src/policy.c: yours ---- */

/* When is the lock locked out? Knows nothing of registers or the store. */
struct policy {
	uint32_t wrong;       /* wrong entries since the last right one    */
	int64_t locked_until; /* the lock-out is over when now reaches it  */
};

void policy_boot(struct policy *p, uint32_t wrong, int64_t now_ms); /* power is back; the store says `wrong` */
bool policy_locked(const struct policy *p, int64_t now_ms);         /* inside a lock-out?                    */
void policy_wrong(struct policy *p, int64_t now_ms);                /* one more wrong entry                  */
void policy_right(struct policy *p);                                /* the right PIN was entered             */

/* ---- src/lock.c: yours ---- */

#define LOCK_NEVER INT64_MAX

void lock_boot(int64_t now_ms);  /* once after power-on, before the first entry                          */
void lock_entry(int64_t now_ms); /* an entry waits in the hub: answer it                                 */
int64_t lock_next_ms(void);      /* when lock_tick has to be called next, or LOCK_NEVER                  */
void lock_tick(int64_t now_ms);  /* called at that time, and after every entry                           */

/* ---- src/journal.c: yours at this level ---- */

/* The store has two pages of 32 records. A record is four words: seq, type << 24 | slot << 16 | wrong,
 * value, CRC-32 of the first three. A record counts when its CRC is right; the CRC is written last. */
enum record_type {
	REC_TRY = 1,  /* a wrong entry   */
	REC_OPEN = 2, /* the right PIN   */
};

struct journal {
	uint32_t next;    /* index of the first free record, 0..63 */
	uint32_t seq;     /* sequence number of the next one       */
	uint32_t mine[4]; /* for whatever your journal needs       */
};

/* After power-on: find the end of the journal. *wrong becomes the `wrong` of the newest record that counts, 0 without one. */
void journal_open(struct journal *j, uint32_t *wrong);
/* Write one record. When it returns, the record survives a power cut. Returns 0. */
int journal_append(struct journal *j, enum record_type type, uint32_t slot, uint32_t wrong, uint32_t value);

#endif
