"""macrender: заморозка для мака, отказ на том, чего на маке нет, Lua задания, общий разбор правок, настройки REAPER."""
import argparse, base64, json, os, plistlib, shutil, struct, subprocess, time

import pytest

import freezelib, macrender, macrun
from conftest import SKILL

WIN = 'C:\\Users\\u\\AppData\\Roaming\\REAPER\\Data\\reaper-song\\bass\\bass_28.wav'


def vst(name, blob=b'\x01\x02\x03', bypass=0):
    b = base64.b64encode(blob).decode()
    return [f'      BYPASS {bypass} 0 0', f'      <VST "{name}" x.dll 0 "" 1<2> ""'] + \
           ['        ' + b[i:i + 128] for i in range(0, len(b), 128)] + ['      >', '      WAK 0 0']


def js(name):
    return ['      BYPASS 0 0 0', f'      <JS {name} ""', '        ' + ' '.join(['0'] * 64), '      >', '      WAK 0 0']


def track(name, fx, mute=0, extra=(), item=('      <SOURCE MIDI', '      >')):
    return ['  <TRACK {0}', f'    NAME {name}', f'    MUTESOLO {mute} 0 0', '    FX 1', *extra, '    <FXCHAIN', *sum(fx, []), '    >',
            '    <ITEM', *item, '    >', '  >']


def rpp(*tracks, master=()):
    return '\n'.join(['<REAPER_PROJECT 0.1', '  <MASTERFXLIST', *[l[2:] for l in sum(master, [])], '  >', *sum(tracks, []), '>'])


PIANO = [vst('VSTi: 4Front Piano Module (4Front)'), js('sstillwell/hpflpf'), vst('VST: ReaVerb (Cockos)')]
GUITAR = track('guitar', [js('popstas/guitar_noise_gate.jsfx'), vst('VST: ReaVerb (Cockos)')],
               item=('      <SOURCE WAVE', '        FILE "Media\\g.wav"', '      >'))
BASS = track('bass', [vst('VSTi: ReaSamplOmatic5000 (Cockos)', b'head' + WIN.encode() + b'\0tail'), js('sstillwell/1175')])


def need(text, folder, mutes=None, solos=(), stems=False, addfx=(), itemvol=()):
    return macrender.needs(text, str(folder), mutes or {}, list(solos), False, stems, list(addfx), set(itemvol))


@pytest.fixture
def folder(tmp_path):
    (tmp_path / 'Media').mkdir(); (tmp_path / 'Media' / 'g.wav').write_bytes(b'x')
    return tmp_path


def freeze(folder, text, names):
    (folder / 'freeze-mac').mkdir(exist_ok=True)
    plan = freezelib.plan(text, mac=True)
    for e in plan: (folder / e['file']).write_bytes(b'x')
    freezelib.save_json(str(folder / 'freeze-mac'), 'freeze.json', {'tracks': {str(e['index']): e for e in plan if e['name'] in names}})


def test_mac_plan_stops_at_missing_plugin_and_keeps_muted():
    text = rpp(GUITAR, track('piano', PIANO), track('alt', PIANO, mute=1), BASS)
    assert [(e['name'], e['point'], e['file']) for e in freezelib.plan(text, mac=True)] == \
        [('piano', 0, 'freeze-mac/02.wav'), ('alt', 0, 'freeze-mac/03.wav')]
    # заморозка модели не изменилась: до последнего VST, заглушенные не берутся
    assert [(e['name'], e['point'], e['file']) for e in freezelib.plan(text)] == \
        [('piano', 0, 'freeze/02.wav'), ('bass', 0, 'freeze/04.wav')]


def test_strip_missing_removes_whole_fx_entry():
    text = rpp(GUITAR, track('piano', PIANO, mute=1), master=[vst('VST: Limiter (x)'), js('loser/MGA_JSLimiterST')]).replace('\n', '\r\n')
    out = macrender.strip_missing(text)
    assert '4Front' not in out and 'Limiter (x)' not in out and out.count('WAK') == text.count('WAK') - 2
    assert [f['name'] for f in freezelib.track_fx(freezelib.split_tracks(out)[1]['text'])] == ['sstillwell/hpflpf', 'VST: ReaVerb (Cockos)']
    assert out.count('\r\n') == out.count('\n')


