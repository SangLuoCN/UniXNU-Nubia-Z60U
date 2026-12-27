ENTRY(start)
SECTIONS {
 . = 0x0;
 .text : { KEEP(*(.text.entry)) *(.text .text.*) }
 .rodata : ALIGN(16) { *(.rodata .rodata.*) }
 .data : { *(.data .data.*) }
 .bss : { *(.bss .bss.*) *(COMMON) }
 /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
 ASSERT(SIZEOF(.bss)==0 && SIZEOF(.data)==0, "mutable globals forbidden")
 ASSERT(. <= 16384, "code exceeds reserved 16 KiB")
}
