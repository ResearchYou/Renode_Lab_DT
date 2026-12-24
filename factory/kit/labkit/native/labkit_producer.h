/* Host suite as a producer of raw values: include this in the trusted driver of a scenario.
 *
 * The driver is linked with the participant's sources and runs as the participant user. It gets
 * one call at a time from the judge (labkit.hostjudge), runs it, and returns the raw result. It
 * holds no expected value, no count and no verdict, so nothing in this process is worth forging:
 * the only answer the judge accepts is the right one.
 *
 *     static void crc16(const lk_args *in) { lk_ret_u64(ex_crc16(lk_bytes(in, 0), lk_len(in, 0))); }
 *     static const lk_call calls[] = {{"crc16", crc16}};
 *     int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
 *
 * stdin:  CALL <seq> <name> <arg>...      arg: a decimal integer, or x and hex digits for bytes
 * the descriptor in LABKIT_REPLY_FD:  RET <seq> <value>...
 * Do not put comments that explain expected results here: the participant's code can read it.
 */
#ifndef LABKIT_PRODUCER_H
#define LABKIT_PRODUCER_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define LK_MAX_ARGS 16
#define LK_MAX_BYTES 65536
#define LK_MAX_LINE (4 * LK_MAX_BYTES)

typedef struct {
    int n;
    struct {
        int64_t number;
        uint8_t *bytes; /* NULL for a number */
        size_t len;
    } v[LK_MAX_ARGS];
} lk_args;

typedef struct {
    const char *name;
    void (*run)(const lk_args *in);
} lk_call;

static char lk_out[LK_MAX_LINE + 64];
static size_t lk_used;

static __attribute__((noreturn, unused)) void lk_die(const char *why)
{
    fprintf(stderr, "labkit producer: %s\n", why);
    exit(70);
}

static __attribute__((unused)) int64_t lk_int(const lk_args *in, int i)
{
    if (i >= in->n || in->v[i].bytes != NULL) lk_die("the call has no such integer argument");
    return in->v[i].number;
}

static __attribute__((unused)) uint8_t *lk_bytes(const lk_args *in, int i)
{
    if (i >= in->n || in->v[i].bytes == NULL) lk_die("the call has no such bytes argument");
    return in->v[i].bytes;
}

static __attribute__((unused)) size_t lk_len(const lk_args *in, int i)
{
    (void)lk_bytes(in, i);
    return in->v[i].len;
}

static __attribute__((unused)) void lk_ret_i64(int64_t value)
{
    lk_used += (size_t)snprintf(lk_out + lk_used, 32, " %lld", (long long)value);
}

static __attribute__((unused)) void lk_ret_u64(uint64_t value)
{
    lk_used += (size_t)snprintf(lk_out + lk_used, 32, " %llu", (unsigned long long)value);
}

static __attribute__((unused)) void lk_ret_bytes(const void *data, size_t len)
{
    const uint8_t *p = data;
    if (len > LK_MAX_BYTES || lk_used + 2 * len + 64 > sizeof lk_out) lk_die("reply too long");
    lk_out[lk_used++] = ' ';
    lk_out[lk_used++] = 'x';
    for (size_t i = 0; i < len; i++) lk_used += (size_t)snprintf(lk_out + lk_used, 3, "%02x", p[i]);
}

static int lk_nibble(char c)
{
    return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
}

/* Each bytes argument gets its own allocation of its exact size, so a sanitizer sees an overrun. */
static void lk_parse(lk_args *in, char *text)
{
    char *save = NULL;
    in->n = 0;
    for (char *tok = strtok_r(text, " \n", &save); tok != NULL; tok = strtok_r(NULL, " \n", &save)) {
        if (in->n == LK_MAX_ARGS) lk_die("too many arguments");
        in->v[in->n].bytes = NULL;
        if (tok[0] == 'x') {
            size_t len = strlen(tok + 1) / 2;
            uint8_t *bytes = malloc(len > 0 ? len : 1);
            if (bytes == NULL) lk_die("out of memory");
            for (size_t i = 0; i < len; i++)
                bytes[i] = (uint8_t)(lk_nibble(tok[1 + 2 * i]) << 4 | lk_nibble(tok[2 + 2 * i]));
            in->v[in->n].bytes = bytes;
            in->v[in->n].len = len;
        } else {
            in->v[in->n].number = strtoll(tok, NULL, 10);
        }
        in->n++;
    }
}

static __attribute__((unused)) int lk_serve(const lk_call *calls, size_t count)
{
    static char line[LK_MAX_LINE];
    static lk_args in;
    const char *fd_text = getenv("LABKIT_REPLY_FD");
    int fd = fd_text != NULL ? atoi(fd_text) : 1;

    while (fgets(line, sizeof line, stdin) != NULL) {
        unsigned long seq;
        char name[64];
        int used = 0;
        size_t i;
        if (sscanf(line, "CALL %lu %63s%n", &seq, name, &used) != 2) lk_die("malformed call");
        lk_parse(&in, line + used);
        lk_used = (size_t)snprintf(lk_out, sizeof lk_out, "RET %lu", seq);
        for (i = 0; i < count && strcmp(calls[i].name, name) != 0; i++) {
        }
        if (i == count) lk_die("unknown call");
        calls[i].run(&in);
        for (int a = 0; a < in.n; a++) free(in.v[a].bytes);
        fflush(stdout);
        lk_out[lk_used++] = '\n';
        for (size_t sent = 0; sent < lk_used;) {
            ssize_t n = write(fd, lk_out + sent, lk_used - sent);
            if (n <= 0) return 71;
            sent += (size_t)n;
        }
    }
    return 0;
}

#endif
