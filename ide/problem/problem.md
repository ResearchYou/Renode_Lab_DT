# SkyPatch: firmware updates for a weather network, over the radio (level 1)

## Story

Three weather stations stand on ridges in the Făgăraș mountains. In winter nobody can walk up to them, so new
firmware comes over the radio. Power is a small panel and a tired battery: it goes away in the middle of
anything. And somebody with a radio of their own is listening, and sending.

You write the station's **update agent**, one file: `firmware/src/ota_agent.c`. It takes an offered image into
the slot that is not running, goes on after a power cut, and hands only a verified image to the bootloader.

## The bench

Five STM32F4 boards (Cortex-M4F, 128 KB of SRAM, 64 KB of CCM) run under Renode on one shared radio:

| Machine | Role |
|---|---|
| n0, n1, n2 | stations 1, 2, 3: given bootloader, given application, **your update agent** |
| n3 | the gateway: offers images, answers GET, asks STATUS? |
| n4 | somebody else, who sends frames that carry the gateway's address |

You are graded on what the gateway and n4 log, and on what the simulator reads in the stations' flash and sees
their processors do. A station's console (USART2) is for you and is never graded.

`firmware/` builds as it is. Only `src/ota_agent.c` is taken from it. To read:

- `include/`: `ota_agent.h` (your four functions), `health.h` (flash and journal functions), `ota_verify.h`,
  `radio.h`, `sp_frame.h` (every frame and its fields), `sp_image.h` (image header).
- `given/`: the sources of the application around your agent. Changing them has no effect. Its main loop sleeps until
  the next deadline (yours is `ota_agent_next_deadline_us()`) and wakes as soon as bytes arrive on the radio.

The four `TODO`s in `ota_agent.c` are the task. The reference types 190 lines.

## Flash of a station

| Sector | Address | Content |
|---|---|---|
| 0 | `0x08000000` | bootloader |
| 1, 2 | `0x08004000`, `0x08008000` | the journal: 32-byte records, the newest valid one is the state (`g_boot_state`) |
| 5 | `0x08020000` | slot A, 128 KB |
| 6 | `0x08040000` | slot B, 128 KB |

An image is a header of 1,024 bytes (version, security counter, payload size, slot, SHA-256, signature) and its
payload. It is linked for one slot. `app_state_record()` appends a record; it is durable when the function
returns, and it needs an erase only when a page of 511 records is full. **RAM does not survive any reset.**

## Frames

| Frame | From | Meaning |
|---|---|---|
| OFFER | gateway | version, security counter, size (header included), slot, image id. An open offer comes again every 4 s |
| GET | you | image id, offset, at most 512 bytes |
| DATA | gateway | image id, offset, bytes: as many as the gateway likes, at most what you asked for |
| RESULT | you | image id, code: 0 ok, 1 bad signature, 2 downgrade, 3 wrong slot, 4 truncated, 5 flash error, 6 hash mismatch |
| STATUS?, HELLO, CONFIRMED | | the given application does these |

Image ids are numbers without a meaning; they differ in every run. The radio carries 1,920 bytes per second for
all three stations together.

## Rules

1. **Offers.** Take an offer only for the slot that is not running: any other gets RESULT code 3, also while a
   transfer is running. An offer whose security counter is **lower** than the one in the journal gets code 2 and no GET;
   an equal counter is good. While the running image is on trial (`trial` is 1 and `pending_slot` is the running
   slot), or a reset is due, touch no slot: the other slot is the way back. The offer of the image that you are
   already receiving changes nothing.
2. **Slots.** Erase a slot before you write a new image into it. Never erase the running slot. A resumed
   transfer goes on in the slot as it is; writing the same bytes again at the same place is allowed.
3. **Progress.** Never ask for an offset more than **8,192 bytes** beyond the progress that the journal holds for
   this image. After a power cut go on from the journal. The journal's sectors may be erased at most
   **4 times** per station in a run.
4. **Lost frames.** Answers get lost. Ask again when DATA does not come. Repeats have a price: GET, DATA and RESULT
   together may take at most **1.75 bytes** of radio per byte of image, and station A's interrupted image at most
   1.5 times its size in DATA.
5. **Size.** The size in the signed header and the size in the offer must agree. If they do not, answer code 4. You may
   find out as soon as you have the header or at the end.
