#include "halo_rice.h"

struct bit_writer {
    uint8_t *buf;
    size_t pos;
    size_t cap;
    uint32_t nbits;
    int full;
};

struct bit_reader {
    const uint8_t *buf;
    uint32_t nbits;
    uint32_t pos;
};

static void put_bit(struct bit_writer *w, unsigned bit)
{
    unsigned shift = 7u - (w->nbits & 7u);

    if ((w->nbits & 7u) == 0u) {
        if (w->pos == w->cap) {
            w->full = 1;
            return;
        }
        w->buf[w->pos++] = 0;
    }
    if (bit != 0u) {
        w->buf[w->pos - 1u] |= (uint8_t)(1u << shift);
    }
    w->nbits++;
}

/* The low count bits of v, most significant first. */
static void put_bits(struct bit_writer *w, uint32_t v, unsigned count)
{
    for (unsigned i = count; i > 0u; i--) {
        put_bit(w, (v >> (i - 1u)) & 1u);
    }
}

/* One bit at the reader position; the caller must have checked the end. */
static unsigned peek_bit(const struct bit_reader *r)
{
    return (r->buf[r->pos >> 3] >> (7u - (r->pos & 7u))) & 1u;
}

static int get_bit(struct bit_reader *r, unsigned *bit)
{
    if (r->pos >= r->nbits) {
        return HALO_RICE_ERR_SHORT;
    }
    *bit = peek_bit(r);
    r->pos++;
    return 0;
}

static int get_bits(struct bit_reader *r, unsigned count, uint32_t *v)
{
    uint32_t out = 0;

    for (unsigned i = 0; i < count; i++) {
        unsigned bit;

        int rc = get_bit(r, &bit);

        if (rc != 0) {
            return rc;
        }
        out = (out << 1) | bit;
    }
    *v = out;
    return 0;
}

/* Bits one sample costs at parameter k: q + 1 + k, or the escape cost. */
static uint32_t cost(uint32_t u, unsigned k)
{
    uint32_t q = u >> k;

    return (q < HALO_ESCAPE_Q) ? q + 1u + k : HALO_ESCAPE_COST;
}

static unsigned choose_k(const uint32_t u[HALO_GROUP])
{
    unsigned best = 0;
    uint32_t best_bits = UINT32_MAX;

    for (unsigned k = 0; k <= HALO_K_MAX; k++) {
        uint32_t bits = 0;

        for (unsigned j = 0; j < HALO_GROUP; j++) {
            bits += cost(u[j], k);
        }
        /* Strictly fewer bits wins, so a tie keeps the smaller k. */
        if (bits < best_bits) {
            best = k;
            best_bits = bits;
        }
    }
    return best;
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

static int32_t unzigzag(uint32_t u)
{
    int32_t half = (int32_t)((u + 1u) >> 1);

    return ((u & 1u) != 0u) ? -half : half;
}

size_t halo_rice_encode(const int16_t *x, size_t n, uint8_t *out, size_t cap, uint32_t *nbits)
{
    struct bit_writer w = {.buf = out, .pos = 0, .cap = cap, .nbits = 0, .full = 0};
    uint32_t u[HALO_GROUP];
    int32_t prev = 0;

    if (n == 0u || n > HALO_MAX_SAMPLES || n % HALO_GROUP != 0u) {
        return 0;
    }
    for (size_t g = 0; g < n; g += HALO_GROUP) {
        for (unsigned j = 0; j < HALO_GROUP; j++) {
            u[j] = zigzag((int32_t)x[g + j] - prev);
            prev = x[g + j];
        }
        unsigned k = choose_k(u);

        put_bits(&w, k, HALO_K_BITS);
        for (unsigned j = 0; j < HALO_GROUP; j++) {
            put_sample(&w, u[j], k);
        }
    }
    if (w.full) {
        return 0;
    }
    *nbits = w.nbits;
    return w.pos;
}

int halo_rice_decode(const uint8_t *in, size_t nbytes, uint32_t nbits, size_t n, int16_t *x)
{
    struct bit_reader r = {.buf = in, .nbits = nbits, .pos = 0};
    int32_t prev = 0;

    if (n == 0u || n > HALO_MAX_SAMPLES || n % HALO_GROUP != 0u) {
        return HALO_RICE_ERR_ARG;
    }
    if (nbytes != ((size_t)nbits + 7u) / 8u) {
        return HALO_RICE_ERR_LEN;
    }
    for (size_t g = 0; g < n; g += HALO_GROUP) {
        uint32_t k;
        int rc = get_bits(&r, HALO_K_BITS, &k);

        if (rc != 0) {
            return rc;
        }
        for (unsigned j = 0; j < HALO_GROUP; j++) {
            uint32_t q = 0;
            uint32_t u;
            unsigned bit;

            /* The run stops at the first zero or at 24 ones; running out of bits is ERR_SHORT. */
            for (;;) {
                int rc = get_bit(&r, &bit);

                if (rc != 0) {
                    return rc;
                }
                if (bit == 0u) {
                    break;
                }
                q++;
                if (q == HALO_ESCAPE_Q) {
                    break;
                }
            }
            if (q == HALO_ESCAPE_Q) {
                rc = get_bits(&r, HALO_ESCAPE_BITS, &u);
                if (rc != 0) {
                    return rc;
                }
            } else {
                uint32_t low;

                rc = get_bits(&r, k, &low);
                if (rc != 0) {
                    return rc;
                }
                u = (q << k) | low;
            }
            int64_t v = (int64_t)prev + unzigzag(u);

            if (v < INT16_MIN || v > INT16_MAX) {
                return HALO_RICE_ERR_RANGE;
            }
            prev = (int32_t)v;
            x[g + j] = (int16_t)v;
        }
    }
    if (r.pos != nbits) {
        return (r.pos > nbits) ? HALO_RICE_ERR_SHORT : HALO_RICE_ERR_LEFT;
    }
    /* A bit past the input reads as a zero pad byte. */
    for (uint32_t i = nbits; i < nbits + 7u; i++) {
        uint8_t byte = (i >> 3) < nbytes ? in[i >> 3] : 0u;

        if (((byte >> (7u - (i & 7u))) & 1u) != 0u) {
            return HALO_RICE_ERR_PAD;
        }
    }
    return 0;
}

int halo_rice_decode_block(const uint8_t *in, size_t nbytes, uint32_t nbits, size_t n, int16_t *x,
                           size_t want)
{
    return n == want ? halo_rice_decode(in, nbytes, nbits, n, x) : HALO_RICE_ERR_ARG;
}
