# MS/TP facts table (bn01)

Source: an open-source MS/TP implementation, read as data (`mstp.c`, `mstp.h`, `mstpdef.h`,
`crc.c`; licence GPL-2.0-or-later with exception for the `.c` files). Only facts are taken. Line
numbers are of those files. The standard's text (ASHRAE 135 clause 9) was not available.
"library" is the value the code uses; "comment" is the standard's value as a comment quotes it.

## Frame

| # | Fact | Where |
|---|---|---|
| F1 | Bytes: `55 FF`, type, destination, source, length high, length low, header check; if length > 0: data, data check low byte, data check high byte | mstp.c:82-92, 229-244 |
| F2 | Preamble `55 FF`; repeated `55` before `FF` is ignored, any other byte returns to idle | mstp.c:315-360 |
| F3 | Length counts data bytes only, most significant first; 0 to 501 | mstp.c:237-240, 416-422; mstpdef.h:56 |
| F4 | Header check: CRC-8, polynomial x^8+x^7+1 (reflected 0x81), start 0xFF, over type..length (5 bytes), ones' complement sent. Receiver runs over the 6 bytes and expects 0x55 | mstp.c:169, 232-241, 430; crc.c:17-45, 90-102 |
| F5 | Data check: CRC-16, polynomial x^16+x^12+x^5+1 (reflected 0x8408), start 0xFFFF, over data, ones' complement sent low byte first. Receiver runs over data and both check bytes and expects 0xF0B8 | mstp.c:170, 223-227, 597; crc.c:48-83, 109-118; mstpdef.h:46 |
| F6 | Addresses: broadcast 255 (not a station); masters 0..127; slaves 0..254 | mstpdef.h:23, 134 |
| F7 | A frame for another station with data is skipped by length, its data check still consumed | mstp.c:474-478, 599-606 |

Worked frames (`frames.py`, run `python3 -B frames.py --ref-crc <crc.c>`):

```
token 3->5:                55 ff 00 05 03 00 00 fa
data expecting reply 2->5: 55 ff 05 05 02 00 06 f8 01 04 00 00 30 39 54 c4
```

**How the check values were verified.** No test vector is in the files (`crc.c:16` mentions a unit
test that is not included). `frames.py` computes from the two polynomials by its own bit loop;
all 256 entries of each of the two tables listed in `crc.c` equal its values, the frames above
give the two residues the receive machine tests (0x55, 0xF0B8), and the CRC-16 of the string
`123456789` is 0x906E (the published X.25 check value, from memory). No code of the reference was
compiled or run.

## Frame types (mstpdef.h:27-37, 43-44)

| Type | Name | Expects a reply |
|---|---|---|
| 0 | Token | no (but the receiver must use or pass it) |
| 1 | Poll For Master | yes: type 2 from the polled station, within the usage timeout |
| 2 | Reply To Poll For Master | no |
| 3 | Test Request | yes: type 4 (mstp.c:787-791, 846-850) |
| 4 | Test Response | no |
| 5 | Data Expecting Reply | yes, unless broadcast (mstp.c:774-785, 836-843) |
| 6 | Data Not Expecting Reply | no |
| 7 | Reply Postponed | no |
| 32, 33 | extended data (encoded), expecting / not expecting | 32 yes, 33 no |
| 34 | IPv6 encapsulation | no |
| 128..255 | proprietary | vendor's own |

## Timing and counts

