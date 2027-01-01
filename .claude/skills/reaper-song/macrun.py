#!/usr/bin/python3
"""Выполнить задание в отдельном экземпляре REAPER на маке. На мак копирует macrender.py, лежит в ~/reaper-render.
  macrun.py <id задания> <проект.rpp от ~/reaper-render> [--slots N] [--timeout S] [--idle S] [--idle-max S] [--reaper PATH]
У каждого слота свой каталог настроек (-cfgfile): настройки и сессия пользователя не трогаются. Печатает ответ задания."""
import argparse, base64, fcntl, json, os, re, shutil, struct, subprocess, sys, time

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


def missing_files(text, folder):
    """Файлы, которые REAPER не найдёт при открытии проекта: медиа и пути Windows, оставшиеся в состоянии VST."""
    gone = [f for f in re.findall(r'\n\s*FILE "([^"]+)"', text) if not os.path.isfile(os.path.join(folder, f))]
    for block in re.findall(r'<VST [^\n]*\n(.*?)\n\s*>\s*\n', text, re.S):
        blob = b''.join(base64.b64decode(l.strip()) for l in block.split('\n'))
        gone += [m.decode('utf-8', 'replace') for m in re.findall(rb'[A-Za-z]:\\[^\x00]*?\.(?:wav|mp3|flac|ogg|aiff?)(?=\x00)', blob, re.I)]
    return gone


def prepare(job_dir, project):
    """Подменить сэмплы в копии проекта; вернуть, чего не хватает (тогда REAPER не запускать)."""
    with open(os.path.join(job_dir, 'job.json'), encoding='utf-8') as f: job = json.load(f)
    with open(project, 'rb') as f: text = f.read().decode('utf-8', 'surrogateescape')
    files = {w: os.path.join(ROOT, rel) for w, rel in job['files'].items()}
    text = remap_samples(text, files)
    with open(project, 'wb') as f: f.write(text.encode('utf-8', 'surrogateescape'))
    return [p for p in files.values() if not os.path.isfile(p)] + missing_files(text, os.path.dirname(project))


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
        t0 = time.time(); check = t0 + 12; asked = 0
        seen = None
        while p.poll() is None and not os.path.exists(res) and time.time() - t0 < timeout:
            time.sleep(0.2)
            if seen is None and os.path.exists(os.path.join(job, 'started')): seen = time.time() - t0
            if time.time() > check:
                check = time.time() + 4; kind = dialog(p.pid)
                # пока проект грузится, модален любой вопрос ("Replace missing file"); позже модально и окно рендера
                asked = asked + 1 if kind == 'box' or (kind and seen is None) else 0
                if asked > 1:   # окно дважды подряд: ответить некому, не держать его на экране пользователя
                    p.kill(); p.wait()
                    return ('ERR\nREAPER показал модальное окно и ждал ответа - экземпляр закрыт. Возможное: в буфере обмена мака лежит '
                            'лицензионный ключ REAPER ("License Key Detected") - скопировать что-нибудь другое. Ещё: нет плагина или файла')
        done = time.time() - t0
        try:
            p.wait(20 if os.path.exists(res) else 0.1)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait()   # только свой процесс: диалог или зависание
    if not os.path.exists(res):
        return f'ERR\nREAPER не ответил за {timeout:.0f} с (диалог или падение), код {p.returncode}'
    with open(res, encoding='utf-8', errors='replace') as f: text = f.read()
    return text + f'\nTIME\tпроект открыт {seen or 0:.0f} с, ответ {done:.0f} с, выход {time.time() - t0:.0f} с'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('id'); ap.add_argument('project')
    ap.add_argument('--slots', type=int, default=3); ap.add_argument('--timeout', type=float, default=900)
    ap.add_argument('--idle', type=float, default=30); ap.add_argument('--idle-max', type=float, default=60)
    ap.add_argument('--reaper', default='/Applications/REAPER.app/Contents/MacOS/REAPER')
    a = ap.parse_args()
    job = os.path.join(ROOT, 'jobs', a.id)
    t0 = time.time(); n, lock = take_slot(a.slots); waited = time.time() - t0
    slot = os.path.join(ROOT, 'slots', str(n)); ini = os.path.join(slot, 'reaper.ini')
    os.makedirs(slot, exist_ok=True); write_ini(ini)
    with open(os.path.join(job, 'code.lua'), encoding='utf-8') as f: code = f.read()
    with open(os.path.join(job, 'code.lua'), 'w', encoding='utf-8') as f: f.write(code.replace('@ROOT@', ROOT))
    # окно нового экземпляра выходит вперёд: дать пользователю мака --idle секунд простоя
    t1 = time.time()
    while idle() < a.idle and time.time() - t1 < a.idle_max: time.sleep(2)
    if not os.path.exists(os.path.join(slot, 'reaper-install-rev.txt')):   # новый слот: REAPER раскладывает свои Effects
        init = os.path.join(job, 'init'); os.makedirs(init, exist_ok=True)
        for x in ('mac.lua', 'bridge.lua'): shutil.copy(os.path.join(job, x), init)
        with open(os.path.join(init, 'code.lua'), 'w') as f: f.write('out("init")')
        launch(a.reaper, ini, init, '-new', a.timeout)
    gone = prepare(job, os.path.join(ROOT, a.project))
    if gone:   # REAPER спросил бы про каждый такой файл окном на экране пользователя
        print('ERR\nREAPER не запущен: на маке нет файлов проекта: ' + ', '.join(gone[:5])); return
    with open(os.path.join(job, 'job.json'), encoding='utf-8') as f: effects = json.load(f)['effects']
    for name in effects:   # JSFX той же версии, что на nb
        dst = os.path.join(slot, 'Effects', name); os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, 'shared', 'Effects', name), dst)
    t2 = time.time()
    print(launch(a.reaper, ini, job, os.path.join(ROOT, a.project), a.timeout))
    print(f'MAC\tслот {n}\tждал слот {waited:.0f} с, простой {t2 - t1:.0f} с, REAPER {time.time() - t2:.1f} с')


if __name__ == '__main__':
    main()
