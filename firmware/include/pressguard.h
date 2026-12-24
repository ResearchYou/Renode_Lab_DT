/* PressGuard safety channel: the participant's datasheet (spec section 3 and 6).
 *
 * Framing, addresses, safety PDU sizes, connection ids, INPUT/OUTPUT bits, channel states,
 * error classes and fault bits. Everything a channel needs to talk the protocol lives here.
 */
#ifndef PRESSGUARD_H
#define PRESSGUARD_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Transport frame: 0x7E | dst | src | type | len | payload | crc16 (high byte first). */
#define PG_SYNC 0x7Eu
#define PG_OVERHEAD 7u /* sync, dst, src, type, len, crc16 hi, crc16 lo */
#define PG_MAX_PAYLOAD 32u
#define PG_MAX_FRAME (PG_OVERHEAD + PG_MAX_PAYLOAD)

/* Frame addresses. 0x00 is "both channels" for HMI commands. */
#define PG_ADDR_BOTH 0x00u
#define PG_ADDR_A 0x0Au
#define PG_ADDR_B 0x0Bu
#define PG_ADDR_IO 0x10u
#define PG_ADDR_HMI 0x40u

/* Frame types. */
#define PG_TYPE_INPUT 0x01u
#define PG_TYPE_OUTPUT 0x02u
#define PG_TYPE_XSTATE 0x10u
#define PG_TYPE_STATUS 0x20u
#define PG_TYPE_HMI 0x30u

/* Payload sizes of the fixed types. */
#define PG_INPUT_LEN 9u
#define PG_OUTPUT_LEN 8u
#define PG_XSTATE_LEN 12u
#define PG_STATUS_LEN 8u
#define PG_HMI_LEN 1u

/* Implicit connection ids, folded into the CRC-32 ahead of the payload. */
#define PG_CONN_IO_A 0x51A00001u /* IO block -> channel A, INPUT */
#define PG_CONN_IO_B 0x51A00002u /* IO block -> channel B, INPUT */
#define PG_CONN_A_IO 0x51A00011u /* channel A -> IO block, OUTPUT */
#define PG_CONN_B_IO 0x51A00012u /* channel B -> IO block, OUTPUT */
#define PG_CONN_A_B 0x51A000ABu  /* channel A -> channel B, XSTATE */
#define PG_CONN_B_A 0x51A000BAu  /* channel B -> channel A, XSTATE */

/* Timing (milliseconds unless the name says otherwise). */
#define PG_TELEGRAM_MS 8u
#define PG_XLINK_MS 4u
#define PG_STATUS_MS 100u
#define PG_WATCHDOG_MS 30u
#define PG_DISCREPANCY_MS 50u
#define PG_TWOHAND_MS 500u
#define PG_VALVE_RUN 2u /* valid telegrams in a row before the valve may run again */

/* CRC parameters. */
#define PG_CRC16_POLY 0x1021u
#define PG_CRC16_INIT 0xFFFFu
#define PG_CRC32_POLY 0xEDB88320u
#define PG_CRC32_INIT 0xFFFFFFFFu

/* INPUT bits (1 = contact closed / signal on). */
#define PG_IN_ESTOP_1 (1u << 0)
#define PG_IN_ESTOP_2 (1u << 1)
#define PG_IN_OSSD_1 (1u << 2)
#define PG_IN_OSSD_2 (1u << 3)
#define PG_IN_TH_L_NO (1u << 4)
#define PG_IN_TH_L_NC (1u << 5)
#define PG_IN_TH_R_NO (1u << 6)
#define PG_IN_TH_R_NC (1u << 7)
#define PG_IN_RESET (1u << 8)
#define PG_IN_VALVE_A_CLOSED (1u << 9)
#define PG_IN_VALVE_B_CLOSED (1u << 10)
#define PG_IN_TDC (1u << 11)
#define PG_IN_MUTE_ZONE (1u << 12)
#define PG_IN_BDC (1u << 13)

/* io_status bit 0: the IO block is healthy. */
#define PG_IO_STATUS_HEALTHY 0x01u

/* OUTPUT bits. */
#define PG_OUT_VALVE_DOWN (1u << 0)
#define PG_OUT_VALVE_UP (1u << 1)
#define PG_OUT_LAMP_LOCKOUT (1u << 2)
#define PG_OUT_LAMP_RESET (1u << 3)

/* Channel states (ch_status, XSTATE state, STATUS state). */
#define PG_ST_BOOT 0u
#define PG_ST_IDLE 1u
#define PG_ST_CLOSING 2u
#define PG_ST_MUTED 3u
#define PG_ST_DWELL 4u
#define PG_ST_RETURN 5u
#define PG_ST_STOPPED 6u
#define PG_ST_LOCKOUT 7u
#define PG_ST_SAFE 8u

/* Communication error classes (last_comm_error). */
#define PG_ERR_NONE 0u
#define PG_ERR_CRC 1u
#define PG_ERR_SEQUENCE 2u
#define PG_ERR_TIMEOUT 3u

/* Fault bits reported in XSTATE faults and STATUS faults. */
#define PG_FAULT_ESTOP (1u << 0)   /* reserved, never set */
#define PG_FAULT_OSSD (1u << 1)    /* input discrepancy fault of any pair */
#define PG_FAULT_TWOHAND (1u << 2) /* reserved, never set */
#define PG_FAULT_COMM (1u << 3)
#define PG_FAULT_VALVE (1u << 4)
#define PG_FAULT_PARTNER (1u << 5)

/* HMI commands (payload of type 0x30). None of them causes motion or muting. */
#define PG_HMI_CMD_START 0x01u
#define PG_HMI_CMD_MUTE_CURTAIN 0x02u
#define PG_HMI_CMD_ACK 0x03u

#endif