#!/usr/bin/env python3
"""Локальная часть macrender.sh: проверить, что всё нужное проекту есть на маке, скопировать, отрендерить, скачать.

Что берётся с nb (scp, мост и очередь не нужны, кэш в ~/.cache/reaper-song/nb): JSFX проекта и сэмплы
ReaSamplOmatic5000. Плагины, которых на маке нет, - стемы freeze-mac/ (freeze.sh --mac). Чего нет - отказ до запуска.
"""
import argparse, base64, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, uuid

DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR)
import chain, freezelib

CACHE = os.environ.get('MACRENDER_CACHE') or os.path.expanduser('~/.cache/reaper-song/nb')
ROOT = 'reaper-render'   # папка на маке, от домашней
SAMPLE = re.compile(rb'[A-Za-z]:\\[^\x00]*?\.(?:wav|mp3|flac|ogg|aiff?)(?=\x00)', re.I)
PS = r'''[Console]::OutputEncoding = [Text.Encoding]::UTF8
$i = 0
foreach ($p in @(__LIST__)) {
  $f = Get-Item -LiteralPath $p.Replace('%APPDATA%', $env:APPDATA) -ErrorAction SilentlyContinue
  if ($f) { "$i|$($f.Length)|$($f.LastWriteTimeUtc.Ticks)|$($f.FullName)" } else { "$i|-" }
  $i++
}
'''


def q(s): return f'[==[{s}]==]'


def fail(msg): sys.exit(f'macrender: {msg}')


# ---- разбор проекта ----

def track_state(track_text, name, mutes, solos):
    """Будет ли трек звучать после правок --mute/--solo."""
    m = re.search(r'\n\s*MUTESOLO (\d)', track_text)
    muted = bool(m and m.group(1) == '1')
    if name in mutes: muted = mutes[name]
    return not muted and (not solos or name in solos)


def fx_paths(fx_text):
    """Пути к файлам внутри состояния VST (base64, каждая строка декодируется сама)."""
    blob = b''
    for line in fx_text.split('\n')[2:]:
        s = line.strip()
        if s == '>': break
        try: blob += base64.b64decode(s, validate=True)
        except ValueError: pass
    return [p.decode('utf-8', 'replace') for p in SAMPLE.findall(blob)]


def strip_missing(text):
    """Копия проекта без плагинов, которых нет на маке: на них REAPER при открытии показывает модальное окно и ждёт."""
    lines = text.split('\n')
    starts = [i for i, l in enumerate(lines) if (l.split() or [''])[0] in ('<FXCHAIN', '<FXCHAIN_REC', '<MASTERFXLIST', '<TAKEFX')]
    for cs in reversed(starts):
        for s, e, _ in reversed(chain.entries(lines, cs, chain.block_end(lines, cs))):
            fx = freezelib.fx_blocks('\n'.join(lines[s:e]).replace('\r', ''))
            if fx and freezelib.mac_missing(fx[0]): del lines[s:e]
    return '\n'.join(lines)


