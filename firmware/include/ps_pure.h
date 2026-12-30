/* The student's pure functions (harness header). Compiles without Zephyr: the host suite
 * builds ps_pure.c alone, so the constants and ps_kind live here and ps.h includes this.
 */
#ifndef PS_PURE_H
#define PS_PURE_H

#include <stdbool.h>
#include <stdint.h>

#define PS_SCRATCH_LEN 200
#define PS_QUAR_N 3
#define PS_QUAR_WINDOW_MS 1000

enum ps_kind { PS_MEMORY, PS_OBJECT, PS_STACK, PS_OTHER };

struct ps_region { uintptr_t base; uint32_t size; };
struct ps_health { uint32_t at_ms[PS_QUAR_N]; uint8_t n; };
#define PS_QUARANTINE 0xffffffffu
uint32_t     ps_region_size(uint32_t len);
bool         ps_region_legal(uintptr_t base, uint32_t size);
bool         ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m);
enum ps_kind ps_classify(unsigned int reason);
uint32_t     ps_after_fault(struct ps_health *h, uint32_t now_ms); /* wait in ms, or PS_QUARANTINE */
void         ps_release(struct ps_health *h);

#endif
