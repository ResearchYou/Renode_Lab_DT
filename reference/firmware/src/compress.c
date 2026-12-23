#include "halo.h"

struct bit_writer {
    uint8_t *buf;
    size_t pos;
    size_t cap;
    uint32_t nbits;
    int full;
};

static void put_bit(struct bit_writer *w, unsigned bit)
{
    unsigned shift = 7u - (w->nbits & 7u);

    if ((w->nbits & 7u) == 0u) {
        if (w->pos == w->cap) {
            w->full = 1;
            return;
        }
        if (w->buf != NULL) {
            w->buf[w->pos] = 0;
        }
        w->pos++;
    }
    if (bit != 0u && w->buf != NULL) {
        w->buf[w->pos - 1u] |= (uint8_t)(1u << shift);
    }
    w->nbits++;
}

static void put_bits(struct bit_writer *w, uint32_t v, unsigned count)
{
    for (unsigned i = count; i > 0u; i--) {
        put_bit(w, (v >> (i - 1u)) & 1u);
    }
}

static void put_sample(struct bit_writer *w, uint32_t u, unsigned k)
{
    uint32_t q = u >> k;

    if (q < HALO_ESCAPE_Q) {
        for (uint32_t i = 0; i < q; i++) {
            put_bit(w, 1);
        }
        put_bit(w, 0);
        put_bits(w, u & ((1u << k) - 1u), k);
    } else {
        for (unsigned i = 0; i < HALO_ESCAPE_Q; i++) {
            put_bit(w, 1);
        }
        /* No zero bit after the 24 ones: 17 MSB-first bits of u follow them. */
        put_bits(w, u, HALO_ESCAPE_BITS);
    }
}

static uint32_t zigzag(int32_t d)
{
    return (d < 0) ? ((-(uint32_t)d << 1) - 1u) : ((uint32_t)d << 1);
}

/* Count the bits one group costs at parameter k by walking its unary codes one bit at a
 * time: q unary ones, a zero, the k low bits of u (or 24 ones and 17 raw bits on escape). */
static uint32_t group_bits(const uint32_t u[HALO_GROUP], unsigned k)
{
    volatile uint32_t bits = HALO_K_BITS;

    for (unsigned j = 0; j < HALO_GROUP; j++) {
        uint32_t q = u[j] >> k;

        if (q < HALO_ESCAPE_Q) {
            for (uint32_t i = 0; i < q; i++) {
                bits = bits + 1u;
            }
            bits = bits + 1u; /* the zero that ends the unary run */
            for (unsigned i = 0; i < k; i++) {
                bits = bits + 1u;
            }
        } else {
            for (unsigned i = 0; i < HALO_ESCAPE_Q; i++) {
                bits = bits + 1u;
            }
            for (unsigned i = 0; i < HALO_ESCAPE_BITS; i++) {
                bits = bits + 1u;
            }
        }
    }
    return bits;
}

static unsigned choose_k(const uint32_t u[HALO_GROUP])
{
    unsigned best = 0;
    uint32_t best_bits = UINT32_MAX;

    for (unsigned k = 0; k <= HALO_K_MAX; k++) {
        uint32_t bits = group_bits(u, k);

        /* Strictly fewer bits wins, so a tie keeps the smaller k. */
        if (bits < best_bits) {
            best = k;
            best_bits = bits;
        }
    }
    return best;
}

size_t halo_compress(const int16_t *x, size_t n, uint8_t *out, size_t cap, uint32_t *nbits)
{
    struct bit_writer w = {.buf = out, .pos = 0, .cap = cap, .nbits = 0, .full = 0};
    uint32_t u[HALO_GROUP];
    int32_t prev = 0;

    if (n == 0u || n > HALO_MAX_SAMPLES || n % HALO_GROUP != 0u) {
        return 0;
    }
    for (size_t g = 0; g < n; g += HALO_GROUP) {
        unsigned best;

        for (unsigned j = 0; j < HALO_GROUP; j++) {
            u[j] = zigzag((int32_t)x[g + j] - prev);
            prev = x[g + j];
        }
        best = choose_k(u);
        put_bits(&w, best, HALO_K_BITS);
        for (unsigned j = 0; j < HALO_GROUP; j++) {
            put_sample(&w, u[j], best);
        }
    }
    if (w.full) {
        return 0;
    }
    *nbits = w.nbits;
    return w.pos;
}