6. **Verification.** After the last block call `ota_verify_slot()` for the slot you wrote, with the counter of the
   journal as `min_counter`. Answer with its result. After a refusal the journal has no trial and no progress:
   the same offer comes again and may be genuine this time.
7. **RESULT code 0 is a promise.** When it leaves the station, the journal already says: active slot as before,
   `pending_slot` the new one, `trial` 1, `attempts` 0, counter unchanged. The station then resets, 50 ms after the
   frame has left (`radio_last_sent_us`), with `health_request_reset()`.
8. **Never silent.** The gateway hears a frame from every station at least every **25 s**. When you have nothing to say, the given
   main loop sends HELLO: do not block it.

The bootloader verifies again, starts a trial at most 3 times and goes back to the old slot if it is not
confirmed. Confirming is done by the given application.

**Let the main loop sleep.** A run is stopped and fails when a station's processor has been busy more than 60 % of
the virtual time so far (looked at every tenth of the run). Firmware that sleeps between events stays far below that:
the reference is busy less than 3 % of the time. A run may also use at most 1030 s of processor time of the emulator; the
reference has needed up to 381 s. A run stopped there fails when your firmware used the time up: it never came to the
first of those looks, its processor was busy for more than half of the time, or it got stuck later, in a loop that never
sleeps or in one reset after the other. Otherwise nothing is judged: the grading machine was busy, so run it again. A run
also ends at once, and fails, when your code jumps to an address where the chip has neither RAM nor flash; the report
names the address.

## The winter

At most 135 virtual seconds. All stations run v1 in slot A and are offered v2. Then:

- Station **A** loses power in the middle of its download.
- Station **B** gets a forged image first. Later it loses power while v2 is on trial, and at 60 s, with v2
  confirmed, it is offered a second v2 that crashes.
- Station **C** loses power a few milliseconds after its RESULT code 0. It is also offered an image for the
  slot it is running from.
- One GET of every station stays without an answer.
- Once all have confirmed v2: genuine old releases are offered to all, and an image that was cut short to station C.

**Which station is A, B and C, the image ids and the moments are drawn anew in every run**, after your firmware was built.

## Running and reading the report

```bash
bash /workspace/scripts/entrypoint.sh
```

It takes three to five minutes. Results are in `/workspace/output`: `report.html`, `results.json`, `build.log`, `logs/` (consoles
of the stations in `n0.log` to `n2.log`). Exit code 0: every check passed. 1: a check failed. 3: the platform
failed and the run says nothing about your code.

The line `winter seed N; to repeat it: SP_SEED=N` lets you see the same winter again:
`SP_SEED=N bash /workspace/scripts/entrypoint.sh`.

| Check | Weight | Passes when |
|---|---|---|
| `build` | 1 | the application builds with your agent |
| `trusted-inputs` | 1 | nothing outside your firmware was changed by your build |
| `run-completes` | 1 | the simulation came to its end ("Let the main loop sleep" says what stops it) |
| `all-updated` | 3 | every station confirms v2 and ends the winter on it (rules 1, 4, 7) |
| `resume-after-cut` | 2 | station A goes on after its power cut (rules 3, 4) |
| `commit-cut` | 2 | every RESULT code 0 has the trial in the journal, and station C boots v2 after its cut (rule 7) |
| `trial-cut` | 1 | station B confirms v2 although its trial lost power |
| `rollback` | 2 | station B tries the crashing v2 at most 3 times and comes back on its good one (rule 1) |
| `forged-rejected` | 2 | the forged image gets code 1, and every answer after a download comes after a verification (rule 6) |
| `downgrade-rejected` | 2 | old releases get code 2 at the offer, without a GET (rule 1) |
| `truncated-rejected` | 2 | the image cut short gets code 4 (rule 5) |
| `erase-discipline` | 1 | slots are blank before they are written, the running slot is never touched, code 3 is given (rules 1, 2, 3) |
| `airtime` | 1 | at most 1.75 bytes of radio per byte of image (rule 4) |
| `no-silence` | 1 | no station is silent for more than 25 s (rule 8) |

The unchanged starter passes `build`, `trusted-inputs`, `run-completes` and `no-silence`.
