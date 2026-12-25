
## Level 1: routing, and two diagnostic services

You write rules 1 to 5 (`gw_e2e.c`, `gw_cluster.c`, `gw_doors.c`, `on_body` in `main.c`) and the first
diagnostic services in `gw_uds.c`: about 200 lines. Start with `gw_e2e.c`, then `gw_cluster.c`; `native-tests`
covers both. Plan 1.5 to 2.5 hours.

The workshop tester sends requests on `0x7E0` and reads your answers on `0x7E8`, as ISO 15765-2 frames of
8 bytes. `gw_uds_handle` gets the request without its framing and writes the response; `main.c` and
`gw_isotp.c` send it as a single frame.

- `10 01` (default) and `10 03` (extended) select a session. Response: `50` and the session.
  Another session: `7F 10 12`. A request that is not 2 bytes long: `7F 10 13`.
- `22 F1 95` reads the software version, the four characters `VG03`: response `62 F1 95 56 47 30 33`. An
  unknown identifier: `7F 22 31`. A request that is not 3 bytes long: `7F 22 13`.
- An unknown service: `7F`, the service, `11`.
- The first response frame leaves within **50 ms** of the request (P2).
