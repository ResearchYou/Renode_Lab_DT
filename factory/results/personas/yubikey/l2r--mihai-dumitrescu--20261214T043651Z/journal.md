# Journal of Mihai Dumitrescu

## Block 1, before any run (~min 0)
Read the problem statement twice, as usual before touching code. Let me write down what I
understood, because the whole session hinges on it.

Identitatea unui AUTH = perechea (nonce, challenge). Numărul de secvență HID e doar
transport, nu se compară (aici greșește starterul: compară `req->seq`). Nu am mai lucrat cu
replay protection și nu am mai făcut CRC, dar enunțul e clar.

Starterul ține minte UN singur AUTH (`last_nonce`, `last_challenge`, `last_seq`) și compară și
secvența, deci o redare cu seq nou trece. Trebuie un inel de `TOKEN_REPLAY_WINDOW` = 8
perechi, cu regulă de stale când inelul e plin.

Am citit și `token_protocol.h` (definiția structurii, `TOKEN_REPLAY_WINDOW`, statusurile) și
`stm32f4.h` (registrele măștii). Ordinea de precedență a erorilor e deja corectă în
`process_report` (CRC -> CMD) și în `handle_auth` (touch -> replay), deci nu ating.

Buget: 60 min, 20 rulări, 8 hinturi. Nu eram sigur de doi pași de C, așa că întreb TA-ul cu
hinturile 2 și 3 (noi sunt pe subiecte diferite, nu-mi stric unul pe altul). Hinturile sunt
documentație, cum am zis mereu.

Feeling: confidence 3/5, nerăbdare 2/5. Obosit după birou, dar ăsta e un „break" de la
microservicii.

## Block 1, run 1 (~min 9)
Taken hints 2–5. So `seq` is never compared (source: hint 2), the ring needs nonce +
challenge, write index and filled count (source: hint 3), a match needs the whole challenge
(source: hint 4, plus problem.md "Replay rules" bullet 3), and the stale check is "nonce lower
than the lowest remembered, only when the ring is full" (source: hint 5, plus problem.md
"Stale rule" and the worked example).

Doing: replaced `last_nonce/last_challenge/last_seq/have_last_auth` with a ring of
`replay_pair_t {nonce, challenge[32]}` + `replay_next` + `replay_count`. `auth_is_replay`
searches only the filled slots with `same_challenge`, then the stale rule. `auth_remember`
overwrites the next slot and advances. Hint 6 says "what must not change": precedence, so I
left CRC-first in `process_report`, touch-before-replay in `handle_auth`, and remembering
only after the counter increment (a rejection must not touch counter or ring — problem.md
"A rejected request changes neither the counter nor the ring").

Expect: replays rejected, the re-sent-with-new-seq replay rejected, `NONCE_NEW_CHALLENGE`
accepted, the same-seq duplicate still caught by the window (not by seq), the no-touch-replay
reported as ERR_TOUCH.

Feeling: confidence 3/5. Compiled not at all yet — the GCC error list is my unit test until
the twin tells me otherwise.

## Block 1, run 1 result (~min 13)
Result: everything green. `functional 12/12`, `replay 6/6`, no build warning. UART shows
REPLAY_NEXT_SEQ and REPLAY_DISTANCE_2 as ERR_REPLAY (the seq no longer saves a replay),
REPLAY_SAME_SEQ caught by the window not by seq, REPLAY_NO_TOUCH as ERR_TOUCH, and
NONCE_NEW_CHALLENGE accepted with counter 5 (unchanged from 4, so the rejected ones touched
nothing). REPLAY_STALE rejected by the rule, REPLAY_IN_WINDOW by the ring, AUTH_FRESH accepted.

Didn't need the compiler to fix anything this time. The hint ladder basically handed me the
shape of the data structure, so the mental cost was low. What stayed with me from the evening
is the Unpacked `replay_pair_t` in RAM (bss 300 bytes, so ~264 of them), no `malloc`, and
`%` on an unsigned index. Feeling: satisfaction 4/5, confidence 4/5. Still tired, but glad I
didn't have to guess at "stale" on my own.

Discussion answers for my notes: after a reset the RAM ring is gone, so any capture of the
last 8 AUTHs would be accepted again and the counter is at 0 until the first write; a real key
keeps the counter in flash so the host's MAC chaining doesn't break. The window alone says
nothing about "old but out of window" (an attacker just waits 8 authentications); the stale
rule alone can't tell the last nonce from an older accepted one, so the window is still needed.
Both together do nothing against a captured pair that is newer but has a fresh challenge.

BLOCK DONE