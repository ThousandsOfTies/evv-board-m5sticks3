.section .text
.global _start
_start:
    movi a2, 0x60000000
    movi a3, 83
    s32i a3, a2, 0
    movi a3, 51
    s32i a3, a2, 0
    movi a3, 10
    s32i a3, a2, 0
done:
    j done
