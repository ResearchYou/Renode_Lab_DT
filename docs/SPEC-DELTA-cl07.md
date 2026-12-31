# cl07: where the build differs from SPEC

- The budgets follow SPEC section 5 ("Budget and completion"), three times the dearest accepted design: 70 s
  at level 1 (the reference, 22.5 s) and 230 s at level 2 (the never-sleeping `k_busy_wait(50)` variant,
  74.2 s). The candidate image `cl07b-l2` still holds 160 s, three times the reference; the image built with
  the statements gets 230 s.
- Base image kit1.8.0; cl01..cl06 flew on kit1.7.1.
