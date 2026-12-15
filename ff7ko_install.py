"""FF7EC ETERNAL V1.2 Korean patch (v2): install / restore / status.

  py -3 ff7ko_install.py status  [--game DIR]
  py -3 ff7ko_install.py install [--game DIR] [--parts ui,font,dialogue,server,shortcut]
  py -3 ff7ko_install.py restore [--game DIR] [--force]
Without --game the game folder is found automatically (last used, folders around this patch, default path);
otherwise a folder picker opens. DIR may be the FF7EC folder itself or the folder that contains it.

Parts (each verified in the running game before this tool was written):
  ui        Korean UI text written into the game's language cache save\\LocalizeText\\En and \\Ja
  font      FF7EC_Data\\data.unity3d: only the FOT-SkipProN-D font data is swapped for Noto Sans KR (OFL)
  dialogue  FF7 main-story dialogue (TXT_FF7_MAIN_*) inside the English octo script bundles
  server    black-screen fix: FF7ECServer.exe + items.txt replaced by NeverCrisis 1.0.6f (originals backed up);
            skipped, and the server left as is, when another (newer) NeverCrisis release is already in the folder
  shortcut  desktop shortcut that starts FF7ECServer.exe directly (no Launch.bat / RunAsDate)
Bundles and data.unity3d are rebuilt from the files on this PC; the package ships no game data.
Needs Python 3.9+ with: pip install UnityPy cryptography
Backups/state/log: <game>\\FF7EC_KO_Patch\\ . The first backup of a file is never overwritten.
Saves, accounts and server data (save\\GameSave, data\\, ...) are never touched.
"""
import argparse, datetime, hashlib, json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
PAYLOAD = os.path.join(HERE, 'payload')
DEFAULT_GAME = r'E:\FINAL FANTASY VII EVER CRISIS ETERNAL V1.2\FF7EC'
OCTO = 'octo/v1/3001'
FONT_TARGET = 'FF7EC_Data/data.unity3d'
PROCS = ('FF7EC.exe', 'FF7ECServer.exe', 'RunAsDate.exe')
ALL_PARTS = ('ui', 'font', 'dialogue', 'subtitle', 'server', 'shortcut')
SHORTCUT_NAME = 'FINAL FANTASY VII EVER CRISIS ETERNAL.lnk'


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()


def running():
    try:
        out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=30).stdout.lower()
    except Exception:
        return []  # shortcut: process list unavailable (non-Windows); the user must close the game themselves
    return [p for p in PROCS if '"%s"' % p.lower() in out]


class Ctx:
    def __init__(self, game):
        self.game = os.path.abspath(game)
        self.work = os.path.join(self.game, 'FF7EC_KO_Patch')
        self.backup = os.path.join(self.work, 'backup2')
        self.state_path = os.path.join(self.work, 'state2.json')
        self.log_path = os.path.join(self.work, 'patch2.log')
        self.m = json.load(open(os.path.join(PAYLOAD, 'manifest.json'), encoding='utf-8'))

    def p(self, rel):
        return os.path.join(self.game, *rel.split('/'))

    def log(self, msg):
        line = '[%s] %s' % (datetime.datetime.now().isoformat(timespec='seconds'), msg)
        print(line)
        os.makedirs(self.work, exist_ok=True)
        with open(self.log_path, 'a', encoding='utf-8') as f:
            f.write(line + '\n')

    def state(self):
        return json.load(open(self.state_path, encoding='utf-8')) if os.path.exists(self.state_path) else None

    def save_state(self, st):
        os.makedirs(self.work, exist_ok=True)
        tmp = self.state_path + '.tmp'
        json.dump(st, open(tmp, 'w', encoding='utf-8'), indent=1)
        os.replace(tmp, self.state_path)


# ---------------------------------------------------------------- builders (pure: bytes in, bytes out)

