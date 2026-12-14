# Hint ladder: stm32-dual/spi-protocol-v1

## Hint 1: where to start
Run once. It passes: the firmware in `main.c` is finished and the image only needed repairs (the entrypoint used to start the build script instead of the test, and every `sysbus LoadELF` carried a `0` that Renode 1.16 reads as the CPU argument). Look at the 21-byte frame in `firmware/protocol.h`, the slave ISR in `firmware/main.c` and the ten exchange frames that `run_spi_test.sh` compares byte for byte. The exercise is to rebuild the parts someone has now canned.

## Hint 2: one builder for every response
The ISR writes every response into `slave_tx_buf` behind `rsp`, but the branches are identical apart from the command byte and the payload: `stmp_init_pkt(rsp, req->seq, <command>)`, fill the payload, `stmp_finalize(rsp)`. Write one `handle_request(const stmp_packet_t *req, stmp_packet_t *rsp)` with a `switch (req->cmd)` and a single `stmp_finalize(rsp)` after it. `PING_RSP` echoes the sequence byte, `REG_WR` stores the little-endian value at `payload[1]` in the register table and answers `REG_WR_ACK` with `OK`, or `ERR_REG` for an id past `STMP_REG_COUNT`, `REG_RD` answers `REG_RD_RSP` with the stored value, `STAT_RSP` carries the receive, transmit and error counters, all little-endian.

## Hint 3: validate before trusting
Add `validate_request(const stmp_packet_t *req)`: sequence 1-255, a known `STMP_CMD_*` opcode, then `stmp_validate_basic(req)`. Add `validate_response(const stmp_packet_t *rsp, uint8_t expected_seq, uint8_t expected_cmd)`: `stmp_validate_basic` plus command and sequence matching. Run the request check in the ISR right after the CRC branch, and answer a bad request with a `STAT_RSP` carrying `ERR_CMD`, exactly as the CRC branch answers with `ERR_CRC`.

## Hint 4: never leave the master waiting
Acknowledgement of the bridge is not optional: every ISR path must end with `BCTRL_CTRL |= BCTRL_CTRL_ACK_RX`, including the error paths, or the next exchange never completes. Bad frames, unknown commands and bad register ids answer anyway, with a `STAT_RSP` whose first status byte is `ERR_CRC`, `ERR_CMD` or `ERR_REG`, and bump the error counter. The slave's wait loop finishes after `NUM_TEST_PACKETS` packets, so a lost acknowledgement shows up as a hang, not as a shorter run.

## Hint 5: the master exchanges
The master is given: ten requests exactly as listed in the test sequence at the end of `protocol.h`. For each one, build with `stmp_init_pkt`, fill the payload, `stmp_finalize`, one `spi_dma_exchange`, then check the answer with `validate_response` and the payload values the protocol promises, and print the exact `MASTER: [n] ... OK` line the validator greps (or a `FAIL` line and count it). Exchanges 7 and 10 ask for the counters *after* the request itself has been counted, so they must read 7/6 and 10/9.

## Hint 6: near the solution
Values travel little-endian in the payload: `stmp_put_u32le(&tx->payload[1], 0xCAFEBABEU)` produces the bytes `BE BA FE CA`, and the wire frame for exchange 3 ends `... D3 55`. The validator compares complete MOSI and MISO frames byte for byte, so a right value in the wrong byte order still fails the frame check even if your own test loop passes. Print `MASTER: ALL TESTS PASSED` only when every exchange passed, and let the slave print `SLAVE: ALL DONE` once it has served ten packets without errors.