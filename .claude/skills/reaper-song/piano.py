# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Партия пианино по аккордам и сильным ударам гитары (без метронома).

  uv run piano.py <guitar.wav> --chord 1.43                    сильные доли и ноты гитары по аккордам - сверить аккорды и форму
  uv run piano.py <guitar.wav> --chord 1.43 --first 3.4 --song song.txt -o notes.tsv     партия для piano.sh

--chord - сколько секунд звучит один аккорд. Начало аккорда ищется по акцентам: верха гитары (выше 2 кГц), удар на первой
восьмой и на --second-й (по умолчанию 4-я: бой 3-3-2). Определитель долей librosa не годится: на «Новой дороге 2» он сел на слабую
восьмую перед ударом, пианино опережало гитару на 0.14 с, а в конце сетка съехала обратно.
--beats 4 - аккорд длится такт из четырёх четвертей (--chord - длина такта): сетка ищется по полутактам и делится на четверти,
с какой из них начинается такт, задаёт --first. «Ершалаим» 01.01: аккорд менялся на второй четверти найденного полутакта.
--beats 2 - аккорд на полтакта (--chord - длина полутакта): сетка делится на четверти, берётся каждая вторая с --first.
--grid файл - свои начала аккордов вместо поиска (секунды или м:сс.с первым словом строки): темп плывёт, есть укороченные такты.
Стиль занимает весь аккорд, поэтому укороченному - hold у пианино и long у баса.
--first - время первого аккорда, без него первый найденный. Время везде - время файла дубля.

song.txt, строка на часть, аккордов подряд сколько нужно, `x4` в конце - повторить:
  # комментарий
  rest   0: Am Am Em7 Em7
  hold  46: Dm7 Dm7 Am Am
  half  58: C G E7 Am x4
  arp   50: Am Am
  full  68: C G E7 Am x4
  end   50: Am
Стили (акценты - восьмые --accents, по умолчанию 1, 4 и 7): rest - молчит; hold - выдержанный аккорд, на повторе того же
аккорда только правая рука тише; half - бас и аккорд, правая рука ещё раз на втором акценте; arp - бас с нижней нотой,
остальные ноты по акцентам; full - аккорд на всех акцентах, бас в октаву; end - последний аккорд, звучит --tail секунд.
Число - громкость нажатия (velocity).
"""
import argparse, random, re, sys
import librosa
import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.signal import butter, sosfiltfilt

NOTES = 'C C# D D# E F F# G G# A A# B'.split()
QUAL = {'': (0, 4, 7), 'm': (0, 3, 7), '7': (0, 4, 7, 10), 'm7': (0, 3, 7, 10), 'maj7': (0, 4, 7, 11), 'sus4': (0, 5, 7),
        'sus2': (0, 2, 7), '7sus4': (0, 5, 7, 10), '6': (0, 4, 7, 9), 'm6': (0, 3, 7, 9), 'dim': (0, 3, 6), 'add9': (0, 2, 4, 7), '5': (0, 7)}
HOP = 256


def parse_chord(name):
    m = re.fullmatch(r'([A-GH])([#b]?)(maj7|m7|m6|m|7sus4|7|6|5|sus4|sus2|dim|add9|)(?:/([A-GH])([#b]?))?', name)
    if not m:
        sys.exit(f'не понял аккорд {name}')
    pc = lambda l, a: (NOTES.index({'H': 'B'}.get(l, l)) + {'#': 1, 'b': -1, '': 0}[a or '']) % 12
    root = pc(m[1], m[2])
    return root, [(root + i) % 12 for i in QUAL[m[3]]], pc(m[4], m[5]) if m[4] else root


def right_hand(root, pcs, prev):
    """Три ноты правой руки в G3-A4 (у квинты две), ближайшие к прошлому аккорду; у септаккордов без тоники (она в басу)."""
    use = [p for p in pcs if p != root] if len(pcs) > 3 else pcs
    best = None
    for lo in range(55, 65):
        if lo % 12 not in use:
            continue
        v = [lo]
        while len(v) < min(3, len(use)):
            v.append(next(n for n in range(v[-1] + 1, v[-1] + 13) if n % 12 in use and n % 12 not in {x % 12 for x in v}))
        cost = sum(abs(a - b) for a, b in zip(v, prev)) if prev else abs(sum(v) / len(v) - 63)
        if v[-1] <= 69 and (best is None or cost < best[0]):
            best = (cost, v)
    return best[1]


def bass(pc, low):
    """Бас E2-D#3, для low - на октаву ниже, но не ниже A1."""
    n = 40 + (pc - 40) % 12
    return n - 12 if low and n - 12 >= 33 else n


