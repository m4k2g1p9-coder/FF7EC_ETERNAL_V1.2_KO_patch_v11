"""Applibot/Octo asset-bundle XOR cipher (same algorithm as InIntRios/ff7ecdecryptor, MIT; initial mask 0xAB).
The cipher is its own inverse except byte 0, which the game stores as 0x01 and UnityFS needs as 'U'."""


def mask_bytes(mask, initial=0xAB):
    m = mask.encode('utf-8')
    n = len(m) * 2
    out = bytearray(n)
    i, k = 0, n - 1
    for c in m:
        out[i] = c
        out[k] = c
        i += 2
        k -= 2
    cur = initial
    for b in out:
        cur = (((cur & 1) << 7) | (cur >> 1)) ^ b
    return bytearray(b ^ (cur & 0xFF) for b in out)


def xor(data, mask):
    mb = mask_bytes(mask)
    full = (mb * (len(data) // len(mb) + 1))[:len(data)]
    return bytearray((int.from_bytes(data, 'little') ^ int.from_bytes(full, 'little')).to_bytes(len(data), 'little'))


def decrypt(data, mask):
    out = xor(data, mask)
    out[0] = 0x55  # 'U'
    return out


def encrypt(plain, mask):
    out = xor(plain, mask)
    out[0] = 0x01
    return out


if __name__ == '__main__':
    # self-check: encrypt(decrypt(x)) == x for a byte-0 == 0x01 sample
    import os
    sample = bytes([1]) + os.urandom(999)
    assert encrypt(decrypt(sample, 'abc123'), 'abc123') == sample
    print('octo_cipher self-check ok')
