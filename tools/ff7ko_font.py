"""Swap the game's Japanese-only UI font data (FOT-SkipProN-D) for a Hangul-capable font inside data.unity3d.

usage: ff7ko_font.py <in data.unity3d> <font.ttf> <out data.unity3d>
Only the m_FontData bytes of that one Font object change; every other object is verified byte-identical afterwards.
"""
import hashlib, os, sys
import UnityPy

FONT_NAME = 'FOT-SkipProN-D'
ORIG_FONT_SHA256 = None  # filled in by the installer from its manifest; informational here


def sha(b):
    return hashlib.sha256(bytes(b)).hexdigest()


def patch(src, font_path, dst):
    new_font = open(font_path, 'rb').read()
    env = UnityPy.load(open(src, 'rb').read())  # from bytes: no file handle stays open (Windows can't replace open files)
    targets = [o for o in env.objects if o.type.name == 'Font' and o.read().m_Name == FONT_NAME]
    if len(targets) != 1:
        raise SystemExit('expected exactly one Font object named %s, found %d' % (FONT_NAME, len(targets)))
    o = targets[0]
    f = o.read()
    old = bytes(f.m_FontData)
    f.m_FontData = new_font
    f.save()
    data = env.file.save(packer='original')
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    tmp = dst + '.tmp'
    with open(tmp, 'wb') as fh:
        fh.write(data)
    os.replace(tmp, dst)
    return {'old_font_sha256': sha(old), 'old_font_bytes': len(old), 'new_font_sha256': sha(new_font),
            'new_font_bytes': len(new_font), 'font_object': '%s:%d' % (o.assets_file.name, o.path_id)}


def check(src, dst, font_path):
    """Every object except the swapped font must be byte-identical; the font must now equal font_path."""
    a, b = UnityPy.load(open(src, 'rb').read()), UnityPy.load(open(dst, 'rb').read())
    ma = {(o.assets_file.name, o.path_id): o for o in a.objects}
    mb = {(o.assets_file.name, o.path_id): o for o in b.objects}
    if set(ma) != set(mb):
        raise SystemExit('object set changed: %d vs %d' % (len(ma), len(mb)))
    changed = []
    for k, o in ma.items():
        if o.get_raw_data() != mb[k].get_raw_data():
            changed.append(k)
    font_ok = [k for k in changed if ma[k].type.name == 'Font']
    other = [k for k in changed if ma[k].type.name != 'Font']
    new_ok = False
    for k in font_ok:
        new_ok = bytes(mb[k].read().m_FontData) == open(font_path, 'rb').read()
    return {'objects': len(ma), 'changed': len(changed), 'changed_non_font': other[:5], 'font_matches_input': new_ok}


if __name__ == '__main__':
    import json
    src, font, dst = sys.argv[1:4]
    print(json.dumps(patch(src, font, dst)))
    print(json.dumps(check(src, dst, font)))
