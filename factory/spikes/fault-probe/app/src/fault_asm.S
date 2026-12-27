/* Deliberate fault instructions with labels at the faulting instruction. */
.syntax unified
.thumb
.text

.global fault_null
.type fault_null, %function
fault_null:
    movs r0, #0
    movs r1, #0x42
    .global fault_null_label
fault_null_label:
    str r1, [r0]
    movs r0, #0x42
    bx lr

.global fault_odd
.type fault_odd, %function
fault_odd:
    ldr r0, =0x30000101
    .global fault_odd_label
fault_odd_label:
    blx r0
    bx lr

.global fault_undef
.type fault_undef, %function
fault_undef:
    .global fault_undef_label
fault_undef_label:
    .inst.n 0xde00
    bx lr

.global fault_div0
.type fault_div0, %function
fault_div0:
    movs r0, #1
    movs r1, #0
    .global fault_div0_label
fault_div0_label:
    sdiv r2, r0, r1
    mov r0, r2
    bx lr

.global fault_unalign
.type fault_unalign, %function
fault_unalign:
    ldr r0, =0x20000002
    .global fault_unalign_label
fault_unalign_label:
    ldr r1, [r0]
    mov r0, r1
    bx lr

/* Raw vector stubs: pass vector number, stacked frame pointer and EXC_RETURN to raw_fault_c. */
.macro RAW_STUB name, vec
.global \name
.type \name, %function
\name:
    movs r0, #\vec
    tst lr, #4
    ite eq
    mrseq r1, msp
    mrsne r1, psp
    mov r2, lr
    b raw_fault_c
.endm

RAW_STUB raw_hardfault, 3
RAW_STUB raw_memmanage, 4
RAW_STUB raw_busfault, 5
RAW_STUB raw_usagefault, 6


/* Five consecutive undefined instructions for the Q5 injector. */
.global udf_table
.type udf_table, %function
udf_table:
    .inst.n 0xde01
    .inst.n 0xde02
    .inst.n 0xde03
    .inst.n 0xde04
    .inst.n 0xde05
    bx lr
