# cl02: predicted failed checks, level 1, cargo.evaluate on cargo.fly

Written before the first pod of cl02. Source: `cargo.py` (hub, unchanged); seeds 1 to 3.

| Row | seed 1 | seed 2 | seed 3 |
|---|---|---|---|
| `plain` | none (pass) | none (pass) | none (pass) |
| `resumes_open_sector` | none (pass) | none (pass) | none (pass) |
| `no_correct` | durable, correct | durable, correct | durable, correct |
| `answers_before_program_ends` | stored | stored | stored |
| `map_not_rebuilt` | durable, torn, correct, image | durable, torn, correct, image | durable, torn, correct |
| `ignores_marks` | stored, durable, torn, program-once, marks, image | stored, durable, program-once, marks, image | stored, durable, program-once, marks, image |
| `everything_in_ram` | stored, durable, image | stored, durable, image | stored, durable, image |
| `silent` | answers, stored, durable, torn, correct, program-once, marks, image | answers, stored, durable, torn, correct, program-once, marks, image | answers, stored, durable, torn, correct, program-once, marks, image |