| # | Name | Library | Standard (comment) | Unit | Bounds | Where | Natural unit at 38400 | Twin can carry it (after Q1, Q2) |
|---|---|---|---|---|---|---|---|---|
| T1 | Tno_token | 500 | 500 | ms | silence after which the token is lost | mstpdef.h:102; mstp.c:803-815 | ms | yes: judged with the slot (Q2) |
| T2 | Tslot | 10 | 10 | ms | width of the slot in which station TS may make a token: from Tno_token+TS*Tslot | mstpdef.h:150; mstp.c:1073, 1084-1088 | ms | yes: firmware at most 267 us early (Q2) |
| T3 | Tusage_timeout | 35 | 20, may be up to 35 | ms | how long a sender waits for the next station to start using a token or answer a poll | mstpdef.h:164; mstp.h:212-217 | ms | yes: 24.7 to 25.5 ms measured for a 25 ms design (Q3, Q4) |
| T4 | Tusage_delay | 15 | 15 | ms | latest first byte after receiving token or poll (not used in the library's code) | mstpdef.h:155 | ms | yes as a ceiling: 16 to 21 us measured, 1.5 ms polling (Q2, Q4) |
| T5 | Treply_delay | 245 | 250 | ms | latest first byte of a reply or Reply Postponed | mstpdef.h:162; mstp.h:201-204 | ms | yes: 21 to 28 us, postponed data 300 to 310 ms (Q3) |
| T6 | Treply_timeout | 250 | 255, up to 300 | ms | how long a requester waits for a reply | mstpdef.h:163; mstp.h:206-210 | ms | model's side only |
| T7 | Tframe_abort | 95 | 60 bit times, up to 100 ms | ms | gap inside a frame after which a receiver drops it | mstpdef.h:161; mstp.h:194-199; mstp.c:370, 502 | bit times (1.56 ms) / ms | by gaps the model sends; not flown |
| T8 | Tframe_gap | 20 | 20 | bit times | longest gap between bytes a sender may leave | mstpdef.h:141 | 0.52 ms | no: the firmware's bytes take no time (Q1) |
| T9 | Tturnaround | 40 | 40 | bit times | earliest first byte after the last byte received | mstpdef.h:113; mstp.h:219-224 | 1.04 ms | no as a rule: a natural design answers in 16 us (Q2) |
| T10 | Tpostdrive | 15 | 15 | bit times | latest release of the driver after the last byte | mstpdef.h:146 | 0.39 ms | no: the twin has no driver enable |
| C1 | Npoll | 50 | 50 | tokens | tokens between polls for a new master in the gap TS..NS | mstpdef.h:118; mstp.c:951, 1011-1019 | count | yes |
| C2 | Nretry_token | 1 | 1 | retries | token resends before the next station is taken as dead | mstpdef.h:137; mstp.c:1035-1044 | count | yes |
| C3 | Nmin_octets | 4 | 4 | bytes | more than this many bytes means the line is active | mstpdef.h:159; mstp.c:1026 | count | yes |
| C4 | Nmax_info_frames | 1 | 1 if not writable | frames | data frames per token | mstpdef.h:166; mstp.c:934 | count | yes |
| C5 | Nmax_master | 127 | at most 127 | address | highest master address polled | mstpdef.h:167; mstp.h:156-161 | count | yes |

## Master node states and events

States (mstpdef.h:69-79): Initialize, Idle, Use Token, Wait For Reply, Done With Token, Pass
Token, No Token, Poll For Master, Answer Data Request. TS = this station, NS = next, PS = polled.

| # | State, event | What follows | mstp.c |
|---|---|---|---|
| S1 | Initialize | NS = TS, PS = TS, token count = Npoll (so the first token leads to a poll), not sole; Idle | 696-705 |
| S2 | Idle, token to TS (never broadcast) | Use Token, frame count 0 | 731-742 |
| S3 | Use Token, nothing queued | Done With Token (frame count set to the maximum) | 822-827 |
| S4 | Use Token, sends data | expecting reply and not broadcast: Wait For Reply; else Done With Token | 828-857 |
| S5 | Done With Token, frame count < Nmax_info_frames | Use Token again | 934-938 |
| S6 | Done With Token, NS unknown | Poll For Master to TS+1 | 939-950 |
| S7 | Done With Token, token count < Npoll-1 | token to NS, event count 0, Pass Token (sole master with a gap: use the token again, send nothing) | 951-979 |
| S8 | Done With Token, maintenance due | Poll For Master to PS+1 while PS+1 != NS; when it reaches NS: PS = TS, token to NS | 981-1019 |
| S9 | Pass Token, more than Nmin_octets bytes seen before Tusage_timeout | Idle (the next station is using it) | 1024-1033 |
| S10 | Pass Token, silence > Tusage_timeout, no retry yet | resend the token once | 1035-1044 |
| S11 | Pass Token, silent again | PS = NS+1, poll it, NS = TS, token count 0, Poll For Master | 1046-1062 |
| S12 | Idle, Poll For Master to TS | send Reply To Poll For Master, stay Idle; a poll to another station: nothing | 744-754, 715-719 |
| S13 | Poll For Master, reply to TS | NS = its source, send it the token, PS = TS, token count 0, Pass Token | 1131-1142 |
| S14 | Poll For Master, timeout or bad frame | sole master: Use Token; NS known: pass token to NS; else poll PS+1; all polled: declare sole master, Use Token | 1153-1204 |
| S15 | Idle, silence >= Tno_token | No Token | 803-815 |
| S16 | No Token, more than Nmin_octets bytes before own slot | Idle | 1073-1083 |
| S17 | No Token, silence in [Tno_token+TS*Tslot, ..+Tslot), or past the last master's slot | **poll TS+1** (the token is made by a Poll For Master, not by a Token frame), NS = TS, token count 0, Poll For Master | 1084-1106 |
| S18 | Idle, data expecting reply to TS | Answer Data Request; broadcast: stay Idle | 774-784 |
| S19 | Answer Data Request, reply ready within Treply_delay | send it, Idle (no token needed) | 1213-1229 |
| S20 | Answer Data Request, not ready in time | Reply Postponed to the requester, Idle; the data goes when the token comes | 1231-1249 |
| S21 | Wait For Reply, timeout / bad frame / Reply Postponed | Done With Token | 862-891 |
| S22 | Wait For Reply, a token, poll or frame for someone else | drop the token, Idle | 896-924 |
| S23 | Idle, invalid frame or frame for another station | ignored | 710-719 |

## What could not be verified without the standard's text

- That the library's transitions are the standard's (it says it follows addenda and errata,
  mstp.c:941, 952, 992); the No Token window past the last slot (S17) in particular.
- T3, T5, T6: comments say 20/250/255 ms where the defaults are 35/245/250. A scenario must state
  its own numbers.
- T4 (Tusage_delay) and T9, T10 (turnaround, postdrive) are defined but no line of these files
  enforces them; their exact reference point (end of stop bit) is from a comment only.
- Whether a node must listen for an echo of its own bytes, and any rule about collisions.
- The meaning of the data payload (NPDU) and of services: not part of this layer, not read.
- Extended (encoded) frames, zero configuration, automatic baud rate: left out on purpose.
