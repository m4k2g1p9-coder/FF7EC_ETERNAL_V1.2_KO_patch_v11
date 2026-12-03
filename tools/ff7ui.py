"""Merge Korean rows into one FF7EC language-cache file (IV(16) + AES-256-CBC(PKCS7(gzip(JSON)))).
Used by the installer so the patch works on whatever cache revision the game folder already has."""
import gzip, hashlib, json, re
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

# Published asset-format key (shalzuth/ff7ecapi Utils/Crypto.cs), not an account credential.
KEY = bytes([102,213,122,113,226,89,169,26,130,132,188,167,10,45,6,6,121,122,150,83,91,70,132,153,161,61,144,105,181,62,72,144])
_GO_ESC = {'<': '\u003c', '>': '\u003e', '&': '\u0026', ' ': '\u2028', ' ': '\u2029'}


def decode(asset):
    d = Cipher(algorithms.AES(KEY), modes.CBC(asset[:16])).decryptor()
    u = PKCS7(128).unpadder()
    raw = u.update(d.update(asset[16:]) + d.finalize()) + u.finalize()
    return json.loads(gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw)


def encode(obj, seed):
    s = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
    plain = (re.sub('[<>&  ]', lambda m: _GO_ESC[m.group()], s) + '\n').encode('utf-8')
    g = gzip.compress(plain, compresslevel=1, mtime=0)
    iv = hashlib.sha256(b'FF7EC-KO-UI\0' + seed + plain).digest()[:16]
    p = PKCS7(128).padder()
    e = Cipher(algorithms.AES(KEY), modes.CBC(iv)).encryptor()
    return iv + e.update(p.update(g) + p.finalize()) + e.finalize()


def merge(asset, ko, seed):
    """asset bytes of the game's file + {id(str): Korean value} -> (new asset bytes, rows changed); None if not a table"""
    obj = decode(asset)
    if not (isinstance(obj, dict) and isinstance(obj.get('data'), list)):
        return None
    n = 0
    for r in obj['data']:
        if isinstance(r, dict) and isinstance(r.get('value'), str) and str(r.get('id')) in ko:
            v = ko[str(r['id'])]
            if v != r['value']:
                r['value'] = v
                n += 1
    return encode(obj, seed), n