def test_missing_stem_refused_until_frozen(folder):
    text = rpp(GUITAR, track('piano', PIANO))
    with pytest.raises(SystemExit) as e: need(text, folder)
    assert 'freeze.sh' in str(e.value) and '--mac' in str(e.value)
    freeze(folder, text, ['piano'])
    got = need(text, folder)
    assert [(i, p) for i, p, _, _ in got['freeze']] == [(1, -1)]   # 4Front из копии вырезан: до точки нечего удалять
    assert got['jsfx'] == ['popstas/guitar_noise_gate.jsfx', 'sstillwell/hpflpf'] and got['media'] == ['Media/g.wav']
    # перекрутили инструмент - стем устарел
    with pytest.raises(SystemExit): need(text.replace('AQID', 'AQIE'), folder)
    with pytest.raises(SystemExit): need(text, folder, itemvol=['piano'])


def test_ordinary_freeze_reused_when_same_point(folder):
    text = rpp(GUITAR, track('piano', PIANO))
    (folder / 'freeze').mkdir(); (folder / 'freeze' / '02.wav').write_bytes(b'x')
    freezelib.save_json(str(folder / 'freeze'), 'freeze.json', {'tracks': {str(e['index']): e for e in freezelib.plan(text)}})
    assert need(text, folder)['freeze'][0][3] == str(folder / 'freeze' / '02.wav')


def test_muted_track_needs_nothing_until_unmuted(folder):
    text = rpp(GUITAR, track('piano', PIANO, mute=1), BASS)
    got = need(text, folder)
    assert got['sounding'] == [0, 2] and got['samples'] == [WIN]
    with pytest.raises(SystemExit): need(text, folder, mutes={'piano': False})
    got = need(text, folder, solos=['guitar'])   # не звучат, но REAPER их прочтёт: файлы всё равно нужны
    assert got['sounding'] == [0] and got['samples'] == [WIN]


def test_unsupported_things_refused(folder):
    for bad in (rpp(track('t', [vst('VST3: Blue Cat (x)'), ])),
                rpp(GUITAR, master=[vst('VST: Limiter (x)')]),
                rpp(track('t', [vst('VST: ReaVerb (Cockos)', b'C:\\ir\\hall.wav\0')]))):
        with pytest.raises(SystemExit): need(bad, folder)
    with pytest.raises(SystemExit): need(rpp(GUITAR), folder / 'nomedia')
    with pytest.raises(SystemExit): need(rpp(GUITAR), folder, addfx=['guitar:VST3: Foo'])
    assert 'guitar/chorus' in need(rpp(GUITAR), folder, addfx=['guitar:JS:guitar/chorus@1175'])['jsfx']
    frozen = rpp(track('piano', PIANO, extra=['    <VOLENV2', '    >']))
    freeze(folder, frozen, ['piano'])
    with pytest.raises(SystemExit) as e: need(frozen, folder)
    assert 'огибающая' in str(e.value)


def edits(*args):
    sh = '. "$1/rargs.sh"; shift; while [ $# -gt 0 ]; do redit "$1" "$2"; shift 2; done; redit_lua'
    return subprocess.run(['bash', '-c', 'set -u; ' + sh, '_', SKILL, *args], capture_output=True, text=True, check=True).stdout


def test_shared_edit_syntax():
    out = edits('--set', 'mic:1175:2=5', '--mute', 'piano слабая=0', '--addfx', 'guitar:JS:guitar/chorus@1175')
    assert out.splitlines() == ['table.insert(A.mute, {[==[piano слабая]==], 0})',
                                'table.insert(A.addfx, {[==[guitar]==], [==[JS:guitar/chorus]==], [==[1175]==]})',
                                'table.insert(A.set, {[==[mic]==], [==[1175]==], [==[2]==], 5})']
    assert edits() == ''


@pytest.mark.skipif(not shutil.which('luac'), reason='нет luac')
@pytest.mark.parametrize('stems', [False, True])
def test_job_lua_compiles(tmp_path, folder, stems):
    (tmp_path / 'e.lua').write_text(edits('--vol', 'bass=-3'), encoding='utf-8')
    text = rpp(GUITAR, track('piano', PIANO), BASS)
    freeze(folder, text, ['piano'])
    a = argparse.Namespace(name='t', nomaster=True, stems=stems, edits_lua=str(tmp_path / 'e.lua'), pid='abc')
    code = macrender.lua_job(a, need(text, folder), 'j1')
    (tmp_path / 'code.lua').write_text(code, encoding='utf-8')
    subprocess.run(['luac', '-p', str(tmp_path / 'code.lua')], check=True)