def build_ui(c, rel, src):
    """Korean rows merged into the language cache file that is already in this game folder; None if it is not a table"""
    import ff7ui
    lang, name = rel.split('/')[-2:]
    ko = json.load(open(os.path.join(PAYLOAD, 'ui_ko', lang, name), encoding='utf-8'))
    r = ff7ui.merge(open(src, 'rb').read(), ko, (lang + '/' + name).encode())
    return None if r is None else r[0]


CRC_MARK = '\n--KOCRC'  # Lua comment; its 8 trailing [0-9A-Za-z] chars make the bundle CRC equal the original's
SUB_MARK = '\r\n#KOCRC'  # the same trick for a subtitle CSV: '#' rows are comments there


def mark_of(kind):
    return SUB_MARK if kind == 'subtitle' else CRC_MARK


def _korean_bundle(c, b, original, tail, kind='dialogue'):
    """Bundle env with the Korean tables; `tail` (8 chars) is appended as a Lua comment to the first table."""
    import UnityPy
    from octo_cipher import decrypt
    env = UnityPy.load(bytes(decrypt(original, b['name'])))
    done = []
    for o in env.objects:
        if o.type.name != 'TextAsset':
            continue
        t = o.read()
        if t.m_Name not in b['tables']:
            continue
        cur = t.m_Script if isinstance(t.m_Script, str) else bytes(t.m_Script).decode('utf-8')
        if sha_bytes(cur.encode('utf-8')) != c.m[kind]['tables'][t.m_Name]['original_sha256']:
            raise SystemExit('unexpected original dialogue table %s in %s' % (t.m_Name, b['name']))
        ko = open(os.path.join(PAYLOAD, kind, t.m_Name + ('.csv' if kind == 'subtitle' else '.lua')), encoding='utf-8', newline='').read()
        t.m_Script = ko + (mark_of(kind) + tail if not done else '')
        t.save()
        done.append(t.m_Name)
    if set(done) != set(b['tables']):
        raise SystemExit('tables not found in %s: %s' % (b['name'], sorted(set(b['tables']) - set(done))))
    return env, done


def build_dialogue(c, rel, original, kind='dialogue'):
    """Rebuild the bundle with Korean tables, then forge the comment so the Unity CRC (Octo DB crc) is unchanged:
    the game rejects and re-downloads bundles whose CRC differs."""
    import UnityPy, zlib
    from octo_cipher import decrypt, encrypt
    from unityfs import parse, pad_to
    from crcforge import forge_printable
    b = c.m[kind]['bundles'][rel]
    CRC_MARK = mark_of(kind)
    env, _ = _korean_bundle(c, b, original, '00000000', kind)
    data = parse(bytes(env.file.save(packer='none')))['data']
    pos = data.find((CRC_MARK + '00000000').encode()) + len(CRC_MARK)
    if pos < len(CRC_MARK) or data.find((CRC_MARK + '00000000').encode(), pos) != -1:
        raise SystemExit('CRC marker not unique in ' + b['name'])
    tail = forge_printable(data, pos, b['crc']).decode('ascii')
    env, done = _korean_bundle(c, b, original, tail, kind)
    # The game also compares the file size with the Octo DB at start-up: LZMA blocks make the Korean bundle
    # smaller than the original, then zero padding after the last block restores the exact size.
    orig_flags = parse(bytes(decrypt(original, b['name'])))['flags']
    plain = pad_to(bytes(env.file.save(packer=(orig_flags, 1))), len(original))
    if zlib.crc32(parse(plain)['data']) != b['crc'] or len(plain) != len(original):
        raise SystemExit('CRC/size could not be matched for ' + b['name'])
    new = bytes(encrypt(bytearray(plain), b['name']))
    # read-back: every table must now hold exactly the Korean text (+ the CRC comment on the first one)
    env2 = UnityPy.load(bytes(decrypt(new, b['name'])))
    for o in env2.objects:
        if o.type.name == 'TextAsset':
            t = o.read()
            if t.m_Name in done:
                s = t.m_Script if isinstance(t.m_Script, str) else bytes(t.m_Script).decode('utf-8')
                if t.m_Name == done[0]:
                    s = s[:-(len(CRC_MARK) + 8)]
                if sha_bytes(s.encode('utf-8')) != c.m[kind]['tables'][t.m_Name]['korean_sha256']:
                    raise SystemExit('read-back mismatch for %s in %s' % (t.m_Name, b['name']))
    return new


