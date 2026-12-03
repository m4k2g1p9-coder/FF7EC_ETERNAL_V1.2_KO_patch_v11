"""Minimal UnityFS reader: header, blocks info, decompressed data (LZ4/LZ4HC/LZMA blocks)."""
import lzma, struct, zlib
import lz4.block


def _block(raw, mode, u):
    if mode in (2, 3):
        return lz4.block.decompress(raw, uncompressed_size=u)
    if mode == 1:  # Unity LZMA: 5-byte props + raw stream
        d = raw[0]
        lc, lp, pb = d % 9, (d // 9) % 5, d // 45
        f = [{'id': lzma.FILTER_LZMA1, 'dict_size': int.from_bytes(raw[1:5], 'little'), 'lc': lc, 'lp': lp, 'pb': pb}]
        return lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=f).decompress(raw[5:], max_length=u)
    return raw


def read_str(b, p):
    e = b.index(b'\0', p)
    return b[p:e].decode(), e + 1


def parse(b):
    assert b[:7] == b'UnityFS', b[:8]
    p = 8
    ver = struct.unpack_from('>I', b, p)[0]; p += 4
    uv, p = read_str(b, p)
    rev, p = read_str(b, p)
    size_offset = p
    size, cbi, ubi, flags = struct.unpack_from('>qIII', b, p); p += 20
    if ver >= 7:
        p = (p + 15) & ~15
    if flags & 0x80:
        bi_raw = b[size - cbi:size] if False else b[len(b) - cbi:]
        data_start = p
    else:
        bi_raw = b[p:p + cbi]
        data_start = p + cbi
    bi = _block(bi_raw, flags & 0x3F, ubi)
    q = 16
    nblocks = struct.unpack_from('>i', bi, q)[0]; q += 4
    blocks = []
    for _ in range(nblocks):
        u, c, f = struct.unpack_from('>IIH', bi, q); q += 10
        blocks.append((u, c, f))
    nnodes = struct.unpack_from('>i', bi, q)[0]; q += 4
    nodes = []
    for _ in range(nnodes):
        off, sz, f = struct.unpack_from('>qqI', bi, q); q += 20
        name, q = read_str(bi, q)
        nodes.append((off, sz, f, name))
    if flags & 0x200:  # block alignment flag (2020+)
        data_start = (data_start + 15) & ~15
    data, p = bytearray(), data_start
    for u, c, f in blocks:
        raw = b[p:p + c]
        p += c
        data += _block(raw, f & 0x3F, u)
    return {'version': ver, 'unity': uv, 'rev': rev, 'size': size, 'flags': flags, 'blocks': blocks,
            'nodes': nodes, 'data': bytes(data), 'header_end': data_start, 'size_offset': size_offset,
            'blocks_end': p}


def pad_to(b, total):
    """Append zero padding after the last block and set the header's bundle size to `total`."""
    u = parse(b)
    if len(b) > total:
        raise ValueError('bundle larger than target size')
    out = bytearray(b) + bytes(total - len(b))
    struct.pack_into('>q', out, u['size_offset'], total)
    return bytes(out)
