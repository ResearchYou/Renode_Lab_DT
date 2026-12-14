# Reference solution: level-2 replay rules

`firmware/` keeps the starter logic; `firmware/main.c` here is the starter with
`auth_is_replay` and `auth_remember` implemented as described in
`ide/problem/problem.md`, "Replay rules":

- a RAM ring of the last `TOKEN_REPLAY_WINDOW` = 8 accepted `(nonce, challenge)`
  pairs, with a constant-time challenge compare;
- the stale rule: with a full ring, a nonce below the lowest remembered nonce is
  a replay;
- the HID sequence number is not compared.

Nothing else in the tree changes between the starter and this reference.

To run it through the lab wrapper:

```bash
./.lab run --image renode-lab/yubikey:l2 --firmware reference/firmware \
    --collect /workspace/output --cpu 2 --mem 2Gi --timeout 600 --id yk2-ref
```

The run must exit 0 with every request passed.