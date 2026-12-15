# Journal of Sofia Martins

## Block 1, start (~min 0)
Reading problem.md first. My own glossary notes (terms I did not know before today):

- **HID report** - the 64-byte frame host <-> token. Fixed size. OK.
- **Sequence number** (byte 3) - "transport only", the replay rule says never compare it. OK.
- **Nonce** - 32-bit, "the host increases it for every new AUTH". NOT says by how
  much (1? any amount?) nor what happens at wrap-around. The stale rule just uses `<`.
- **Challenge** - 32 bytes.
- **MAC** - in this token = `make_lab_mac(challenge || nonce || counter)` with
  `resident_secret`. For *me* the only thing that matters is: it must be
  recomputed with the *new* counter after a reset. `make_lab_mac` is already written.
- **CRC-8** - checksum. Already done in `token_protocol.h` (`token_validate_request`).
- **Guard byte** 0x7E - already handled there.
- **Ring** - memory of last 8 accepted (nonce, challenge) pairs, FIFO. Already
  implemented in RAM: `replay_ring[8]`, `replay_count`, `replay_next`.
- **Replay** - old correct request sent again. Rule: pair identity is (nonce, challenge),
  stale rule applies only once the ring is full (count == 8).
- **Touch** - a bit in `MOCK_STATUS`, not in the report. Already handled.
- **ERR codes** - list in problem.md lines 74 and 157-160: precedence CRC > CMD > TOUCH > REPLAY. Already in code.

### What I actually have to do (problem.md "Your task")
Implement `persist_state()` and `restore_state()` in `firmware/main.c`.
`persist_state` is called after every accepted AUTH (line 320). `restore_state`
is called once at boot (line 378) BEFORE the request loop.
Level 2.1 (replay rules) and the flash driver are already written. Good.

### What has to survive the power cut
The host holds after req 6 (`AUTH_103`), Renode resets the machine, host resumes at req 7.
So the state after req 6 must be restored: counter = 4, ring = 4 pairs
(0x100/0x20, 0x101/0x21, 0x102/0x22, 0x103/0x23), replay_count = 4, replay_next = 4.
Req 7 is `LOW_NONCE_NOT_FULL` 0x0FF -> accepted only if the ring is known NOT full
(replay_count must come back as 4, not 8!). Req 8 (0x101/0x21) and req 9 (0x102/0x22)
must be replays. Counter must continue at 4 -> req 7 gives counter 5.

So the record must store: counter, replay_count, replay_next, and all ring entries
(each pair = nonce (u32) + challenge (32 bytes) = 36 bytes). Note `auth_pair_t` also has
a `counter` field at the top which `auth_remember` never sets. Let me check:
`auth_remember` only sets `nonce` and `challenge` (lines 139-142). The `counter`
field in `auth_pair_t` is unused/never written -> do not persist it (or persist it as 0,
does not matter). I'll just not write it.

### Flash format (my plan — my own choice, the problem says format is mine)
Sector 1 at 0x08004000, 16 KiB, word-programmable (32-bit words). Traps from
problem.md lines 233-236: never-erased word reads 0x00000000 not 0xFF, so erase
sector 1 first always, unconditionally, and check read-back. linker.ld already
has the `AT > RAM` fix — keep it.

Record size: header (magic, seq?, counter, replay_count, replay_next, len) +
8 pairs * 9 words (36 bytes -> 9 words). Let me lay it out in 32-bit words:
  w0 magic  e.g. 0x594B5331 ("YKS1")
  w1 counter
  w2 replay_count
  w3 replay_next
  w4 ring[0].nonce ... w(4+9*8) = w76? let's compute: 8 pairs * 9 words = 72 words -> w4..w75.
  Optionally w76 checksum. Plus I may need to check read-back of every word.
  Total 76 words = 304 bytes = 19 * 16-byte rows.

  XOR checksum word at the end (w76) to reject a partially programmed record (power cut
  mid-write). Newest valid record wins. Records appended after each other; when the next
  record would not fit in the sector, erase and start again (compaction).

