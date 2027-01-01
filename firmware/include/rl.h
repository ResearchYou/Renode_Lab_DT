/* RailLock: the board (given, harness-owned) and the functions the participant writes. */
#ifndef RL_H
#define RL_H

#include <stdint.h>

#define RL_ROUTES 8
#define RL_POINTS 2
#define RL_SECTIONS 6
#define RL_SIGNALS 6

#define RL_ANSWER_US 100000
#define RL_GREEN_OFF_US 100000
#define RL_DRIVE_OFF_US 100000
#define RL_TIMEOUT_US 6000000
#define RL_CANCEL_LOCK_US 8000000
#define RL_FREE_US 1000000

enum rl_answer { RL_ACCEPTED, RL_REFUSED, RL_FAILED };
/* sections, also the bit numbers of the free mask and of LOCKS */
enum rl_section { RL_AW, RL_T1, RL_M, RL_L, RL_T2, RL_AE };
enum rl_signal { RL_SIG_SW, RL_SIG_SE, RL_SIG_M1, RL_SIG_L1, RL_SIG_M2, RL_SIG_L2 };
enum rl_point { RL_P1, RL_P2 };
enum rl_op { RL_SET = 1, RL_CANCEL = 2 };

struct rl_request {
	uint32_t n;
	int op;
	int route;
};

/* the board */
uint64_t rl_now_us(void);                       /* time since boot */
int rl_tc(int section);                         /* 1 free, 0 occupied */
int rl_det(int point, int reverse);             /* detection normal (reverse = 0) or reverse */
int rl_request(struct rl_request *req);         /* 1 while a request is open */
void rl_answer(uint32_t n, enum rl_answer st);  /* RL_FAILED is the later update of request n */
void rl_drive(int point, int on, int reverse);  /* direction is set before the drive goes on */
void rl_green(int signal, int on);
void rl_locks(unsigned int mask);               /* the panel */

/* yours, pure, in the host suite */
/* nonzero: the two may not stand together; a route conflicts with itself */
int rl_conflict(int a, int b);
int rl_points_need(int route, int point);       /* 0 unused, 1 normal, 2 reverse */
int rl_admits(int route, unsigned int free_mask); /* nonzero: yes; bit s set = section s free */
/* nonzero: green; route 0 is red */
int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask);

/* yours, target side */
void rl_start(void);                            /* scan setup, outputs low, LOCKS 0, return */
void rl_scan(void);                             /* wait for the next look, then one look */

void rl_bench_init(void);                       /* harness */

#endif
