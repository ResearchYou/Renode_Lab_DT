/* Harness-owned: the eight illegal-instruction sites. The bench hands one of them as a pointer. */
.syntax unified
.thumb
.text

.global sw_udf0
.type sw_udf0, %function
sw_udf0:
	.inst.n 0xde00
	bx lr
.size sw_udf0, . - sw_udf0

.global sw_udf1
.type sw_udf1, %function
sw_udf1:
	.inst.n 0xde00
	bx lr
.size sw_udf1, . - sw_udf1

.global sw_udf2
.type sw_udf2, %function
sw_udf2:
	.inst.n 0xde00
	bx lr
.size sw_udf2, . - sw_udf2

.global sw_udf3
.type sw_udf3, %function
sw_udf3:
	.inst.n 0xde00
	bx lr
.size sw_udf3, . - sw_udf3

.global sw_udf4
.type sw_udf4, %function
sw_udf4:
	.inst.n 0xde00
	bx lr
.size sw_udf4, . - sw_udf4

.global sw_udf5
.type sw_udf5, %function
sw_udf5:
	.inst.n 0xde00
	bx lr
.size sw_udf5, . - sw_udf5

.global sw_udf6
.type sw_udf6, %function
sw_udf6:
	.inst.n 0xde00
	bx lr
.size sw_udf6, . - sw_udf6

.global sw_udf7
.type sw_udf7, %function
sw_udf7:
	.inst.n 0xde00
	bx lr
.size sw_udf7, . - sw_udf7