def downbeats(y, sr, period, second):
    """Начала аккордов: цепочка моментов через ~period, где акцент на первой восьмой и на second-й сильнее всего."""
    n = sr // 200; dt = n / sr
    hp = sosfiltfilt(butter(4, 2000, 'high', fs=sr, output='sos'), y)
    e = 10 * np.log10(np.convolve(hp ** 2, np.ones(3 * n) / (3 * n), 'same')[::n] + 1e-9)
    rise = np.r_[np.zeros(3), np.clip(e[3:] - e[:-3], 0, 15)] / 15
    peak = np.array([e[i:i + 8].max() for i in range(len(e))])
    med = np.array([np.median(e[max(0, i - 400):i + 400]) for i in range(len(e))])
    acc = maximum_filter1d(rise * np.clip((peak - med) / 12, 0, 1.5), 5)
    s2 = int(round((second - 1) / 8 * period / dt))
    g = acc.copy(); g[:-s2] += 0.5 * acc[s2:]
    lo, hi = int(0.91 * period / dt), int(1.09 * period / dt)
    pen = -600 * ((np.arange(lo, hi) * dt - period) / period) ** 2
    best, back = g.copy(), -np.ones(len(g), int)
    for i in range(hi, len(g)):
        c = best[i - hi + 1:i - lo + 1][::-1] + pen
        j = int(np.argmax(c))
        if c[j] > 0:
            best[i] = g[i] + c[j]; back[i] = i - (lo + j)
    i, r = int(np.argmax(best)), []
    while i >= 0:
        r.append(i); i = back[i]
    return np.array(r[::-1]) * dt, acc, dt


def quarters(t):
    """Полутакты -> четверти: середины между ними, по одной четверти до первого и после последнего."""
    q = np.empty(2 * len(t) + 1); q[1::2] = t; q[2:-1:2] = (t[:-1] + t[1:]) / 2
    q[0], q[-1] = t[0] - (t[1] - t[0]) / 2, t[-1] + (t[-1] - t[-2]) / 2
    return q


def read_grid(path):
    """Начала аккордов из файла: первое число каждой строки - секунды или м:сс.с, дальше что угодно."""
    sec = lambda x: float(x.split(':')[0]) * 60 + float(x.split(':')[1]) if ':' in x else float(x)
    t = np.array([sec(l.split()[0]) for l in open(path, encoding='utf-8') if l.strip() and not l.startswith('#')])
    if len(t) < 2 or (np.diff(t) <= 0).any():
        sys.exit(f'{path}: нужно хотя бы два начала аккордов по возрастанию')
    return t


def smooth(t):
    """Сглаженные доли для баса, органа и хора; рядом с укороченным аккордом (соседние длины разошлись на четверть) - как есть."""
    s, d = t.copy(), np.diff(t)
    even = abs(d[1:] - d[:-1]) < 0.25 * np.minimum(d[1:], d[:-1])
    s[1:-1] = np.where(even, 0.5 * t[1:-1] + 0.25 * (t[:-2] + t[2:]), t[1:-1])
    return s


def chord_starts(y, sr, chord, second, first=None, beats=None, grid=None):
    """Начала аккордов с --first; beats - четвертей в аккорде (4 - такт, 2 - полтакта), начинается с любой из них; grid - файл начал."""
    if beats not in (None, 2, 4):
        sys.exit('--beats: 4 (аккорд на такт) или 2 (на полтакта)')
    if grid:
        t = read_grid(grid); _, acc, dt = downbeats(y, sr, chord or float(np.median(np.diff(t))), second)
        return t, acc, dt
    if not chord:
        sys.exit('нужно --chord или --grid')
    t, acc, dt = downbeats(y, sr, chord / 2 if beats == 4 else chord, second)
    if beats:
        t = quarters(t)
    if first is not None:
        t = t[int(np.argmin(abs(t - first))):]
    return (t[::beats] if beats else t), acc, dt


def key_scale(name):
    """Гамма тональности: `Bm` - натуральный минор, `D` - мажор."""
    root, pcs, _ = parse_chord(name)
    return {(root + i) % 12 for i in ((0, 2, 3, 5, 7, 8, 10) if (root + 3) % 12 in pcs else (0, 2, 4, 5, 7, 9, 11))}