def build_font(c, rel, original_path, tmp):
    import ff7ko_font
    font = os.path.join(PAYLOAD, 'font', c.m['font']['file'])
    info = ff7ko_font.patch(original_path, font, tmp)
    if info['old_font_sha256'] != c.m['font']['original_font_sha256']:
        raise SystemExit('unexpected original font data; unsupported game build')
    chk = ff7ko_font.check(original_path, tmp, font)
    if chk['changed'] != 1 or chk['changed_non_font'] or not chk['font_matches_input']:
        raise SystemExit('font patch self-check failed: %s' % chk)


# ---------------------------------------------------------------- plan

def plan(c, parts):
    """List of (part, rel path, expected original sha256 or None)."""
    items = []
    if 'ui' in parts:
        for lang in ('En', 'Ja'):
            for name in sorted(os.listdir(os.path.join(PAYLOAD, 'ui_ko', lang))):
                items.append(('ui', 'save/LocalizeText/%s/%s' % (lang, name), None))  # cache content varies
    if 'font' in parts:
        items.append(('font', FONT_TARGET, c.m['font']['original_file_sha256']))
    if 'dialogue' in parts:
        for rel, b in sorted(c.m['dialogue']['bundles'].items()):
            items.append(('dialogue', rel, b['original_sha256']))
    if 'subtitle' in parts:
        for rel, b in sorted(c.m.get('subtitle', {}).get('bundles', {}).items()):
            items.append(('subtitle', rel, b['original_sha256']))
    if 'server' in parts:
        for rel, f in sorted(c.m['server']['files'].items()):
            items.append(('server', rel, f['original_sha256']))
    return items


def already_target(c, part, rel, cur):
    """The server files may already be the fixed version (installed by hand); nothing to do then."""
    return part == 'server' and cur == c.m['server']['files'][rel]['target_sha256']


def known_server(c, rel, cur, info=None):
    """True if a server file is one this patch knows: the game's original, NeverCrisis 1.0.6f, or what we wrote."""
    f = c.m['server']['files'][rel]
    return cur in (f['original_sha256'], f['target_sha256']) or bool(info) and cur == info.get('patched_sha256')


def other_server(c, st):
    """A NeverCrisis server this patch does not know (a newer release the user unzipped, e.g. 1.0.7j): the server part
    is then left alone as a whole (exe and items.txt belong together), the rest of the patch is installed as usual.
    Newer releases carry the black-screen fix themselves. Returns the unknown files, [] if the server can be replaced."""
    unknown = []
    for rel in sorted(c.m['server']['files']):
        p = c.p(rel)
        if os.path.isfile(p) and not known_server(c, rel, sha(p), st['files'].get(rel)):
            unknown.append(rel)
    return unknown


