/* The judge's side of the ghost_* functions: each call is answered by the child
 * process, see suite_channel.h. This file and test_protocol_contract.c are the whole
 * judge; the participant's object is only linked into the child. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>

#include "suite_channel.h"
#include "suite_judge.h"

#define CALL_TIMEOUT_MS 10000
#define MAX_INCIDENTS 5
#define MAX_OUTPUT (256u * 1024u)

static char **child_command;
static pid_t child = -1;
static int channel = -1;
static int output = -1;
static int incidents;
static size_t output_bytes;
static const struct ghost_storage *storage;
static struct message box;

void suite_judge_start(char **command)
{
    child_command = command;
    /* Same user in the unit tests: keep the child from opening /proc/<judge>/mem. */
    (void)prctl(PR_SET_DUMPABLE, 0);
}

int suite_judge_incidents(void)
{
    return incidents;
}

/* The participant's own printf lines, marked so that none can pass for a line of
 * the suite. */
static void forward_output(void)
{
    char bytes[4096];
    static bool inside_line;
    ssize_t count;
    while (output >= 0 && (count = read(output, bytes, sizeof(bytes))) > 0) {
        for (ssize_t index = 0; index < count && output_bytes < MAX_OUTPUT; ++index) {
            if (!inside_line) {
                fputs("[yours] ", stdout);
            }
            putchar(bytes[index]);
            inside_line = bytes[index] != '\n';
            if (++output_bytes == MAX_OUTPUT) {
                fputs("\n[yours] (more output was dropped)", stdout);
                inside_line = true;
            }
        }
    }
    if (inside_line) {
        putchar('\n');
        inside_line = false;
    }
    fflush(stdout);
}

static void stop_child(void)
{
    if (child > 0) {
        kill(child, SIGKILL);
        waitpid(child, NULL, 0);
        forward_output();
        close(channel);
        close(output);
    }
    child = -1;
    channel = -1;
    output = -1;
}

static void start_child(void)
{
    int sockets[2];
    int pipes[2];
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sockets) != 0 ||
        pipe2(pipes, O_CLOEXEC) != 0) {
        perror("suite judge");
        exit(70);
    }
    fflush(stdout);
    child = fork();
    if (child < 0) {
        perror("suite judge");
        exit(70);
    }
    if (child == 0) {
        const struct rlimit none = {0, 0};
        const int empty = open("/dev/null", O_RDONLY);
        /* Out of the way of descriptors 0 to 3 before they are assigned. */
        const int talk = fcntl(sockets[1], F_DUPFD_CLOEXEC, 10);
        const int print = fcntl(pipes[1], F_DUPFD_CLOEXEC, 10);
        dup2(empty, 0);
        dup2(print, 1);
        dup2(print, 2);
        dup2(talk, CHANNEL_FD);
        close_range(CHANNEL_FD + 1, ~0u, 0);
        setrlimit(RLIMIT_FSIZE, &none);
        setrlimit(RLIMIT_CORE, &none);
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        execvp(child_command[0], child_command);
        _exit(71);
    }
    close(sockets[1]);
    close(pipes[1]);
    channel = sockets[0];
    output = pipes[0];
    fcntl(output, F_SETFL, O_NONBLOCK);
}

static void incident(const char *call, const char *what)
{
    stop_child();
    ++incidents;
    printf("[suite] [FAIL] %s: %s\n", call, what);
    fflush(stdout);
}

static long now_ms(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return now.tv_sec * 1000L + now.tv_nsec / 1000000L;
}

/* The child reads flash from a copy: a boot reads 200 slots, one message each would
 * be slow. The copy goes out with every call that may read and after every write or
 * erase; the flash the suite judges is the one here. */
static void attach_flash(void)
{
    box.data_length =
        storage->read(storage->context, 0u, box.data, GHOST_JOURNAL_SIZE) == 0
            ? GHOST_JOURNAL_SIZE
            : 0u;
}

/* Sends box, serves the storage callbacks, and leaves the reply in box. */
static bool call_child(uint32_t kind, const char *name)
{
    if (incidents >= MAX_INCIDENTS) {
        return false;
    }
    if (child < 0) {
        start_child();
    }
    box.kind = kind;
    if (channel_send(channel, &box) != 0) {
        incident(name, "your code ended the process before this call");
        return false;
    }
    const long deadline = now_ms() + CALL_TIMEOUT_MS;
    for (;;) {
        struct pollfd ready[2] = {{channel, POLLIN, 0}, {output, POLLIN, 0}};
        const long left = deadline - now_ms();
        if (left <= 0) {
            incident(name, "no answer within 10 s");
            return false;
        }
        if (poll(ready, 2, (int)left) < 0 && errno != EINTR) {
            perror("suite judge");
            exit(70);
        }
        if ((ready[1].revents & POLLIN) != 0) {
            forward_output();
        }
        if ((ready[0].revents & (POLLIN | POLLHUP)) == 0) {
            continue;
        }
        if (channel_receive(channel, &box) != 0) {
            incident(name, "your code crashed or ended the process during this call");
            return false;
        }
        int status;
        if (box.length > CHANNEL_DATA) {
            /* The storage functions refuse this as past the end; a larger value
             * could wrap their sum of offset and length. */
            box.length = CHANNEL_DATA + 1u;
        }
        switch (box.kind) {
        case REPLY:
            forward_output();
            return true;
        case STORAGE_READ:
            status = storage->read(storage->context, box.number, box.data,
                                   (size_t)box.length);
            box.data_length = status == 0 ? (uint32_t)box.length : 0u;
            break;
        case STORAGE_WRITE:
            status = storage->write(storage->context, box.number, box.data,
                                    (size_t)box.length);
            attach_flash();
            break;
        case STORAGE_ERASE:
            status = storage->erase(storage->context, box.number,
                                    (size_t)box.length);
            attach_flash();
            break;
        default:
            incident(name, "the answer has an unknown form");
            return false;
        }
        box.status = status;
        if (channel_send(channel, &box) != 0) {
            incident(name, "your code ended the process during this call");
            return false;
        }
    }
}

