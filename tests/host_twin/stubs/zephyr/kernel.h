/* Host stand-in for the few Zephyr calls main.c (tag and gateway) makes, so the
 * real files run natively against a flash image and a list of packets. */
#ifndef HOST_TWIN_KERNEL_H
#define HOST_TWIN_KERNEL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define printk printf
#define K_MSEC(ms) (ms)
#define K_SECONDS(s) ((s) * 1000)
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))

void k_sleep(uint32_t ms);
uint32_t k_uptime_get_32(void);
uint32_t sys_read32(uintptr_t address);
uint8_t sys_read8(uintptr_t address);
void sys_write8(uint8_t value, uintptr_t address);

typedef struct {
    uint8_t type;
    uint8_t a[6];
} bt_addr_le_t;

struct bt_data {
    uint8_t type;
    uint8_t data_len;
    const uint8_t *data;
};

struct net_buf_simple {
    const uint8_t *data;
    uint16_t len;
};

struct bt_le_scan_param {
    uint8_t type;
    uint32_t options;
    uint16_t interval;
    uint16_t window;
};

typedef void bt_le_scan_cb_t(const bt_addr_le_t *address, int8_t rssi,
                             uint8_t type, struct net_buf_simple *data);

#define BT_DATA_MANUFACTURER_DATA 0xff
#define BT_DATA(t, d, l) {.type = (t), .data_len = (l), .data = (d)}
#define BT_LE_ADV_NCONN 0
#define BT_LE_SCAN_TYPE_PASSIVE 0
#define BT_LE_SCAN_OPT_NONE 0

int bt_enable(void *ready);
int bt_le_adv_start(int param, const struct bt_data *ad, size_t ad_len,
                    const struct bt_data *sd, size_t sd_len);
int bt_le_adv_update_data(const struct bt_data *ad, size_t ad_len,
                          const struct bt_data *sd, size_t sd_len);
int bt_le_scan_start(const struct bt_le_scan_param *param, bt_le_scan_cb_t *cb);
void bt_data_parse(struct net_buf_simple *data,
                   bool (*parse)(struct bt_data *data, void *user),
                   void *user);
int bt_addr_le_cmp(const bt_addr_le_t *a, const bt_addr_le_t *b);
void bt_addr_le_copy(bt_addr_le_t *to, const bt_addr_le_t *from);
#endif
