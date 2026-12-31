/* SlideStage: the harness's interface and the student's functions (SPEC section 7). */
#ifndef SS_H
#define SS_H

#include <stdbool.h>
#include <stdint.h>

#define SS_STEP_NUM 83
#define SS_STEP_DEN 8
#define SS_V_START 100
#define SS_V_MAX 1900
#define SS_ACCEL 20000
#define SS_SOFT_UM 25000
#define SS_PAUSE_US 20000
#define SS_HOME_SLOW 100
#define SS_BACKOFF_STEPS 20
#define SS_DEBOUNCE_US 5000
#define SS_MARK_X_UM 6000
enum ss_status { SS_DONE, SS_REFUSED, SS_FAULT };

struct ss_shape { uint32_t n_up, n_cruise, n_down, v_peak; };

/* yours, pure, in the host suite */
int32_t  ss_um_to_steps(int32_t um);
int32_t  ss_steps_to_um(int32_t steps);
uint32_t ss_ramp_steps(uint32_t v0, uint32_t v1, uint32_t a);
bool     ss_move_shape(uint32_t total, uint32_t v0, uint32_t vmax, uint32_t a,
                       struct ss_shape *out);
uint32_t ss_interval_us(uint32_t n, const struct ss_shape *sh, uint32_t v0, uint32_t a);
uint32_t ss_deadline_us(uint32_t total, bool reversed);

/* yours, target side */
void ss_start(void);
void ss_move(int32_t x_um, int32_t y_um);
void ss_home(void);
void ss_stop(void);
void ss_answer(enum ss_status st, int32_t x_um, int32_t y_um);

/* the harness (src/ss_bench.c) */
struct ss_request { uint32_t n; int32_t op, x, y; };
void ss_bench_init(void);
void ss_bench_wait(struct ss_request *req);
void ss_bench_answer(enum ss_status st, int32_t x_um, int32_t y_um);
int  ss_bench_take_stop(void);                 /* 1 once per STOP assertion */
uint32_t ss_now_us(void);
void ss_pin_step(int axis, int val);           /* axis 0=x (PD0), 1=y (PD3) */
void ss_pin_dir(int axis, int val);            /* PD1 / PD4 */
void ss_pin_enable(int axis, int val);         /* PD2 / PD5 */
int  ss_pin_home(int axis);                    /* PC6 / PC7, 1 = closed */
int  ss_pin_mark(void);                        /* PC8, 1 = closed */

#endif
