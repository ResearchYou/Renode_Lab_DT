
## Level 1: routing, and two diagnostic services

<!-- level-intro:begin -->
### What you write at this level

You write rules 1 to 5 (`gw_e2e.c`, `gw_cluster.c`, `gw_doors.c`, and `on_body` in `main.c`) and
the level 1 diagnostic answers in `gw_uds.c`: about 200 lines. The functions and TODO markers
that are yours are:

- `gw_e2e.c`: `gw_e2e_validate` — `TODO(validate)`.
- `gw_cluster.c`: `gw_cluster_tick`, `gw_cluster_on_101`, `gw_cluster_on_101_invalid` —
  `TODO(timeout)`; `gw_disp_speed_raw`, `gw_soc_pct`, `gw_batt_low_raw`, `gw_pack_power_kw`
  — `TODO(route_repack)`; `gw_cluster_build` — `TODO(route_repack, timeout)`; the file also
  marks `TODO(timeout, route_repack)`.
- `gw_doors.c`: `gw_doors_set`, `gw_doors_next_frame` — `TODO(doors)`.
- `main.c`: `on_body` — `TODO(firewall, doors)`.
- `gw_uds.c`: the `10 01`/`10 03` session answers, `22 F1 95`, and the unknown-identifier
  answer in `gw_uds_handle` — `TODO(diagnostics)`.

Markers `TODO(level 2)` and `TODO(level 3)` belong to later levels: leave them for now.

### What is given and already works

The headers under `include/`, `vg_codec.c` (packing, unpacking and `vg_e2e_crc8`), `vg_can.c`
(both CAN controllers with separate receive FIFOs), `vg_log.c`, the threads, timers and queues
of `main.c`, the single-frame path of `diag_thread`, the receive side and single-frame transmit
path of `gw_isotp.c`, and the `22 D0 02` pattern answer in `gw_uds.c`. The starter builds
(`build`) and keeps the grader's inputs unchanged (`trusted-inputs`).

### What is graded

Every check in the table under "Running and reading the report" (at levels 1 and 2 there is no
security check; at level 3 there is), and `native-tests` against your functions.
<!-- level-intro:end -->

Level 1's work is rules 1 to 5 (`gw_e2e.c`, `gw_cluster.c`, `gw_doors.c`, `on_body` in
`main.c`) and the first diagnostic services in `gw_uds.c`: about 200 lines. Start with
`gw_e2e.c`, then `gw_cluster.c`; `native-tests` covers both. Plan 1.5 to 2.5 hours.

The workshop tester sends requests on `0x7E0` and reads your answers on `0x7E8`, as ISO 15765-2 frames of
8 bytes. `gw_uds_handle` gets the request without its framing and writes the response; `main.c` and
`gw_isotp.c` send it as a single frame.

- `10 01` (default) and `10 03` (extended) select a session. Response: `50` and the session.
  Another session: `7F 10 12`. A request that is not 2 bytes long: `7F 10 13`.
- `22 F1 95` reads the software version, the four characters `VG03`: response `62 F1 95 56 47 30 33`. An
  unknown identifier: `7F 22 31`. A request that is not 3 bytes long: `7F 22 13`.
- An unknown service: `7F`, the service, `11`.
- The first response frame leaves within **50 ms** of the request (P2).
