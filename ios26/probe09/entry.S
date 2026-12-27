.section .text.entry,"ax"
.balign 16
.global start
start:
    msr daifset, #15
    mrs x9, CurrentEL
    cmp x9, #4
    b.ne stop
    mrs x10, sctlr_el1
    tbnz x10, #0, stop
    adr x11, start
    add x12,x11,#8,lsl #12
    cmp x0,x12
    b.ne stop
    mov sp,x12
    mrs x1,ID_AA64MMFR0_EL1
    mrs x2,ID_AA64ISAR1_EL1
    mov x3,x11
    bl probe
.global stop
stop:
    dsb sy
    wfe
    b stop
.global enable_abort_display
enable_abort_display:
    adr x9, vectors
    msr vbar_el1, x9
    isb
    ret
.balign 2048
vectors:
.rept 16
    b abort
    .balign 128
.endr
abort:
    adr x12,start
    add x12,x12,#8,lsl #12
    mov sp,x12
    mrs x0,esr_el1
    bl display_abort
    b stop
