#include "twohand.h"

#include <stdbool.h>
#include <stdint.h>

void pg_twohand_init(struct pg_twohand *th)
{
    th->left = false;
    th->right = false;
    th->left_latched = false;
    th->right_latched = false;
    th->started = false;
    th->activated = false;
    th->first_ms = 0;
    th->need_release = false;
}

bool pg_twohand_held(const struct pg_twohand *th)
{
    return th->left && th->right && th->left_latched && th->right_latched && th->started;
}

bool pg_twohand_released(const struct pg_twohand *th)
{
    return !th->left && !th->right;
}

void pg_twohand_stop(struct pg_twohand *th)
{
    th->started = false;
    th->left_latched = false;
    th->right_latched = false;
    th->activated = false;
    th->need_release = true;
}

bool pg_twohand_update(struct pg_twohand *th, bool left_pressed, bool right_pressed,
                       uint32_t now_ms)
{
    th->left = left_pressed;
    th->right = right_pressed;

    if (!left_pressed && !right_pressed) {
        th->activated = false;
        th->left_latched = false;
        th->right_latched = false;
        th->started = false;
        th->need_release = false;
        return false;
    }

    if (th->started) {
        if (!left_pressed || !right_pressed) {
            pg_twohand_stop(th);
        }
        return false;
    }

    if (th->need_release) {
        return false;
    }

    if (left_pressed && right_pressed) {
        if (!th->activated) {
            th->left_latched = true;
            th->right_latched = true;
            th->started = true;
            return true;
        }
        if ((uint32_t)(now_ms - th->first_ms) <= PG_TWOHAND_MS) {
            th->left_latched = true;
            th->right_latched = true;
            th->started = true;
            return true;
        }
        return false;
    }

    if (!th->activated) {
        th->activated = true;
        th->first_ms = now_ms;
    }
    return false;
}
