#!/usr/bin/python3
"""Выполнить задание в отдельном экземпляре REAPER на маке. На мак копирует macrender.py, лежит в ~/reaper-render.
  macrun.py <id задания> <проект.rpp от ~/reaper-render> [--slots N] [--timeout S] [--idle S] [--idle-max S] [--reaper PATH]
У каждого слота свой каталог настроек (-cfgfile): настройки и сессия пользователя не трогаются. Печатает ответ задания."""
import argparse, base64, fcntl, json, os, plistlib, re, shutil, struct, subprocess, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
# без устройства и буфера (coreaudiobs) REAPER на каждом запуске показывает диалог "You have not yet selected an audio
# device" и ждёт ответа; одних coreaudio*devnew мало.
# Частоту и буфер устройства не трогать (*use=0): на нём может играть REAPER пользователя.
INI = {'verchk': '0', 'coreaudiosrate': '48000', 'coreaudiosrateuse': '0', 'coreaudiobsuse': '0', 'splashfast': '1', 'coreaudiobs': '512',
       'coreaudioindevnew': '<default system devices>', 'coreaudiooutdevnew': '<default system devices>'}


AUDIO = ('coreaudioindevnew', 'coreaudiooutdevnew', 'coreaudiobs')   # без любого из них - диалог на экране пользователя


def ini_keys(lines):
    """{ключ: значение} секции [reaper]."""
    out, here = {}, False
    for l in lines:
        if l.startswith('['): here = l.strip() == '[reaper]'
        elif here and '=' in l: k, v = l.split('=', 1); out[k] = v
    return out


