/* GaraVoce probe: 128-sample halves through a 63-tap FIR (q15 or soft float); CHAIN adds three
 * Q30 notches with 12 guard bits and a gain, the arithmetic of level 2. */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/printk.h>
#define REG(o) (*(volatile uint32_t *)(0x50000000u + (o)))
#define N 128
#define T 63
static volatile int16_t rx[2 * N], tx[2 * N];
static int16_t hist[T - 1 + N];
static int16_t h[T];
static float hf[T];
#ifdef CHAIN
static int32_t wide[N];
#endif
K_SEM_DEFINE(sem, 0, 4);
static volatile uint32_t flags;
static void isr(const void *a) { ARG_UNUSED(a); flags = REG(4); k_sem_give(&sem); }
#ifdef CHAIN
#define Q30(x) ((int32_t)((x) * 1073741824.0))
static const int32_t c[3][3] = { /* b0 = b2, b1 = a1, a2: 50/20, 150/30, 250/40 Hz */
	{Q30(0.996088), Q30(-1.991793), Q30(0.992177)},
	{Q30(0.994144), Q30(-1.984839), Q30(0.988289)},
	{Q30(0.992207), Q30(-1.974858), Q30(0.984415)},
};
static int32_t s[3][4];
static void chain(volatile int16_t *out, const int32_t *in)
{
	for (int i = 0; i < N; i++) {
		int32_t v = in[i];

		for (int k = 0; k < 3; k++) {
			int64_t a = (((int64_t)c[k][0] * (v + s[k][1]) + (int64_t)c[k][1] * s[k][0]) << 12)
				  - (int64_t)c[k][1] * s[k][2] - (int64_t)c[k][2] * s[k][3] + (1 << 29);
			s[k][1] = s[k][0]; s[k][0] = v;
			s[k][3] = s[k][2]; s[k][2] = (int32_t)(a >> 30);
			v = (s[k][2] + 2048) >> 12;
		}
		out[i] = (int16_t)CLAMP((v * (4096 - i) + 2048) >> 12, -32768, 32767);
	}
}
#endif
static void fir(const volatile int16_t *in, volatile int16_t *out)
{
	for (int i = 0; i < N; i++) hist[T - 1 + i] = in[i];
	for (int i = 0; i < N; i++) {
#ifdef USE_FLOAT
		float a = 0;
		for (int k = 0; k < T; k++) a += hf[k] * (float)hist[T - 1 + i - k];
		out[i] = (int16_t)a;
#else
		int64_t a = 1 << 14;
		for (int k = 0; k < T; k++) a += (int32_t)h[k] * hist[T - 1 + i - k];
#ifdef CHAIN
		wide[i] = (int32_t)(a >> 15);
#else
		out[i] = (int16_t)CLAMP(a >> 15, -32768, 32767);
#endif
#endif
	}
#ifdef CHAIN
	chain(out, wide);
#endif
	for (int i = 0; i < T - 1; i++) hist[i] = hist[N + i];
}
int main(void)
{
	for (int k = 0; k < T; k++) { h[k] = 520; hf[k] = 520.0f / 32768.0f; }
	h[31] = 2000; hf[31] = 2000.0f / 32768.0f;
	IRQ_CONNECT(62, 2, isr, NULL, 0);
	irq_enable(62);
	REG(8) = (uint32_t)rx; REG(12) = (uint32_t)tx; REG(16) = 1;
	while (1) {
		k_sem_take(&sem, K_FOREVER);
		int half = (flags & 1) ? 0 : 1;
		fir(&rx[half * N], &tx[half * N]);
		REG(0x14) = half;
	}
}