def test_reaper_never_starts_without_audio_settings(tmp_path):
    ini = str(tmp_path / 'reaper.ini')
    assert macrun.audio_missing(ini) == list(macrun.AUDIO)
    assert 'REAPER не запущен' in macrun.launch('/nonexistent', ini, str(tmp_path), 'p.rpp', 1)
    # пустое значение и чужая секция не считаются, остальное REAPER не теряется
    (tmp_path / 'reaper.ini').write_text('[reaper]\ncoreaudiobs=\nwnd_x=5\nprojecttabs=1\nprojecttab1=/gone.rpp\nlastproject=/gone.rpp\n[nag]\nnag=1\n', encoding='utf-8')
    assert macrun.audio_missing(ini) == list(macrun.AUDIO)
    macrun.write_ini(ini)
    text = (tmp_path / 'reaper.ini').read_text(encoding='utf-8')
    assert macrun.audio_missing(ini) == [] and 'wnd_x=5' in text and '[nag]\nnag=1' in text and 'coreaudiobs=\n' not in text and 'gone.rpp' not in text


def rs5k(path):
    """Блок ReaSamplOmatic5000, как в настоящем .rpp: заголовок с размером состояния, состояние, хвост с именем."""
    state = path.encode() + b'\0' + bytes(range(200))
    head = b'mosr' + bytes(28) + struct.pack('<III', len(state), 1, 0x100000)
    rows = [base64.b64encode(b[i:i + 96]).decode() for b in (head, state, b'\0name\0') for i in range(0, len(b), 96)]
    return ['      BYPASS 0 0 0', '      <VST "VSTi: ReaSamplOmatic5000 (Cockos)" r.dll 0 "" 1<2> ""',
            *['        ' + r for r in rows], '      >', '      WAK 0 0']


def test_sample_paths_replaced_before_reaper_opens_project(folder):
    text = rpp(GUITAR, track('bass', [rs5k(WIN)])).replace('\n', '\r\n')
    mac = '/Users/u/reaper-render/shared/files/C/bass_28.wav'
    assert {WIN, 'Media\\g.wav'} <= set(macrun.missing_files(text, str(folder), set()))   # до подмены REAPER спросил бы окном
    out = macrun.remap_samples(text, {WIN: mac})
    assert macrender.fx_paths(freezelib.track_fx(freezelib.split_tracks(out)[1]['text'])[0]['text']) == []
    assert macrun.missing_files(out, str(folder), set())[0] == mac   # подменённый путь тоже проверяется
    rows = [l.strip() for l in out.split('\r\n') if l.startswith('        ') and 'FILE' not in l and 'SOURCE' not in l]
    start = next(i for i, r in enumerate(rows) if base64.b64decode(r).startswith(b'mosr'))
    head = base64.b64decode(rows[start]); data = b''.join(map(base64.b64decode, rows[start + 1:]))   # bass - последний трек
    size = struct.unpack_from('<I', head, len(head) - 12)[0]
    assert data[:size] == mac.encode() + b'\0' + bytes(range(200)) and data[size:] == b'\0name\0'
    assert macrun.remap_samples(out, {WIN: mac}) == out


@pytest.fixture
def macjob(tmp_path, monkeypatch):
    """Задание на "маке": всё на месте; launch только записывает, что его позвали."""
    calls = []
    monkeypatch.setattr(macrun, 'ROOT', str(tmp_path)); monkeypatch.setattr(macrun, 'idle', lambda: 100.0)
    monkeypatch.setattr(macrun, 'alive', lambda n: []); monkeypatch.setattr(macrun, 'reaper_version', lambda p: '7.67')
    monkeypatch.setattr(macrun, 'launch', lambda *a: calls.append(a) or 'OK')
    sample = tmp_path / 'shared' / 'files' / 'C' / 'a.wav'; ir = tmp_path / 'shared' / 'files' / 'C' / 'ir.wav'
    effect = tmp_path / 'shared' / 'Effects' / 'sstillwell' / '1175'
    proj = tmp_path / 'projects' / 'p'; job = tmp_path / 'jobs' / 'j'
    for f in (sample, ir, effect, proj / 'Media' / 'g.wav'): f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b'x')
    job.mkdir(parents=True)
    for x in ('code.lua', 'mac.lua', 'bridge.lua'): (job / x).write_text('', encoding='utf-8')
    (job / 'job.json').write_text(json.dumps({'effects': ['sstillwell/1175'], 'files': {'C:\\a.wav': 'shared/files/C/a.wav'}}))
    text = rpp(track('bass', [rs5k('C:\\a.wav'), js('sstillwell/1175'), vst('VST: ReaVerb (Cockos)', b'hd' + str(ir).encode() + b'\0')],
                     item=('      <SOURCE WAVE', '        FILE "Media/g.wav"', '      >')))
    (proj / 'job.rpp').write_text(text, encoding='utf-8')
    return dict(calls=calls, sample=sample, ir=ir, effect=effect, media=proj / 'Media' / 'g.wav', root=tmp_path)