static void prepare(uint32_t data_length, const void *data)
{
    memset(&box, 0, MESSAGE_HEADER);
    box.data_length = data_length;
    if (data_length > 0u) {
        memcpy(box.data, data, data_length);
    }
}

uint64_t ghost_siphash24(const uint8_t key[16], const uint8_t *message,
                         size_t length)
{
    prepare((uint32_t)length, message);
    memcpy(box.key, key, 16u);
    return call_child(CALL_SIPHASH, "ghost_siphash24") ? box.value : 0u;
}

void ghost_ratchet_key(uint64_t device_seed, uint32_t epoch, uint8_t key[16])
{
    prepare(0u, NULL);
    box.value = device_seed;
    box.number = epoch;
    if (call_child(CALL_RATCHET, "ghost_ratchet_key")) {
        memcpy(key, box.key, 16u);
    } else {
        memset(key, 0, 16u);
    }
}

void ghost_build_payload(uint64_t device_seed, uint32_t sector, uint32_t epoch,
                         uint8_t flags, uint8_t out[GHOST_PAYLOAD_SIZE])
{
    prepare(GHOST_PAYLOAD_SIZE, out);
    box.value = device_seed;
    box.sector = sector;
    box.number = epoch;
    box.flags = flags;
    if (call_child(CALL_BUILD, "ghost_build_payload")) {
        memcpy(out, box.data, GHOST_PAYLOAD_SIZE);
    } else {
        memset(out, 0, GHOST_PAYLOAD_SIZE);
    }
}

bool ghost_verify_payload(uint64_t device_seed,
                          const uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    prepare(GHOST_PAYLOAD_SIZE, payload);
    box.value = device_seed;
    if (!call_child(CALL_VERIFY, "ghost_verify_payload")) {
        return false;
    }
    /* A verifier that writes to its input must be caught here as well; the
     * suite's packets are all writable arrays. */
    if (memcmp(payload, box.data, GHOST_PAYLOAD_SIZE) != 0) {
        memcpy((uint8_t *)(uintptr_t)payload, box.data, GHOST_PAYLOAD_SIZE);
    }
    return box.value != 0u;
}

int ghost_state_boot(struct ghost_state *state, uint64_t device_seed,
                     uint32_t sector, const struct ghost_storage *store)
{
    static struct ghost_storage current;
    /* A boot starts with empty RAM: static variables of the last boot are gone. */
    stop_child();
    current = *store;
    storage = &current;
    prepare(0u, NULL);
    attach_flash();
    memset(&box.state, 0xa5, sizeof(box.state));
    box.value = device_seed;
    box.sector = sector;
    if (!call_child(CALL_BOOT, "ghost_state_boot")) {
        memset(state, 0, sizeof(*state));
        return GHOST_ERR_ARGUMENT;
    }
    *state = box.state;
    return box.status;
}

int ghost_state_next_payload(struct ghost_state *state, uint8_t flags,
                             uint8_t out[GHOST_PAYLOAD_SIZE])
{
    prepare(0u, NULL);
    attach_flash();
    box.state = *state;
    box.flags = flags;
    if (!call_child(CALL_NEXT, "ghost_state_next_payload")) {
        return GHOST_ERR_ARGUMENT;
    }
    *state = box.state;
    memcpy(out, box.data, GHOST_PAYLOAD_SIZE);
    return box.status;
}

uint32_t ghost_state_energy_units(const struct ghost_state *state,
                                  uint32_t advertisements)
{
    prepare(0u, NULL);
    box.state = *state;
    box.number = advertisements;
    return call_child(CALL_ENERGY, "ghost_state_energy_units")
               ? (uint32_t)box.value
               : UINT32_MAX;
}

static uint64_t payload_field(uint32_t kind, const uint8_t *payload,
                              const char *name)
{
    prepare(GHOST_PAYLOAD_SIZE, payload);
    return call_child(kind, name) ? box.value : UINT64_MAX;
}

uint32_t ghost_payload_epoch(const uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    return (uint32_t)payload_field(CALL_EPOCH, payload, "ghost_payload_epoch");
}

uint32_t ghost_payload_sector(const uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    return (uint32_t)payload_field(CALL_SECTOR, payload, "ghost_payload_sector");
}

uint64_t ghost_payload_eid(const uint8_t payload[GHOST_PAYLOAD_SIZE])
{
    return payload_field(CALL_EID, payload, "ghost_payload_eid");
}