def needs(rpp_text, folder, mutes, solos, nomaster, stems, addfx, itemvol):
    """Что нужно рендеру: sounding (номера треков), jsfx, samples, freeze [(index, point, key, wav)], media."""
    if stems: solos = []   # stems.lua соло снимает
    mac = {e['index']: e for e in freezelib.plan(rpp_text, mac=True)}
    plain = {e['index']: e for e in freezelib.plan(rpp_text)}
    # REAPER читает проект целиком: файлы и JSFX нужны всем дорожкам (иначе модальное окно), отказ - только по звучащим
    sounding, jsfx, samples, frozen, media, missing, chains = [], set(), set(), [], set(), [], []
    for t in freezelib.split_tracks(rpp_text):
        sound = track_state(t['text'], t['name'], mutes, solos)
        if sound: sounding.append(t['index'])
        fxs = freezelib.track_fx(t['text'])
        entry, point = mac.get(t['index']) if sound else None, -1
        if entry:
            if re.search(r'\n\s*<(VOL|PAN|WIDTH)ENV', t['text']):
                fail(f"{t['name']}: огибающая на треке со стемом freeze-mac применилась бы дважды - такую песню рендерить на nb")
            if t['name'] in itemvol: fail(f"--itemvol {t['name']}: трек подставляется стемом после инструмента - рендерить на nb")
            point = entry['point']
            # годится и обычная заморозка freeze/, если её точка та же (отпечаток совпал)
            ready = next((e for e in (entry, plain.get(t['index']))
                          if e and e['key'] == entry['key'] and freezelib.freeze_status(folder, e) == 'ok'), None)
            # strip_missing() вырежет отсутствующие плагины из копии: номер точки в ней меньше
            if ready: frozen.append((t['index'], point - sum(map(freezelib.mac_missing, fxs[:point + 1])), entry['key'],
                                     os.path.join(folder, ready['file'])))
            else: missing.append(f"{t['name']} ({entry['after']})")
        for item in freezelib._items(t['text']):
            media.update(re.findall(r'\n\s*FILE "([^"]+)"', item))
        chains.append((t['name'], fxs, sound and not re.search(r'\n\s*FX 0\b', t['text']), point))
    master_on = not nomaster and not re.search(r'\n\s*MASTER_FX 0\b', rpp_text.replace('\r', ''))
    chains.append(('master', freezelib.master_fx(rpp_text), master_on, -1))
    for name, fxs, live, point in chains:
        for i, fx in enumerate(fxs):
            if fx['kind'] == 'JS': jsfx.add(fx['name']); continue
            heard = live and i > point and not fx['bypass']
            if freezelib.mac_missing(fx):
                if heard: fail(f"{name}: на маке нет {fx['name']} и стемом его не заменить - рендерить на nb")
                continue
            paths = fx_paths(fx['text'])
            if paths and 'ReaSamplOmatic' not in fx['name']:
                if heard: fail(f"{name}: {fx['name']} ссылается на файл ({paths[0]}), подменять такие пути не умею - рендерить на nb")
                continue
            samples.update(paths)
    if missing:
        proj = os.path.basename(folder.rstrip('/'))
        fail(f"нет актуального стема для: {', '.join(missing)}. Сделать на nb (один раз, пока не менялись ноты):\n"
             f"  python3 reaperq.py take nb \"mac freeze\"   # фоном\n"
             f"  bash freeze.sh \"{folder}\" --mac --proj \"{proj}\"\n  python3 reaperq.py release nb")
    for spec in addfx:
        fx = spec.split(':', 1)[1].rsplit('@', 1)[0]
        if fx.startswith('JS:'): jsfx.add(fx[3:].strip())
        elif '(Cockos)' not in fx and not fx.startswith('Rea'): fail(f'--addfx {spec}: на маке только JSFX и плагины REAPER')
    bad = [f for f in media if re.match(r'([A-Za-z]:|[\\/])', f)]
    if bad: fail(f'абсолютный путь к медиа, на мак не переносится: {bad[0]}')
    media = sorted(f.replace('\\', '/') for f in media)
    gone = [f for f in media if not os.path.isfile(os.path.join(folder, f))]
    if gone: fail(f"нет медиафайлов в локальной папке (fetch.sh): {', '.join(gone)}")
    return dict(sounding=sounding, jsfx=sorted(jsfx), samples=sorted(samples), freeze=frozen, media=media)


# ---- файлы с nb ----

def nb_fetch(paths):
    """{путь на nb: локальный файл в кэше}. Перекачивает только изменившиеся (размер и время); nb недоступен - кэш."""
    if not paths: return {}
    host = os.environ['REAPER_NB_HOST']
    local = {p: os.path.join(CACHE, 'files', re.sub(r'[%:]', '', p).replace('\\', '/').lstrip('/')) for p in paths}
    man = os.path.join(CACHE, 'manifest.json')
    try:
        with open(man, encoding='utf-8') as f: seen = json.load(f)
    except (FileNotFoundError, ValueError):
        seen = {}
    with tempfile.TemporaryDirectory() as tmp:
        ps = os.path.join(tmp, 'f.ps1'); remote = f'reaper-mac-files-{uuid.uuid4().hex[:8]}.ps1'
        lst = ', '.join("'" + p.replace("'", "''") + "'" for p in paths)
        with open(ps, 'w', encoding='utf-8-sig') as f: f.write(PS.replace('__LIST__', lst))
        ok = subprocess.run(['scp', '-q', '-o', 'ConnectTimeout=10', ps, f'{host}:{remote}']).returncode == 0
        r = ok and subprocess.run(['ssh', host, f'powershell -NoProfile -ExecutionPolicy Bypass -File {remote} & del {remote}'],
                                  capture_output=True, text=True, encoding='utf-8', errors='replace')
    if not ok or r.returncode:
        gone = [p for p in paths if not os.path.exists(local[p])]
        if gone: fail(f'nb недоступен, а в кэше нет: {gone[0]}')
        print('nb недоступен: JSFX и сэмплы из кэша')
        return local
    for line in r.stdout.splitlines():
        part = line.strip().split('|', 3)
        if len(part) < 2 or not part[0].isdigit(): continue
        p = paths[int(part[0])]
        if part[1] == '-': fail(f'на nb нет файла {p}')
        stamp = part[1:3]
        if seen.get(p) != stamp or not os.path.exists(local[p]):
            os.makedirs(os.path.dirname(local[p]), exist_ok=True)
            subprocess.run(['scp', '-q', f"{host}:{part[3].replace(chr(92), '/')}", local[p]], check=True)
            seen[p] = stamp
    os.makedirs(CACHE, exist_ok=True)
    with open(man + f'.{os.getpid()}', 'w', encoding='utf-8') as f: json.dump(seen, f, ensure_ascii=False)
    os.replace(man + f'.{os.getpid()}', man)
    return local


