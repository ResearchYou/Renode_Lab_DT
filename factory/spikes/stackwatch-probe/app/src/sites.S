/* Harness-like fault sites. */
.syntax unified
.thumb
.text
.global udf_site
.type udf_site, %function
udf_site:
    .inst.n 0xde00
    bx lr