Wait — problem.md says "erasing the sector on every AUTH passes the checks". Simpler but
wears out flash. I'd like to do the append log with compaction since it's what the comment
says ("plan for the sector filling up", "the log starts fresh"). Let me first think about
lines: roughly 60-100 lines total. Doable.

### Erase / program behaviour to remember
`flash_erase_sector1(NULL)` takes unlock/erase/lock itself. `flash_program_word` needs
flash unlocked around a run of calls. So in persist: erase (locks again) -> unlock ->
program words -> lock. Check read-back in persist (problem.md trap 1).
Restore: scan records from start; a record is valid if magic matches and checksum matches
(and maybe count/next <= 8). Keep latest valid. After: if there is valid data, erase and
write the state back as one record (compaction). If nothing valid (first boot), erase
sector 1 anyway (problem.md line 243-244: "Erase sector 1 if it holds nothing of yours yet").

Hmm: on first boot restore erases the sector, then after req 2 `persist_state` writes
its first record at the start of the sector. Good.

### Ambiguities I noted (for the feedback)
- problem.md says "the last 8 accepted pairs" and "TOKEN_REPLAY_WINDOW = 8" — clear.
- "the newest record's counter and the newest pairs win": does NOT say whether a log
  can hold several records or only one; I chose an append log because the comment says
  "the sector fills up" and "compaction, so the log starts fresh". The word "log" is
  not defined in the glossary.
- "stale rule: once the ring is full" — ring full = replay_count == 8 (my reading).
  No wrap-around rule for the 32-bit nonce is given.
- The start-of-file comment says "the nonce ring", the struct `auth_pair_t` has an
  extra `counter` field that is never filled. I will ignore it.

### Plan for this block
Write record layout constants + small helpers + `persist_state` + `restore_state`
(about 80-90 lines -> a bit over 30, so typing might cost me time; I'll aim to write
it right the first time). Then run the twin once.

## Block 1, run 1 (~min 15)
Doing: wrote a record format (magic `YKS1`, counter, replay_count, replay_next,
8 pairs of nonce + 8 words of challenge, XOR checksum = 77 words = 308 bytes, 53
records fit in the 16 KiB sector). `persist_state` appends the current state as a
record at the next free slot; if the sector is full or read-back fails it erases and
rewrites record 0. `restore_state` scans for the newest valid record, loads it,
erases and rewrites it as record 0; on an empty sector it just erases.
(source for the two traps: problem.md "Level 3" lines 233-236; format is my own).
Expect: boot, requests 1-6 as before, reset, request 7 (`LOW_NONCE_NOT_FULL`) is
accepted because the restored ring has 4 of 8 pairs, requests 8 and 9 are replays,
counter continues at 5 after request 7; all 24 checks green + POWER_CUT.

Result: the IDE refused to run: "Typing the 192 lines you changed this block has
taken about 128 minutes, which uses up the 60 minutes left in the session. There is
no time left for a run." So I never got a single run result. I did not know that a
big paste costs 4 minutes per line once past twice the block allowance (`pace.
lines_per_block` = 30; I wrote ~190 lines in one edit including helpers and comments,
thinking they were "one change"). No report was generated, so I have not verified
the code compiles or that the record layout is right — only by reading it.

Feeling: confidence 2/5 (the format is laid out and the logic reads right to me, but
compiling is unverified: I could not even see the compiler output). Frustration 4/5 —
not with the problem (which is clear about what must survive), but with the tool:
the typing budget is charged per changed line without warning before the edit and
the refusal happens only when you press Run. A student in the IDE would just press
Build and see the compiler output even after a long edit; here Build was refused too.
Language: problem.md was mostly readable, the only undefined word was "log"
("so the log starts fresh") which I read as an append-only sequence of records; and
"the newest pairs win" which I read as all 8 pairs come from the newest record.

Next (block 2, if any time remains): nothing left in the budget per the message
("uses up the 60 minutes left in the session"), so I cannot run. I would ask the TA
to check whether `REC_SLOTS = 16384 / 308 = 53` fits (53*308 = 16324, yes) and
whether the driver's `flash_program_word` works on a `const` array (it takes plain
uint32_t values, so yes). Code is in firmware/main.c, helpers above persist_state.
No hints used, no runs used.

BLOCK DONE