# trusted/model

Byte copies of the hub's HelioCharge host model, read-only and never changed here (D6):

- `solar.py` (sha256 714227fada803c4b13682235764f43a53219bcb9d3562ee25d57195e55fea65f)
- `solar.h` (sha256 95ec2ee0dc649a3b4025464959087d68b5c8caf163197548f5789ae0b42052a5)
- `plant.c` (sha256 59c38740452689dd08a2167143ec0a999c5bc419a14730bbb4935f164ba7dd90)
- `designs.c` (sha256 6ca9652b2ca39d5d2ba5e31c550a6802b351a4b4601b9516b6725bd337620f92)

`solar.py` builds and calls `plant.c` and `designs.c` from this directory; `gen_plan.py`
and `judge.py` import `solar` from here, never from the hub. The policy smoke firmware
compiles this `designs.c`, `plant.c` and `solar.h` with the row's `Cfg` from `solar.cfg`.