def snap(y, sr, t, win=0.05):
    """Атака удара рядом с долей: самый резкий подъём верхов (выше 2 кГц) за 5 мс; нет удара - сама доля."""
    a = max(0, int((t - win - 0.03) * sr)); seg = y[a:int((t + win + 0.03) * sr)]
    n = int(sr * 0.001)
    if len(seg) < 6 * n:    # доля за концом записи
        return t, False
    env = np.sqrt(np.convolve(seg ** 2, np.ones(3 * n) / (3 * n), 'same'))[::n] + 1e-5
    d = 20 * np.log10(env[5:] / env[:-5])
    tt = a / sr + np.arange(len(d)) * n / sr
    ok = abs(tt - t) <= win
    if not ok.any() or d[ok].max() < 6:
        return t, False
    return float(tt[ok][np.argmax(d[ok])]) + 0.002, True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('wav'); ap.add_argument('--chord', type=float); ap.add_argument('--grid'); ap.add_argument('--second', type=int, default=4)
    ap.add_argument('--accents', default='1,4,7'); ap.add_argument('--first', type=float)
    ap.add_argument('--shift', type=float, default=0, help='сдвиг партии в восьмых: -1 - вариант в слабую долю')
    ap.add_argument('--beats', type=int); ap.add_argument('--song'); ap.add_argument('-o'); ap.add_argument('--tail', type=float, default=4)
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    t, acc, dt = chord_starts(y, sr, a.chord, a.second, a.first, a.beats, a.grid)
    fmt = lambda x: f'{int(x // 60)}:{x % 60:05.2f}'
    d = np.diff(t); t = np.r_[t, t[-1] + np.median(d)]; d = np.diff(t)
    prof = [np.mean([acc[min(len(acc) - 1, int((x + k * w / 8) / dt))] for x, w in zip(t, d)]) for k in range(8)]
    print(f'аккордов {len(d)}, первый на {fmt(t[0])}, длина {np.median(d):.3f} с ({d.min():.2f}-{d.max():.2f}); '
          'акценты гитары по восьмым: ' + ' '.join(f'{k + 1}:{v:.2f}' for k, v in enumerate(prof)))
    if not a.song:
        chroma = librosa.feature.chroma_cqt(y=librosa.effects.harmonic(y), sr=sr, hop_length=HOP, fmin=librosa.note_to_hz('E2'), n_octaves=5)
        for k in range(len(d)):
            c = chroma[:, int(t[k] * sr / HOP):int(t[k + 1] * sr / HOP)].mean(1); c = c / c.max()
            print(f'{k:3d} {fmt(t[k])}  ' + ' '.join(f'{NOTES[j]}{c[j]:.1f}' for j in np.argsort(-c)[:6]))
        return
    slots = []
    for line in open(a.song, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        m = re.fullmatch(r'(rest|hold|half|arp|full|end)\s+(\d+):\s*(.+?)(?:\s+x(\d+))?', line)
        if not m:
            sys.exit(f'не понял строку: {line}')
        slots += [(m[1], int(m[2]), c) for c in m[3].split()] * int(m[4] or 1)
    if len(slots) > len(d):
        sys.exit(f'в песне {len(slots)} аккордов, в записи {len(d)}')
    hp = sosfiltfilt(butter(4, 2000, 'high', fs=sr, output='sos'), y)
    pos = [int(x) - 1 for x in a.accents.split(',')]
    if pos[0] != 0 or len(pos) != 3:
        sys.exit('--accents: три восьмые, первая - 1')
    starts = [snap(hp, sr, x, 0.03) for x in t]
    rnd, prev, pn, notes = random.Random(1), None, None, []
    hit = [0, 0]

    def add(t0, t1, n, v):
        notes.append((t0, max(t1, t0 + 0.05), n, max(1, min(127, v + rnd.randint(-3, 3)))))

    for k, (st, v, name) in enumerate(slots):
        if st == 'rest':
            pn = None
            continue
        t0, t1 = starts[k][0], starts[k + 1][0]
        q = [t0] + [snap(hp, sr, t0 + p * (t1 - t0) / 8, 0.04) for p in pos[1:]]
        hit[0] += starts[k][1] + q[1][1] + q[2][1]; hit[1] += 3
        q = [t0, q[1][0], q[2][0], t1]
        root, pcs, bs = parse_chord(name)
        rh = prev if pn == name else right_hand(root, pcs, prev)
        if st in ('hold', 'end'):
            e = t0 + a.tail if st == 'end' else t1
            if pn != name or st == 'end':
                add(t0, e, bass(bs, False), v)
            for j, n in enumerate(rh):
                add(t0 + 0.006 * j, e, n, v - 6 - (6 if pn == name and st == 'hold' else 0))
        elif st == 'arp':
            add(t0, t1, bass(bs, False), v)
            for j in range(3):
                add(q[j], t1, rh[j % len(rh)], v - 6)
        else:
            low = st == 'full'
            add(t0, t1, bass(bs, False), v)
            if low and bass(bs, True) != bass(bs, False):
                add(t0, t1, bass(bs, True), v - 4)
            on = q if low else [q[0], q[1], t1]
            for i in range(len(on) - 1):
                for j, n in enumerate(rh):
                    add(on[i] + 0.006 * j, on[i + 1] - 0.02, n, v - (4, 10, 8)[i])
        prev, pn = rh, name
    print(f'аккордов в партии {len(slots)}, нот {len(notes)}, на атаке гитары {hit[0]} из {hit[1]} акцентов')
    sh = a.shift * float(np.median(d)) / 8
    notes = [(x + sh, z + sh, n, v) for x, z, n, v in notes]
    if a.o:
        with open(a.o, 'w') as f:
            for n in sorted(notes):
                f.write('%.4f\t%.4f\t%d\t%d\n' % n)


if __name__ == '__main__':
    main()
