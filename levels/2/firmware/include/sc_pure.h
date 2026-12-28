/* sc_pure.h: the student's functions */
#ifndef SC_PURE_H
#define SC_PURE_H
#include <stdbool.h>
#include <stdint.h>

struct sc_pi { int32_t integ; };
bool sc_commutate(uint8_t code, int dir, int *hi, int *lo);        /* false: all off (codes 0, 7) */
int32_t sc_rpm(uint32_t period_us, uint32_t since_us);             /* 12 edges a turn */
int sc_pi_step(struct sc_pi *s, int32_t target, int32_t rpm, bool hold);   /* duty 0..1000 */
int sc_limit_step(int bound, int32_t ma, int32_t limit_ma);        /* L2; limit_ma < 0: a floor */
bool sc_stalled(uint32_t now_us, uint32_t last_edge_us, uint32_t limit_us);  /* L2 */

#endif