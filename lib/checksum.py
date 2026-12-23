"""CD sector checksums (EDC/ECC), moved as is from the old pds_sub.py.

A raw CD sector (2352 bytes) ends with 288 bytes of error detection (EDC) and
error correction (ECC) computed from the rest of the sector. After we change
the data of a sector, these bytes no longer match, so we recompute them with
seal(sector).

Readers can treat this file as a black box: call seal() on a changed sector
before writing it back. The maths follow the CD-ROM standard (ECMA-130).
"""
import struct

EDC = []
for i in range(256):
    e = i
    for _ in range(8):
        e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    EDC.append(e)
F = [((i << 1) ^ (0x11D if i & 0x80 else 0)) & 0xFF for i in range(256)]
B = [0] * 256
for i in range(256):
    B[i ^ F[i]] = i


def ecc_block(sec, major_n, minor_n, major_mul, minor_inc, dest):
    size = major_n * minor_n
    for major in range(major_n):
        idx = (major >> 1) * major_mul + (major & 1)
        a = b = 0
        for _ in range(minor_n):
            t = sec[12 + idx]
            idx += minor_inc
            if idx >= size:
                idx -= size
            a = F[a ^ t]
            b ^= t
        a = B[F[a] ^ b]
        sec[dest + major] = a
        sec[dest + major + major_n] = a ^ b


def seal(sec):
    """Recompute EDC/ECC of a raw Mode 1 sector (bytearray, in place)."""
    e = 0
    for x in sec[:2064]:
        e = (e >> 8) ^ EDC[(e ^ x) & 0xFF]
    struct.pack_into("<I", sec, 2064, e)
    sec[2068:2076] = bytes(8)
    ecc_block(sec, 86, 24, 2, 86, 2076)            # P parity
    ecc_block(sec, 52, 43, 86, 88, 2248)           # Q parity