def nb_jsfx(names):
    """{имя JSFX: файл в кэше}, вместе с импортами."""
    out, todo = {}, list(names)
    while todo:
        got = nb_fetch([f'%APPDATA%\\REAPER\\Effects\\{n}'.replace('/', '\\') for n in todo])
        more = []
        for n, path in zip(todo, got.values()):
            out[n] = path
            with open(path, encoding='utf-8', errors='replace') as f:
                for imp in re.findall(r'^import\s+(.+?)\s*$', f.read(), re.M):
                    dep = os.path.normpath(os.path.join(os.path.dirname(n), imp)).replace('\\', '/')
                    if dep not in out and dep not in todo: more.append(dep)
        todo = more
    return out


# ---- задание ----

def lua_job(a, need, jid):
    out = f'@ROOT@/jobs/{jid}/out/'
    lines = [f'local P = {{out = {q(out)}, freeze = {{}}, sounding = {{}}}}']
    lines += [f'P.sounding[{i}] = true' for i in need['sounding']]
    lines += [f'table.insert(P.freeze, {{index = {i}, point = {p}, wav = {q(f"@ROOT@/projects/{a.pid}/freeze-mac/{k[:16]}.wav")}}})'
              for i, p, k, _ in need['freeze']]
    lists = 'solo = {}, mute = {}, bypass = {}, addfx = {}, copyfx = {}, set = {}, vol = {}, itemvol = {}'
    nm = 'true' if a.nomaster else 'false'
    if a.stems:
        lines.append(f'local A = {{mode = "before", name = {q(a.name)}, dir = {q(out + "stems/")}, proj = "", nomaster = {nm}, {lists}}}')
    else:
        lines.append(f'local A = {{name = {q(a.name)}, nomaster = {nm}, final = false, {lists}}}')
    with open(a.edits_lua, encoding='utf-8') as f: lines.append(f.read())
    for part in ('temp.lua', 'macprep.lua', 'stems.lua' if a.stems else 'render.lua'):
        with open(os.path.join(DIR, 'bridge', part), encoding='utf-8') as f: lines.append(f.read())
    return '\n'.join(lines)


