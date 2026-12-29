# Journal of Ioana Popescu

## Block 1 (~min 0-20)
Read problem.md once top to bottom, then the frame section again. I understood the frame layout with preamble 55 FF and the two CRCs (source: problem.md "A frame"). I wrote tk_header_crc and tk_data_crc with the reflected polynomials and start values from the statement, and tk_frame_build putting the inverted header check and the inverted low-first data check. I have not run anything yet; I left tk_rx_byte for next time.
Feeling: confidence 2/5, a bit anxious about whether "reflected polynomial 0x81" means shifting right like I wrote. Next: write tk_rx_byte and run check.
BLOCK DONE

## Block 2 (~min 30-60)
Wrote tk_rx_byte: waits for 55 FF, checks header CRC, counts data length even for big frames, checks data CRC, drops a partial frame after 60 ms of silence (source: problem.md "A frame" and R9). I first wrote it too long and typing-left said over the 50-line allowance, so I compressed it. Ran check (faster than the twin). All 18 host tests passed on the first try.
Feeling: confidence 4/5, relieved the CRC bit loops were right. Next: write tk_run in turnkeeper.c (poll, request, token, postponed, outbox).
BLOCK DONE

## Block 3 (~min 60-90)
Started turnkeeper.c. Added a slow-point worker thread with a small job queue and a done queue, plus a send_frame helper that calls tk_frame_build and tk_bus_send. The worker calls tk_point_read on slow points so the main loop can keep answering polls and tokens (source: problem.md "The application" and tk_point_read sleeps for slow points). I have not connected tk_run yet, so I did not run the twin.
Feeling: confidence 2/5, a bit nervous about sharing the queues without getting the locking wrong. Next: write the tk_run event loop for token, poll, request, postponed, outbox.
BLOCK DONE

## Block 4 (~min 90-128)
Wrote tk_run: wakes on bus bytes, ignores frames not for me, answers polls with type 2, fast requests with a type 6 reply after tk_point_read, slow requests with type 7 postponed and a job for the worker; on a token sends one ready slow answer or one outbox report, then passes the token to tk_successor (source: problem.md "The application" and requirements table). Running the twin now to see how bad it is.
Expect: build passes, some checks fail but maybe turn/poll/reply pass.
BLOCK DONE

Result: all 16 checks passed, 38/38 points, score pass! Idle 3%. I was surprised it worked first run, especially the postponed slow points and outbox. Feeling: confidence 5/5, very relieved.
Next: nothing, lab done early with runs and hints to spare.
BLOCK DONE

