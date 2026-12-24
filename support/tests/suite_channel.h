/* Messages between the judge (test_protocol_contract.c + suite_judge.c, trusted) and
 * the child process that holds the participant's object (suite_child.c).
 *
 * The judge links no participant code. Every ghost_* call of the suite becomes one
 * request; while the child works on it, its storage callbacks come back as messages
 * and act on the fake flash in the judge's memory. The participant's code can only
 * answer: it cannot reach the counters, the expected values or the log. */
#ifndef SUITE_CHANNEL_H
#define SUITE_CHANNEL_H

#include <errno.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#include "ghost_protocol.h"

#define CHANNEL_FD 3
#define CHANNEL_DATA GHOST_JOURNAL_SIZE

enum message_kind {
    CALL_SIPHASH = 1,
    CALL_RATCHET,
    CALL_BUILD,
    CALL_VERIFY,
    CALL_BOOT,
    CALL_NEXT,
    CALL_ENERGY,
    CALL_EPOCH,
    CALL_SECTOR,
    CALL_EID,
    STORAGE_READ,
    STORAGE_WRITE,
    STORAGE_ERASE,
    REPLY,
};

struct message {
    uint32_t kind;
    uint32_t data_length; /* bytes of data that follow the header */
    uint64_t value;       /* seed in a call, result in a reply */
    uint64_t length;      /* length argument */
    uint32_t number;      /* epoch, storage offset or advertisement count */
    uint32_t sector;
    int32_t status;
    uint32_t flags;
    uint8_t key[16];
    struct ghost_state state;
    uint8_t data[CHANNEL_DATA];
};

#define MESSAGE_HEADER offsetof(struct message, data)

static inline int channel_move(int fd, void *data, size_t length, int sending)
{
    uint8_t *cursor = data;
    while (length > 0u) {
        const ssize_t moved = sending ? send(fd, cursor, length, MSG_NOSIGNAL)
                                      : recv(fd, cursor, length, 0);
        if (moved < 0 && errno == EINTR) {
            continue;
        }
        if (moved <= 0) {
            return -1;
        }
        cursor += moved;
        length -= (size_t)moved;
    }
    return 0;
}

static inline int channel_send(int fd, struct message *message)
{
    return channel_move(fd, message, MESSAGE_HEADER + message->data_length, 1);
}

static inline int channel_receive(int fd, struct message *message)
{
    if (channel_move(fd, message, MESSAGE_HEADER, 0) != 0 ||
        message->data_length > CHANNEL_DATA) {
        return -1;
    }
    return channel_move(fd, message->data, message->data_length, 0);
}

#endif