def link(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.symlink(os.path.abspath(src), dst)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder'); ap.add_argument('name'); ap.add_argument('out', nargs='?')
    ap.add_argument('--edits-lua', required=True); ap.add_argument('--rpp')
    for k in ('solo', 'mute', 'bypass', 'addfx', 'copyfx', 'set', 'vol', 'itemvol'): ap.add_argument(f'--{k}', action='append', default=[])
    ap.add_argument('--nomaster', action='store_true'); ap.add_argument('--stems', action='store_true')
    ap.add_argument('--keep', action='store_true'); ap.add_argument('--calib')
    a = ap.parse_args(argv)
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', a.name): fail(f'имя только латиницей: {a.name}')
    t0 = time.time()
    folder = os.path.abspath(a.folder); rpp = freezelib.find_rpp(folder, a.rpp)
    with open(rpp, 'rb') as f: raw = f.read()
    text = raw.decode('utf-8', 'replace')
    need = needs(text, folder, {s.rsplit('=', 1)[0]: s.rsplit('=', 1)[1] != '0' for s in a.mute}, a.solo, a.nomaster, a.stems,
                 a.addfx, {s.rsplit('=', 1)[0] for s in a.itemvol})
    jsfx, samples = nb_jsfx(need['jsfx']), nb_fetch(need['samples'])
    t_nb = time.time()

    host = os.environ['REAPER_MAC_HOST']
    a.pid = hashlib.sha1(os.path.basename(folder).encode()).hexdigest()[:12]
    jid = f'{int(t0)}-{uuid.uuid4().hex[:6]}'
    local = os.path.abspath(a.out or os.path.join(tempfile.gettempdir(), 'reaper-song', 'render'))
    os.makedirs(local, exist_ok=True)
    stage = tempfile.mkdtemp(prefix='macrender-')
    try:
        proj, job = os.path.join(stage, 'projects', a.pid), os.path.join(stage, 'jobs', jid)
        for f in need['media']: link(os.path.join(folder, f), os.path.join(proj, f))
        for _, _, k, wav in need['freeze']: link(wav, os.path.join(proj, 'freeze-mac', f'{k[:16]}.wav'))
        for n, path in jsfx.items(): link(path, os.path.join(stage, 'shared', 'Effects', n))
        for path in samples.values(): link(path, os.path.join(stage, 'shared', 'files', os.path.relpath(path, os.path.join(CACHE, 'files'))))
        link(os.path.join(DIR, 'macrun.py'), os.path.join(stage, 'macrun.py'))
        for x in ('mac.lua', 'bridge.lua'): link(os.path.join(DIR, 'bridge', x), os.path.join(job, x))
        files = {w: 'shared/files/' + os.path.relpath(l, os.path.join(CACHE, 'files')) for w, l in samples.items()}
        with open(os.path.join(job, 'job.json'), 'w', encoding='utf-8') as f: json.dump({'effects': sorted(jsfx), 'files': files}, f)
        with open(os.path.join(job, 'code.lua'), 'w', encoding='utf-8') as f: f.write(lua_job(a, need, jid))
        os.makedirs(proj, exist_ok=True)
        copy = strip_missing(raw.decode('utf-8', 'surrogateescape'))
        copy = re.sub(r'(\n\s*FILE ")([^"]+)', lambda m: m[1] + m[2].replace('\\', '/'), copy)   # мак не обязан понимать \
        with open(os.path.join(proj, f'job-{jid}.rpp'), 'wb') as f: f.write(copy.encode('utf-8', 'surrogateescape'))
        subprocess.run(['rsync', '-rtL', stage + '/', f'{host}:{ROOT}/'], check=True)
    finally:
        shutil.rmtree(stage)
    t_copy = time.time()

    cmd = (f'/usr/bin/python3 {ROOT}/macrun.py {jid} projects/{a.pid}/job-{jid}.rpp --slots {int(os.environ.get("MACRENDER_SLOTS", 2))}'
           f' --idle {float(os.environ.get("MACRENDER_IDLE", 30))} --idle-max {float(os.environ.get("MACRENDER_IDLE_MAX", 600))}')
    if os.environ.get('MACRENDER_STACKS'): cmd = f'MACRUN_STACKS={ROOT}/stacks.txt ' + cmd
    if os.environ.get('MACRENDER_REAPER'): cmd += " --reaper '" + os.environ['MACRENDER_REAPER'].replace("'", "'\\''") + "'"
    r = subprocess.run(['ssh', host, cmd], capture_output=True, text=True, encoding='utf-8', errors='replace')
    t_run = time.time()
    try:
        lines = r.stdout.splitlines()
        if r.returncode or not lines or lines[0] != 'OK':
            fail(f'рендер на маке не прошёл:\n{r.stdout}{r.stderr}')
        rows = [l.split('\t') for l in lines[1:]]
        for row in rows:
            if row[0] not in ('DEST', 'MASTER', 'STEM', '') and not row[0].startswith('dirty'): print('\t'.join(row))
        back = tempfile.mkdtemp(prefix='macrender-out-')
        subprocess.run(['rsync', '-rt', f'{host}:{ROOT}/jobs/{jid}/out/', back + '/'], check=True)
        got = lambda p: os.path.join(back, p.split(f'/jobs/{jid}/out/', 1)[1])
        files, stems = [], []
        for row in rows:
            if row[0] in ('DEST', 'MASTER'):
                files.insert(0, os.path.join(local, a.name + os.path.splitext(row[1])[1]))
                shutil.move(got(row[1]), files[0])
            elif row[0] == 'STEM':
                f = os.path.join(local, f"{a.name}_{row[3].replace(' ', '_')}{os.path.splitext(row[2])[1]}")
                shutil.move(got(row[2]), f); files.append(f); stems.append((row[3], f))
        shutil.rmtree(back)
    finally:
        if not os.environ.get('MACRENDER_KEEPJOB'):
            subprocess.run(['ssh', host, f'rm -rf {ROOT}/jobs/{jid}; rm -f {ROOT}/projects/{a.pid}/job-{jid}.rpp {ROOT}/projects/{a.pid}/job-{jid}.rpp-bak'])
    if a.keep:
        nb = f"C:/rec/2026/{os.path.basename(files[0])}"
        subprocess.run(['scp', '-q', files[0], f"{os.environ['REAPER_NB_HOST']}:{nb}"], check=True)
        print(f'на nb: {nb}')
    print(f'время: {time.time() - t0:.0f} с (nb {t_nb - t0:.0f}, копирование {t_copy - t_nb:.0f}, мак {t_run - t_copy:.0f}, '
          f'скачивание {time.time() - t_run:.0f})', flush=True)
    subprocess.run(['uv', 'run', '-q', os.path.join(DIR, 'measure.py'), *files], check=True)
    if a.stems and a.calib:
        subprocess.run(['uv', 'run', '-q', os.path.join(DIR, 'calib.py'), a.calib, '--master', files[0],
                        *[x for n, f in stems for x in ('--stem', f'{n}={f}')]], check=True)


if __name__ == '__main__':
    main()
