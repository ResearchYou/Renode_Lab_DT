# Journal of Sofia Martins

## Block 1, start (~min 0)
Read the problem statement and the two stub files. Terms I did not know before and had to look up in the statement: HDLC ("High-Level Data Link Control"), CRC / FCS ("frame check sequence"), flag, byte stuffing, validator, send/receive number, modulo 8, RR / RNR, association, noise. Some abbreviations are never expanded: `ml_` prefix, `R`/`S` are guessed from context, `RNR` given as "not ready", `RR` given as "ready". The statement says CRC-16/X-25 with parameters, so I do not need to know CRC theory, just implement the recipe.

The CRC recipe as an equation (source: problem.md "The frame"):
- poly = 0x1021 reflected = 0x8408
- init = 0xFFFF
- for each byte b: crc = crc XOR b; repeat 8 times: if crc LSB is 1 then crc = (crc >> 1) XOR 0x8408 else crc = crc >> 1
- final: crc = crc XOR 0xFFFF
Check value over ASCII "123456789" must be 0x906E, and over one byte 0x00 must be 0xF078 (from host tests).

I will write only ml_fcs first, then run `check` to see if the host examples pass before writing more.

Doing: wrote ml_fcs in firmware/src/ml_frame.c from the polynomial recipe above.
Expect: ml_fcs examples green; other host cases red because ml_build and ml_rx_byte still stubs.
Result: `check` says ok ml_fcs_examples, FAIL ml_build_examples and ml_rx_byte_examples as expected. The CRC recipe worked on the first try.
Feeling: confidence 4/5, frustration 1/5. Good start.

Doing: writing ml_build next. The frame is flag, then addr, ctrl and info bytes with stuffing (7E -> 7D 5E, 7D -> 7D 5D), then the check low byte and high byte (stuffed too if needed), then flag. FCS is computed over the unstuffed addr/ctrl/info.
Expect: ml_build examples green.

## Block 1, after check 2 (~min 30)
Result: `check` says ml_fcs and ml_build green, ml_rx_byte still red (stub). The stuffing and low-byte-first check match the examples E2 and the connect/accepted frames.
Feeling: confidence 4/5, frustration 1/5. I type more than the planned 30 lines because the helper put_byte counts; the harness says this block costs 30 minutes instead of 20.
Next: write ml_rx_byte in the next block: state machine with open/esc, max 68 bytes between flags, check FCS over all but the last two bytes, ignore short/long/wrong-check/ending-in-7D frames. Then test again.

BLOCK DONE

## Block 2, start (~min 30)
Doing: writing ml_rx_byte. State in rx: open (after a flag), esc (last byte was 7D), buf and n. On FLAG: if esc is true the frame ended in 7D -> throw away; else if 4 <= n <= 68 and ml_fcs(buf, n-2) equals low | high<<8, fill out and return true. A flag also opens the next frame (shared flag). On ESC: set esc, do not store. On normal byte: unescape 5E->7E, 5D->7D, store up to 69 bytes (longer than 68 is ignored). Bytes before any flag are ignored.
Expect: ml_rx_byte_examples green; all host cases pass.

## Block 2, after check (~min 55)
Result: all three host cases pass: ml_fcs_examples, ml_build_examples, ml_rx_byte_examples. My state machine with shared flag and rejecting esc-before-flag worked.
Feeling: confidence 4/5, frustration 1/5. C bit shifting was less scary than I expected.
Next: write ml_run in firmware/src/meterlink.c. I need to plan the connection state, R and S numbers, reassembly, repeated request, and the 2 s silence. Unclear wording I noted: "a connection is still open" for connect (R2 says accept a connect also when open), "repeated request" sends ready only, and silence 2.8 s vs 2 s.

BLOCK DONE

## Block 3, start (~min 55)
Plan for ml_run (writing on paper first):
- state: connected, R (next expected reader send number), S (my next information send number), window, max_info, reassembly buffer, last_good_us.
- On connect: accept with its two bytes, set window/max_info, connected=true, R=0, S=0, clear message.
- On disconnect: accept empty, connected=false, reset numbers.
- Not connected + info or RR/RNR: send refused.
- Connected + info: if N(S)==R take it (R++ mod 8), append info, if message incomplete send RR(R), else parse read request, ml_reg_read, send answer info with R and S, S++ mod 8. If N(S)==R-1 duplicate: send RR only (no read).
- Idle: if now - last_good > 2 s, connected=false. Wait in ml_byte_get with 10 ms timeout so I do not spin on the clock.

I will write the first part (state, send helpers, loop with connect/disconnect/refusal/idle) in this block and finish the information branch next block to stay under 60 typed lines.
Result: I wrote too much at once (84 lines!) and the harness warned I was over the 60-line allowance. I deleted the send_info helper and send_rr to fit under 60; they have to be rewritten next block. Typing 59 lines costs 39 minutes of session time this block.
Feeling: confidence 3/5, frustration 3/5. It is annoying that deleting lines is free but I only realised after writing everything. The compiler has not seen meterlink.c yet (host check only compiles ml_frame.c).
Next: add send_info and the information-frame branch, then run the twin.

## Block 4, start (~min 94)
Doing: added send_rr, send_info (splits into max_info chunks, increments S mod 8 per information frame), and the information branch: N(S) != R -> send RR only (repeated/out-of-order); N(S)==R -> R++, append to message, if incomplete send RR, else reg = msg[2]<<8|msg[3], ml_reg_read, build answer 81 reg_hi reg_lo len_hi len_lo + value, send_info, clear msg.
Expect: build passes, framing/connect/reads/split/sequence maybe green; first twin run shows where I am wrong.
Feeling: confidence 2/5, frustration 2/5. Not sure about exact answer bytes and whether R should count only information frames.

## Block 4, after run 1 (~min 94 + 36)
Result: first twin run passed everything, 27/27 points, 12/12 checks. All rules R1-R7, R14, R15 green. I did not need any hint or extra runs.
Feeling: confidence 5/5, frustration 2/5 (the typing accounting was the main frustration; 59 lines cost 39 minutes). It feels good that the careful paper design paid off.
Next: write feedback.json.

BLOCK DONE

BLOCK DONE