def make_shortcut(c, st):
    import tempfile
    ps = ("$d=[Environment]::GetFolderPath('Desktop'); Write-Output $d")
    desk = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True).stdout.strip()
    lnk = os.path.join(desk, SHORTCUT_NAME)
    if 'shortcut' not in st:
        bk = None
        if os.path.exists(lnk):
            bk = os.path.join(c.backup, 'desktop', SHORTCUT_NAME)
            os.makedirs(os.path.dirname(bk), exist_ok=True)
            if not os.path.exists(bk):
                shutil.copy2(lnk, bk)
        st['shortcut'] = {'path': lnk, 'backup': bk}
    # the shortcut starts a small launcher (run as administrator, the server needs it) that starts the server, waits for
    # the game and closes the server again once the game has been closed
    ps1 = os.path.join(c.game, 'FF7EC_KO_Patch', 'ff7ko_launch.ps1')
    os.makedirs(os.path.dirname(ps1), exist_ok=True)
    shutil.copyfile(os.path.join(HERE, 'tools', 'ff7ko_launch.ps1'), ps1)
    exe = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    args = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%s" -GameDir "%s"' % (ps1, c.game)
    icon = c.p('FF7EC_Eternal_Gold_Edition.ico')
    ps = ("$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut($env:KO_LNK); $s.TargetPath=$env:KO_EXE; "
          "$s.Arguments=$env:KO_ARGS; $s.WorkingDirectory=$env:KO_DIR; $s.WindowStyle=7; "
          "if(Test-Path -LiteralPath $env:KO_ICO){$s.IconLocation=$env:KO_ICO+',0'}; $s.Save(); "
          "$b=[IO.File]::ReadAllBytes($env:KO_LNK); $b[0x15]=$b[0x15] -bor 0x20; [IO.File]::WriteAllBytes($env:KO_LNK,$b)")
    env = dict(os.environ, KO_LNK=lnk, KO_EXE=exe, KO_ARGS=args, KO_DIR=c.game, KO_ICO=icon)
    r = subprocess.run(['powershell', '-NoProfile', '-Command', ps], env=env, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(lnk):
        raise RuntimeError('could not create the desktop shortcut: ' + r.stderr.strip()[:200])
    c.log('desktop shortcut -> launcher (starts the server, closes it when the game is closed): ' + ps1)


def remove_shortcut(c, st):
    sc = st.get('shortcut')
    if not sc:
        return
    if sc['backup'] and os.path.exists(sc['backup']):
        shutil.copy2(sc['backup'], sc['path'])
    elif os.path.exists(sc['path']):
        os.remove(sc['path'])
    ps1 = os.path.join(c.game, 'FF7EC_KO_Patch', 'ff7ko_launch.ps1')
    if os.path.exists(ps1):
        os.remove(ps1)
    c.log('desktop shortcut restored')


def cmd_status(c, a):
    st = c.state() or {'files': {}}
    counts = {}
    for part, rel, exp in plan(c, ALL_PARTS):
        p = c.p(rel)
        info = st['files'].get(rel)
        cur = sha(p) if os.path.isfile(p) else None
        s = ('missing' if cur is None else 'patched' if info and cur == info['patched_sha256'] else
             'fixed' if already_target(c, part, rel, cur) else
             'other NeverCrisis (kept)' if part == 'server' and not known_server(c, rel, cur, info) else
             'original' if (info and cur == info['original_sha256']) or (exp and cur == exp) or (not info and not exp) else 'changed')
        counts.setdefault(part, {}).setdefault(s, 0)
        counts[part][s] += 1
    print('game:', c.game)
    print('installed parts:', st.get('parts') if st.get('files') else 'none')
    for part, cs in counts.items():
        print('  %-9s %s' % (part, cs))
    print('  shortcut  ', 'installed' if st.get('shortcut') else 'not installed')
    print('running:', running() or 'none')
    return 0


DEPS = ('UnityPy', 'lz4.block', 'cryptography.hazmat.primitives.ciphers', 'cryptography.hazmat.primitives.padding')


def missing_packages():
    """the third-party modules the install really imports; one that is found but fails to load counts as missing"""
    import importlib
    bad = []
    for m in DEPS:
        try:
            importlib.import_module(m)
        except Exception as ex:  # ImportError, or a broken native part (OSError, ...)
            bad.append('%s [%s]' % (m, type(ex).__name__))
    return bad


def cmd_install(c, a):
    parts = [x for x in a.parts.split(',') if x]
    if set(parts) - set(ALL_PARTS):
        raise SystemExit('unknown part')
    if set(parts) & {'ui', 'font', 'dialogue', 'subtitle'}:
        missing = missing_packages()
        if missing:
            raise SystemExit('필요한 파이썬 패키지가 없습니다: %s (Python %d.%d)\n'
                             'Install.bat 으로 다시 설치하거나, Python 3.12 에서 아래 두 줄을 실행하세요.\n'
                             '  py -3.12 -m pip install --user UnityPy cryptography lz4\n'
                             '  py -3.12 ff7ko_install.py install'
                             % (', '.join(missing), sys.version_info[0], sys.version_info[1]))
    busy = running()
    if busy:
        raise SystemExit('close the game and the server first (running: %s)' % ', '.join(busy))
    for rel in ('FF7EC.exe', FONT_TARGET):
        if not os.path.exists(c.p(rel)):
            raise SystemExit('not an FF7EC ETERNAL game folder (missing %s)' % rel)
    if 'ui' in parts and not os.path.isdir(c.p('save/LocalizeText/En')):
        raise SystemExit('게임의 언어 캐시(save\\LocalizeText\\En)가 아직 없습니다. 서버(FF7ECServer.exe)를 켜고 게임을 타이틀 화면까지 '
                         '한 번 실행해 언어 데이터가 만들어진 뒤, 게임과 서버를 종료하고 다시 설치해 주세요.')
    st = c.state() or {'tool': 'ff7ko_install/2', 'files': {}, 'parts': []}
    items = plan(c, parts)
    server_kept = other_server(c, st) if 'server' in parts else []
    if server_kept:
        items = [it for it in items if it[0] != 'server']
        for rel in c.m['server']['files']:
            if rel in st['files'] and rel in server_kept:
                st['files'].pop(rel)  # replaced by the user after an earlier install; its backup stays in backup2
        c.log('server: another NeverCrisis release is installed (%s differs from the original and from 1.0.6f); '
              'it is kept as is and the server part is skipped' % ', '.join(server_kept))
    # preflight: font/server targets must be the expected original or already ours (else stop). Language cache files and
    # dialogue bundles differ from PC to PC (the game downloads them on demand, and revisions differ): those that are
    # missing or not the expected original are skipped and reported, the rest is patched.
    SOFT = ('ui', 'dialogue', 'subtitle')
    skipped, changed, keep = [], [], []
    for part, rel, exp in items:
        p = c.p(rel)
        info = st['files'].get(rel)
        if not os.path.isfile(p):
            if part in SOFT:
                skipped.append((part, rel))
                continue
            raise SystemExit('missing game file: ' + rel)
        cur = sha(p)
        if not (info and cur == info['patched_sha256'] or already_target(c, part, rel, cur)) and exp and cur != exp:
            if part in SOFT:
                changed.append((part, rel))
                continue
            raise SystemExit('%s is not the supported original (sha %s...); restore the original first' % (rel, cur[:12]))
        keep.append((part, rel, exp))
    items = keep
    for f, h in c.m['payload_sha256'].items():
        if sha(os.path.join(PAYLOAD, *f.split('/'))) != h:
            raise SystemExit('payload file damaged: ' + f)
    c.log('install start parts=%s files=%d' % (','.join(parts), len(items)))
    replaced, temps = [], []
    try:
        for part, rel, exp in items:
            p = c.p(rel)
            info = st['files'].get(rel)
            cur = sha(p)
            if already_target(c, part, rel, cur):
                continue
            b = os.path.join(c.backup, *rel.split('/'))
            ours = bool(info) and cur == info['patched_sha256']
            if ours:
                # already patched by an earlier version of this payload: rebuild from the pristine backup
                if not os.path.exists(b) or sha(b) != info['original_sha256']:
                    raise SystemExit('backup of %s is missing or damaged; cannot update it' % rel)
                src, orig_sha = b, info['original_sha256']
            else:
                if os.path.exists(b):
                    if sha(b) != cur:
                        raise SystemExit('existing backup of %s differs from the current file; refusing' % rel)
                else:
                    os.makedirs(os.path.dirname(b), exist_ok=True)
                    shutil.copy2(p, b)
                    if sha(b) != cur:
                        raise RuntimeError('backup verification failed: ' + rel)
                src, orig_sha = p, cur
            tmp = p + '.ko_tmp'
            temps.append(tmp)
            if part == 'font':
                build_font(c, rel, src, tmp)
            elif part == 'server':
                shutil.copyfile(os.path.join(PAYLOAD, 'server', os.path.basename(rel)), tmp)
            else:
                try:
                    data = build_ui(c, rel, src) if part == 'ui' else build_dialogue(c, rel, open(src, 'rb').read(), part)
                except SystemExit as ex:  # this one file cannot be rebuilt on this PC: skip it, keep going
                    c.log('  skipped %s: %s' % (rel, ex))
                    changed.append((part, rel))
                    temps.remove(tmp)
                    continue
                if data is None:
                    c.log('  not a language table, left as is: ' + rel)
                    continue
                with open(tmp, 'wb') as fh:
                    fh.write(data)
            new_sha = sha(tmp)
            if ours and new_sha == cur:
                os.remove(tmp)
                temps.remove(tmp)
                continue  # up to date
            os.replace(tmp, p)
            temps.remove(tmp)
            replaced.append(rel)
            st['files'][rel] = {'part': part, 'original_sha256': orig_sha, 'patched_sha256': new_sha,
                                'backup': os.path.relpath(b, c.game).replace('\\', '/')}
            if len(replaced) % 50 == 0:
                c.log('  %d files done' % len(replaced))
        if 'shortcut' in parts:
            make_shortcut(c, st)
        # A language part counts as installed only where a file now really holds the Korean data (patched in this run
        # or earlier, unchanged since). None of its files = failure: it stays English. Some = partial.
        # A language whose whole cache folder is absent has never been played on this PC (the game makes
        # save/LocalizeText/<Lang> only for the language it runs in): not counted as missing.
        failed = {(pt, rel) for pt, rel in changed}
        result, worst = {}, 0
        for part, label in (('ui', 'UI 언어 캐시'), ('dialogue', '스토리 대사'), ('subtitle', '동영상 자막')):
            if part not in parts:
                continue
            rels = [rel for pt, rel, exp in items if pt == part and (pt, rel) not in failed]
            unused = sorted({rel.split('/')[2] for pt, rel in skipped
                             if pt == part == 'ui' and not os.path.isdir(os.path.dirname(c.p(rel)))})
            miss = sorted(rel for pt, rel in skipped if pt == part and not (part == 'ui' and rel.split('/')[2] in unused))
            diff = sorted(rel for pt, rel in changed if pt == part)
            total = len(rels) + len(miss) + len(diff)
            done = sum(1 for rel in rels if rel in st['files'] and os.path.isfile(c.p(rel))
                       and sha(c.p(rel)) == st['files'][rel]['patched_sha256'])
            status = 'complete' if done == total else 'partial' if done else 'none'
            result[part] = {'status': status, 'applied': done, 'total': total,
                            'missing_on_this_pc': miss, 'other_game_version': diff}
            if unused:
                result[part]['languages_not_played'] = unused
            worst = max(worst, {'complete': 0, 'partial': 1, 'none': 2}[status])
        none = {p for p, r in result.items() if r['status'] == 'none'}  # also drops a part an earlier run had installed
        if server_kept:
            none.add('server')
            result['server'] = {'status': 'kept', 'other_neverCrisis_files': server_kept}
        st['parts'] = sorted((set(st.get('parts', [])) | set(parts)) - none)
        st['last_result'] = result
        st['installed'] = datetime.datetime.now().astimezone().isoformat()
        c.save_state(st)
        c.log('install %s: %d files replaced' % (('complete', 'PARTIAL', 'FAILED')[worst], len(replaced)))
        for part, label in (('ui', 'UI 언어 캐시'), ('dialogue', '스토리 대사'), ('subtitle', '동영상 자막')):
            r = result.get(part)
            if not r:
                continue
            c.log('%s: %d개 중 %d개에 한국어 적용 (이 PC에 없음 %d, 게임 버전이 달라 적용 불가 %d)' % (
                label, r['total'], r['applied'], len(r['missing_on_this_pc']), len(r['other_game_version'])))
            for lang in r.get('languages_not_played', []):
                c.log('  → %s 언어 캐시 없음(제외): 게임을 이 언어로 실행한 적이 없으면 생기지 않으며, 다른 언어로 플레이하는 데는 '
                      '영향이 없습니다. 이 언어로 바꿔 타이틀 화면까지 실행한 뒤 Install.bat 을 다시 실행하면 적용됩니다.'
                      % {'En': '영어(En)', 'Ja': '일본어(Ja)'}.get(lang, lang))
            if r['missing_on_this_pc'] and part == 'ui':
                c.log('  → 이 PC에 없는 언어 캐시 파일: 서버와 게임을 타이틀 화면까지 실행하면 게임이 만듭니다. '
                      '그 뒤 Install.bat 을 다시 실행하면 적용됩니다.')
            elif r['missing_on_this_pc']:
                c.log('  → 이 PC에 없는 파일: 게임 데이터(octo 폴더)에 들어 있어야 하는 파일입니다. 서비스 종료로 게임이 다시 '
                      '받을 수 없으므로, 받은 게임 배포 파일의 octo 폴더가 빠짐없이 풀렸는지 확인하세요.')
            if r['other_game_version']:
                c.log('  → 버전이 다른 파일: 이 패치가 지원하는 ETERNAL V1.2 파일과 내용이 달라 다시 실행해도 적용되지 않습니다. '
                      '목록은 FF7EC_KO_Patch\\state2.json 의 last_result 에 있습니다.')
            if r['status'] == 'none':
                c.log('실패: %s 에 적용된 파일이 하나도 없습니다. 이 부분은 영어로 남습니다.' % label)
        if server_kept:
            c.log('서버: 게임 폴더에 더 새로운 NeverCrisis 서버가 있어 그대로 두었습니다(1.0.6f로 바꾸지 않음). '
                  '한국어 적용과는 관계없습니다.')
        return (0, 3, 2)[worst]
    except BaseException as ex:
        c.log('install FAILED (%s); rolling back %d files' % (ex, len(replaced)))
        for rel in replaced:
            shutil.copy2(os.path.join(c.game, *st['files'][rel]['backup'].split('/')), c.p(rel))
            st['files'].pop(rel, None)
        for t in temps:
            if os.path.exists(t):
                os.remove(t)
        c.save_state(st)
        c.log('rollback done')
        raise


def cmd_restore(c, a):
    busy = running()
    if busy:
        raise SystemExit('close the game and the server first (running: %s)' % ', '.join(busy))
    st = c.state()
    if not st or not (st['files'] or st.get('shortcut')):
        raise SystemExit('nothing installed by this tool')
    problems = []
    for rel, info in list(st['files'].items()):
        p = c.p(rel)
        cur = sha(p) if os.path.isfile(p) else None
        if info['part'] == 'server' and cur and not known_server(c, rel, cur, info):
            # the user unzipped a newer NeverCrisis over our server after installing: keep theirs
            c.log('server file %s is another NeverCrisis release now; left as is (backup kept)' % rel)
            st['files'].pop(rel)
            continue
        if cur not in (info['patched_sha256'], info['original_sha256']):
            problems.append(rel)
    if problems and not a.force:
        raise SystemExit('refusing: %d files changed after patching (e.g. %s); --force restores them anyway' % (len(problems), problems[0]))
    c.log('restore start (%d files)' % len(st['files']))
    for rel, info in list(st['files'].items()):
        p = c.p(rel)
        if os.path.isfile(p) and sha(p) == info['original_sha256']:
            continue
        tmp = p + '.ko_tmp'
        shutil.copyfile(os.path.join(c.game, *info['backup'].split('/')), tmp)
        os.replace(tmp, p)
        if sha(p) != info['original_sha256']:
            raise SystemExit('restored file does not match the original hash: ' + rel)
    remove_shortcut(c, st)
    os.replace(c.state_path, c.state_path + '.restored')
    c.log('restore complete; originals verified, backups kept in ' + c.backup)
    return 0


SAVED_GAME = os.path.join(HERE, 'game_path.txt')


def as_game(p):
    """The FF7EC game folder for a user-given path (the folder itself or its parent), or None."""
    p = (p or '').strip().strip('"')
    for cand in (p, os.path.join(p, 'FF7EC')):
        if cand and os.path.isfile(os.path.join(cand, 'FF7EC.exe')) and os.path.isfile(os.path.join(cand, *FONT_TARGET.split('/'))):
            return os.path.abspath(cand)
    return None


def pick_folder():
    """Ask the user for the game folder: Windows folder dialog, else typed input."""
    ps = ("Add-Type -AssemblyName System.Windows.Forms; $d=New-Object System.Windows.Forms.FolderBrowserDialog; "
          "$d.Description='FF7EC 게임 폴더를 선택하세요 (FF7EC.exe 가 있는 폴더)'; $d.ShowNewFolderButton=$false; "
          "if($d.ShowDialog() -eq 'OK'){[Console]::OutputEncoding=[Text.Encoding]::UTF8; Write-Output $d.SelectedPath}")
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-STA', '-Command', ps], capture_output=True, timeout=600)
        sel = r.stdout.decode('utf-8', 'replace').strip()
        if sel:
            return sel
    except Exception:
        pass
    if sys.stdin and sys.stdin.isatty():
        return input('FF7EC 게임 폴더 경로를 입력하세요 (FF7EC.exe 가 있는 폴더): ')
    return ''


def find_game(arg):
    if arg:
        g = as_game(arg)
        if not g:
            raise SystemExit('FF7EC.exe 와 FF7EC_Data 가 있는 게임 폴더가 아닙니다: ' + arg)
        return g
    cands = [os.environ.get('FF7EC_GAME')]
    if os.path.exists(SAVED_GAME):
        cands.append(open(SAVED_GAME, encoding='utf-8').read())
    p = HERE
    for _ in range(4):  # the patch folder may sit inside or next to the game folder
        p = os.path.dirname(p)
        cands.append(p)
    cands += [os.getcwd(), DEFAULT_GAME]
    for cand in cands:
        g = as_game(cand)
        if g:
            return g
    print('게임 폴더를 자동으로 찾지 못했습니다. 폴더 선택 창에서 FF7EC 폴더를 골라 주세요.')
    for _ in range(3):
        sel = pick_folder()
        if not sel.strip():
            break  # cancelled
        g = as_game(sel)
        if g:
            return g
        print('선택한 폴더에 FF7EC.exe 와 FF7EC_Data\\data.unity3d 가 없습니다: ' + sel)
    raise SystemExit('게임 폴더를 지정하지 않았습니다. 예: Install.bat --game "D:\\Games\\FF7EC"')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['status', 'install', 'restore'])
    ap.add_argument('--game', default=None, help='game folder (with FF7EC.exe); found automatically if omitted')
    ap.add_argument('--parts', default=','.join(ALL_PARTS))
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args(argv)
    game = find_game(a.game)
    print('game folder:', game)
    c = Ctx(game)
    rc = {'status': cmd_status, 'install': cmd_install, 'restore': cmd_restore}[a.cmd](c, a)
    if a.cmd == 'install' and rc in (0, 3):  # 3 = partially applied
        try:
            open(SAVED_GAME, 'w', encoding='utf-8').write(game)
        except OSError:
            pass
    return rc


if __name__ == '__main__':
    sys.exit(main())
