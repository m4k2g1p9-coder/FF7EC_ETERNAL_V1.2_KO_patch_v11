"""Make a byte string hit a given CRC32 by choosing 4 bytes at a known position (standard CRC32 forging).
The Octo DB stores CRC32 of the decompressed bundle data and Unity checks it on load."""
import zlib

POLY = 0xEDB88320
T = []
for i in range(256):
    c = i
    for _ in range(8):
        c = (c >> 1) ^ POLY if c & 1 else c >> 1
    T.append(c)
TOP = {t >> 24: i for i, t in enumerate(T)}  # top bytes of the table are all distinct


def _back(reg, b):
    k = TOP[reg >> 24]
    return (((reg ^ T[k]) << 8) & 0xFFFFFFFF) | (k ^ b)


def forge4(prefix_reg, suffix, target):
    """4 bytes X so that crc32(prefix + X + suffix) == target, given the register after prefix."""
    reg = target ^ 0xFFFFFFFF
    for b in reversed(suffix):
        reg = _back(reg, b)
    for _ in range(4):
        reg = _back(reg, 0)
    return (reg ^ prefix_reg).to_bytes(4, 'little')


OK = set(range(0x30, 0x3A)) | set(range(0x41, 0x5B)) | set(range(0x61, 0x7B))  # [0-9A-Za-z]


def forge_printable(data, pos, target):
    """data has 8 free bytes at pos (4 counter + 4 forged). Returns the 8 bytes, all in [0-9A-Za-z]."""
    alpha = bytes(sorted(OK))
    base = zlib.crc32(data[:pos]) ^ 0xFFFFFFFF
    suffix = data[pos + 8:]
    n = 0
    while True:
        cnt = bytes(alpha[(n // len(alpha) ** k) % len(alpha)] for k in range(4))
        reg = zlib.crc32(cnt, base ^ 0xFFFFFFFF) ^ 0xFFFFFFFF
        x = forge4(reg, suffix, target)
        if all(b in OK for b in x):
            out = cnt + x
            assert zlib.crc32(data[:pos] + out + suffix) == target
            return out
        n += 1


if __name__ == '__main__':
    import os
    d = bytearray(os.urandom(500))
    tgt = 0x12345678
    fx = forge_printable(bytes(d), 100, tgt)
    d[100:108] = fx
    assert zlib.crc32(bytes(d)) == tgt
    print('crcforge self-check ok', fx)
