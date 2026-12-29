.section .text
.global _start
_start:
    movi a1, 0x3fce0000
    movi a2, 1
    wsr.windowstart a2
    movi a2, 0x4002f
    wsr.ps a2
    rsync
    movi a8, ENTRY
    callx8 a8
1:  j 1b