def audio_missing(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f: have = ini_keys(f.read().splitlines())
    except FileNotFoundError:
        have = {}
    return [k for k in AUDIO if not have.get(k)]


def write_ini(path):
    """Дописать ключи INI в секцию [reaper], не трогая остального, что накопил REAPER."""
    try:
        with open(path, encoding='utf-8', errors='replace') as f: lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []
    # прошлые вкладки не восстанавливать: .rpp задания уже удалён, и REAPER на старте показал бы окно "нет файла"
    lines = [l for l in lines if not l.startswith(('projecttab', 'lastproj', 'recent'))]
    if '[reaper]' not in lines: lines[:0] = ['[reaper]']
    i = lines.index('[reaper]') + 1
    end = next((k for k in range(i, len(lines)) if lines[k].startswith('[')), len(lines))
    have = {l.split('=', 1)[0] for l in lines[i:end] if l.split('=', 1)[-1]}
    lines[i:end] = [f'{k}={v}' for k, v in INI.items() if k not in have] + [
        l for l in lines[i:end] if l.split('=', 1)[0] not in INI or l.split('=', 1)[0] in have]
    with open(path, 'w', encoding='utf-8') as f: f.write('\n'.join(lines) + '\n')


def take_slot(n):
    """(номер, открытый lock-файл); замок держится, пока жив процесс."""
    while True:
        for i in range(n):
            f = open(os.path.join(ROOT, f'slot{i}.lock'), 'w')
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return i, f
            except BlockingIOError:
                f.close()
        time.sleep(0.5)


def idle():
    m = re.search(r'"HIDIdleTime" = (\d+)', subprocess.run(['ioreg', '-c', 'IOHIDSystem'], capture_output=True, text=True).stdout)
    return int(m[1]) / 1e9 if m else 1e9


def remap_samples(text, files):
    """Пути сэмплов ReaSamplOmatic5000 в .rpp - на маковские, до открытия: REAPER ищет их при загрузке и на каждый
    ненайденный показывает окно "Replace missing file". Состояние: заголовок (в нём размер), блок с путями, хвост."""
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        head_line = lines[i].strip()
        if head_line.startswith('<VST ') and 'ReaSamplOmatic' in head_line:
            j = i + 1
            while lines[j].strip() != '>': j += 1
            b64 = [l.strip() for l in lines[i + 1:j]]
            k = next(n for n, l in enumerate(b64) if len(l) < 128 or l.endswith('=')) + 1
            head = bytearray(b''.join(map(base64.b64decode, b64[:k])))
            data = b''.join(map(base64.b64decode, b64[k:]))
            size = struct.unpack_from('<I', head, len(head) - 12)[0]
            state, tail = data[:size], data[size:]
            for old, new in files.items(): state = state.replace(old.encode() + b'\0', new.encode() + b'\0')
            if state != data[:size]:
                struct.pack_into('<I', head, len(head) - 12, len(state))
                ind = lines[i + 1][:len(lines[i + 1]) - len(lines[i + 1].lstrip())]
                eol = '\r' if lines[i + 1].endswith('\r') else ''
                enc = lambda b: [ind + base64.b64encode(b[n:n + 96]).decode() + eol for n in range(0, len(b), 96)]
                lines[i + 1:j] = enc(bytes(head)) + enc(state) + enc(tail)
        i += 1
    return '\n'.join(lines)


FILE_IN_STATE = rb'(?:[A-Za-z]:\\|/)[^\x00]*?\.(?:wav|mp3|flac|ogg|aiff?)(?=\x00)'


def missing_files(text, folder, effects):
    """Чего REAPER не найдёт, открыв копию: медиа (FILE), файлы в состоянии VST (сэмплы RS5k, импульсы ReaVerb; путь
    Windows на маке не найдётся никогда) и JSFX - каждый <JS должен быть среди скопированных из shared/Effects."""
    text = text.replace('\r', '')
    gone = [f for f in re.findall(r'\n\s*FILE "([^"]+)"', text) if not os.path.isfile(os.path.join(folder, f))]
    for block in re.findall(r'<VST [^\n]*\n(.*?)\n\s*>\s*\n', text, re.S):
        blob = b''.join(base64.b64decode(l.strip()) for l in block.split('\n'))
        for m in re.findall(FILE_IN_STATE, blob, re.I):
            f = m.decode('utf-8', 'replace')
            if not os.path.isfile(f): gone.append(f)
    for quoted, plain in re.findall(r'<JS (?:"([^"]+)"|(\S+))', text):
        name = quoted or plain
        if name not in effects or not os.path.isfile(os.path.join(ROOT, 'shared', 'Effects', name)): gone.append('JSFX ' + name)
    return sorted(set(gone))


BLOCKED = 'blocked'   # файл в ~/reaper-render: после диалога не запускаться, пока человек не разобрал и не удалил


def alive(slot):
    """pid моих REAPER с настройками этого слота (прежний запуск не закрылся); чужие процессы не совпадают по пути."""
    return subprocess.run(['pgrep', '-f', f'cfgfile {ROOT}/slots/{slot}/reaper.ini'], capture_output=True, text=True).stdout.split()


# Строки проекта, которых не знает REAPER старее того, что его сохранил: на них он при загрузке показывает окно
# ("elements in the project that were not understood"). На звук не влияют: связь крутилок между FX и GUID мастера.
NEWER_KEYS = ('MULTIFXLINK', 'MASTER_TRACKID')


def reaper_version(reaper):
    with open(os.path.join(os.path.dirname(reaper), '..', 'Info.plist'), 'rb') as f:
        return plistlib.load(f)['CFBundleShortVersionString'].split('_')[0]


def downgrade(text, version):
    """Копия проекта от более нового REAPER: версия в первой строке - местная, незнакомые строки убраны."""
    head = re.match(r'<REAPER_PROJECT \S+ "(\d+)\.(\d+)[^"]*"', text)
    mine = tuple(map(int, version.split('.')[:2]))
    if not head or (int(head[1]), int(head[2])) <= mine: return text
    first, rest = text.split('\n', 1)
    first = re.sub(r'"[^"]*"', f'"{mine[0]}.{mine[1]:02d}/macOS-arm64"', first, count=1)
    return first + '\n' + re.sub(rf'(?m)^[ \t]*(?:{"|".join(NEWER_KEYS)}) [^\n]*\n', '', rest)


def prepare(job_dir, project, version=None):
    """Подменить сэмплы в копии проекта; вернуть, чего не хватает (тогда REAPER не запускать)."""
    with open(os.path.join(job_dir, 'job.json'), encoding='utf-8') as f: job = json.load(f)
    with open(project, 'rb') as f: text = f.read().decode('utf-8', 'surrogateescape')
    files = {w: os.path.join(ROOT, rel) for w, rel in job['files'].items()}
    text = remap_samples(text, files)
    if version: text = downgrade(text, version)
    with open(project, 'wb') as f: f.write(text.encode('utf-8', 'surrogateescape'))
    gone = [p for p in files.values() if not os.path.isfile(p)]
    gone += ['JSFX ' + n for n in job['effects'] if not os.path.isfile(os.path.join(ROOT, 'shared', 'Effects', n))]
    return sorted(set(gone + missing_files(text, os.path.dirname(project), set(job['effects']))))


def dialog(pid):
    """Висит ли процесс на модальном окне: 'box' - MessageBox, 'dialog' - любой модальный диалог, '' - нет."""
    out = subprocess.run(['sample', str(pid), '1'], capture_output=True, text=True).stdout
    if os.environ.get('MACRUN_STACKS'):   # только стеки вызовов, без содержимого памяти
        with open(os.environ['MACRUN_STACKS'], 'a') as f: f.write(f'==== {time.time():.0f}\n' + out.split('Total number in stack')[0][:6000])
    return 'box' if 'MessageBox(HWND' in out else 'dialog' if 'runModalForWindow' in out else ''


def launch(reaper, ini, job, project, timeout):
    res = os.path.join(job, 'result.txt')
    bad = audio_missing(ini)
    if bad: return f"ERR\nREAPER не запущен: в {ini} нет настроек аудио ({', '.join(bad)}) - он показал бы диалог и ждал"
    with open(os.path.join(job, 'reaper.log'), 'ab') as log:
        p = subprocess.Popen([reaper, '-cfgfile', ini, '-newinst', '-nosplash', project, os.path.join(job, 'mac.lua')],
                             stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        t0 = time.time(); check = t0 + 1
        seen = None
        while p.poll() is None and not os.path.exists(res) and time.time() - t0 < timeout:
            time.sleep(0.2)
            if seen is None and os.path.exists(os.path.join(job, 'started')): seen = time.time() - t0
            if time.time() < check: continue
            kind = dialog(p.pid)   # сам замер ~1 с: пока проект грузится, он идёт без пауз
            if seen is None and os.path.exists(os.path.join(job, 'started')): seen = time.time() - t0
            # пока проект грузится, модален только вопрос ("Replace missing file"); позже модально и окно рендера
            if p.poll() is None and (kind == 'box' or (kind and seen is None)):
                p.kill(); p.wait()   # только свой процесс
                why = f'REAPER показал окно-диалог на {time.time() - t0:.0f}-й с и был закрыт'
                with open(os.path.join(ROOT, BLOCKED), 'w') as f: f.write(f'{time.ctime()}: {why}, задание {os.path.basename(job)}\n')
                return (f'ERR\n{why}. Новые запуски запрещены, пока не разобрано: {ROOT}/{BLOCKED}. Возможное: нет плагина '
                        'или файла, в буфере обмена мака лицензионный ключ REAPER ("License Key Detected")')
            check = time.time() + (0 if seen is None else 5)
        done = time.time() - t0
        try:
            p.wait(20 if os.path.exists(res) else 0.1)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait()   # только свой процесс: диалог или зависание
    if not os.path.exists(res):
        return f'ERR\nREAPER не ответил за {timeout:.0f} с (диалог или падение), код {p.returncode}'
    with open(res, encoding='utf-8', errors='replace') as f: text = f.read()
    return text + f'\nTIME\tпроект открыт {seen or 0:.0f} с, ответ {done:.0f} с, выход {time.time() - t0:.0f} с'


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('id'); ap.add_argument('project')
    ap.add_argument('--slots', type=int, default=3); ap.add_argument('--timeout', type=float, default=900)
    ap.add_argument('--idle', type=float, default=30); ap.add_argument('--idle-max', type=float, default=600)
    ap.add_argument('--reaper', default='/Applications/REAPER.app/Contents/MacOS/REAPER')
    a = ap.parse_args(argv)
    job = os.path.join(ROOT, 'jobs', a.id)
    if os.path.exists(os.path.join(ROOT, BLOCKED)):
        with open(os.path.join(ROOT, BLOCKED)) as f: why = f.read().strip()
        print(f'ERR\nREAPER не запущен: запрет после окна-диалога ({why}). Разобрать и удалить {ROOT}/{BLOCKED}'); return
    gone = prepare(job, os.path.join(ROOT, a.project), reaper_version(a.reaper))
    if gone:   # REAPER спросил бы про каждый такой файл окном на экране пользователя
        print('ERR\nREAPER не запущен: на маке нет файлов проекта: ' + ', '.join(gone[:5])); return
    t0 = time.time(); n, lock = take_slot(a.slots); waited = time.time() - t0
    slot = os.path.join(ROOT, 'slots', str(n)); ini = os.path.join(slot, 'reaper.ini')
    if alive(n):
        print(f'ERR\nREAPER не запущен: в слоте {n} ещё жив мой прежний экземпляр, pid {" ".join(alive(n))}'); return
    os.makedirs(slot, exist_ok=True); write_ini(ini)
    with open(os.path.join(job, 'code.lua'), encoding='utf-8') as f: code = f.read()
    with open(os.path.join(job, 'code.lua'), 'w', encoding='utf-8') as f: f.write(code.replace('@ROOT@', ROOT))
    # окно нового экземпляра выходит вперёд: дать пользователю мака --idle секунд простоя
    t1 = time.time()
    while idle() < a.idle:
        if time.time() - t1 > a.idle_max: print(f'ERR\nREAPER не запущен: пользователь мака не отходил {a.idle:.0f} с за {a.idle_max:.0f} с'); return
        time.sleep(1)
    if not os.path.exists(os.path.join(slot, 'reaper-install-rev.txt')):   # новый слот: REAPER раскладывает свои Effects
        init = os.path.join(job, 'init'); os.makedirs(init, exist_ok=True)
        for x in ('mac.lua', 'bridge.lua'): shutil.copy(os.path.join(job, x), init)
        with open(os.path.join(init, 'code.lua'), 'w') as f: f.write('out("init")')
        launch(a.reaper, ini, init, '-new', a.timeout)
    with open(os.path.join(job, 'job.json'), encoding='utf-8') as f: effects = json.load(f)['effects']
    for name in effects:   # JSFX той же версии, что на nb
        dst = os.path.join(slot, 'Effects', name); os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, 'shared', 'Effects', name), dst)
    t2 = time.time()
    print(launch(a.reaper, ini, job, os.path.join(ROOT, a.project), a.timeout))
    print(f'MAC\tслот {n}\tждал слот {waited:.0f} с, простой {t2 - t1:.0f} с, REAPER {time.time() - t2:.1f} с')


if __name__ == '__main__':
    main()
