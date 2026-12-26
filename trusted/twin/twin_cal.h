/* Every delay the twin takes from the board, in microseconds of virtual time.  Sources are the logs
 * of cg01-l1-c, directory s1 (the cluster run of the smoke gateway, level 1, seed 1).  "Quantum" is
 * Renode's 100 us: it runs the machines one after the other, gw first, so what another machine
 * sends reaches gw only in a later quantum, and what gw sends reaches the others in the same one.
 */
#ifndef TWIN_CAL_H
#define TWIN_CAL_H

/* gen_resc.py: QUANTUM_S.  frames.txt: every TCP frame of another machine is at a multiple of it. */
#define CAL_QUANTUM_US 100

/* A TCP segment (or SYN, FIN) from a client is at the gateway at the start of the second quantum
 * after the one it was sent in: scada.log line 4 (TX at 218501), frames.txt lines 6 and 7 (the
 * frame at 218600, the gateway's ACK at 218700).  With the next constant a connect takes 200 us, as
 * the reconnects of cg01-l2-c s1 check.txt ("took=200 us").
 */
#define CAL_ETH_TO_GW_QUANTA 2

/* A segment of the gateway is at the client at once: gw.log line 3 (SMOKE rx at 304502) and
 * scada.log line 5 (RX at 304502).
 */
#define CAL_ETH_FROM_GW_US 2

/* The bus has its own order within a quantum: gw, then rack, then fridge.  A machine later in it
 * hears a byte in the same microsecond: fridge.log line 2 has the gateway's frame at 221502, when
 * the gateway's sleep ended (tick 221500 and the next constants), and fridge.log line 9 the rack's
 * reply at 765007, sent at 765005 (rack.log line 8).
 */
#define CAL_BUS_AT_ONCE_US 0

/* A machine earlier in it hears the byte at the start of the next quantum: the fridge sends at
 * 301003 (fridge.log line 4), the rack hears it at 301103 (rack.log line 3), and the gateway's
 * 3000 us of silence end on the tick 304500 (gw.log line 3).
 */
#define CAL_BUS_LATE_QUANTA 1
#define CAL_BUS_LATE_US 2

/* Time a byte takes on the line, one after the other.  The board of the cluster has none: fridge.log
 * line 9 sends 255 bytes with end equal to start (TX end=1187511 gap=0).  A real 19200 8E1 line
 * would be 573.
 */
#define CAL_BUS_CHAR_US 0

/* From the timer tick that ends a wait to the code after it: fridge.log line 2 (221502).  With less,
 * a device's reply would be one tick late: TX at 301003 in line 4 needs the clock that ends the
 * 1750 us of silence to be at least 2500 us after the last byte.  No other processor time is
 * modelled: gw.log's two lines before a response cost nothing visible (scada.log line 5).
 */
#define CAL_WAKE_US 2

/* main() of each node: scada.log line 1, gw.log (SMOKE listening at 16500), fridge.log line 1. */
#define CAL_BOOT_GW_US 16500
#define CAL_BOOT_CLIENT_US 16900
#define CAL_BOOT_DEVICE_US 1200

/* How long after the plan's end the script still runs (gen_resc.py: EXTRA_S). */
#define CAL_RUN_EXTRA_US 500000

#endif