def run_job(capsys):
    macrun.main(['j', 'projects/p/job.rpp'])
    return capsys.readouterr().out


def test_complete_job_starts_reaper(macjob, capsys):
    assert run_job(capsys).startswith('OK') and macjob['calls']


@pytest.mark.parametrize('what', ['sample', 'ir', 'effect', 'media'])
def test_missing_any_file_refuses_without_starting_reaper(macjob, capsys, what):
    macjob[what].unlink()
    out = run_job(capsys)
    assert out.startswith('ERR') and macjob[what].name in out and not macjob['calls']


def test_no_start_after_dialog_or_while_own_instance_alive_or_user_active(macjob, capsys, monkeypatch):
    monkeypatch.setattr(macrun, 'alive', lambda n: ['123'])
    assert 'pid 123' in run_job(capsys)
    monkeypatch.setattr(macrun, 'alive', lambda n: []); monkeypatch.setattr(macrun, 'idle', lambda: 3.0)
    macrun.main(['j', 'projects/p/job.rpp', '--idle-max', '0'])
    assert 'не отходил' in capsys.readouterr().out
    (macjob['root'] / macrun.BLOCKED).write_text('окно', encoding='utf-8')
    assert 'запрет после окна-диалога' in run_job(capsys) and not macjob['calls']


@pytest.mark.parametrize('kind,started,killed', [('dialog', False, True), ('box', True, True), ('dialog', True, False)])
def test_watchdog_kills_own_process_on_dialog(tmp_path, monkeypatch, kind, started, killed):
    ini = tmp_path / 'reaper.ini'; macrun.write_ini(str(ini)); monkeypatch.setattr(macrun, 'ROOT', str(tmp_path))
    fake = tmp_path / 'reaper'   # "REAPER": при started пишет started и ответ чуть позже, иначе просто висит
    body = f'touch {tmp_path}/started; sleep 1.5; echo OK > {tmp_path}/result.txt' if started else 'exec sleep 30'
    fake.write_text(f'#!/bin/sh\n{body}\n'); fake.chmod(0o755)
    monkeypatch.setattr(macrun, 'dialog', lambda pid: kind)
    t0 = time.time()
    res = macrun.launch(str(fake), str(ini), str(tmp_path), 'p.rpp', 20)
    assert ('окно-диалог' in res) == killed and (tmp_path / macrun.BLOCKED).exists() == killed and time.time() - t0 < 5


def test_newer_project_is_downgraded_for_older_reaper(tmp_path):
    text = ('<REAPER_PROJECT 0.1 "7.86/win64" 1798760303 0\r\n  MASTER_TRACKID {9F44}\r\n  <TRACK\r\n'
            '    NAME "MULTIFXLINK 1"\r\n    <FXCHAIN\r\n      MULTIFXLINK 0\r\n      BYPASS 0 0 0\r\n    >\r\n  >\r\n>\r\n')
    out = macrun.downgrade(text, '7.67')
    assert out == ('<REAPER_PROJECT 0.1 "7.67/macOS-arm64" 1798760303 0\r\n  <TRACK\r\n    NAME "MULTIFXLINK 1"\r\n'
                   '    <FXCHAIN\r\n      BYPASS 0 0 0\r\n    >\r\n  >\r\n>\r\n')
    assert macrun.downgrade(text, '7.86') == text and macrun.downgrade(text, '8.01') == text and macrun.downgrade(out, '7.67') == out
    app = tmp_path / 'REAPER.app' / 'Contents'; (app / 'MacOS').mkdir(parents=True)
    (app / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleShortVersionString': '7.67.0_d0153adu'}))
    assert macrun.reaper_version(str(app / 'MacOS' / 'REAPER')) == '7.67.0'
