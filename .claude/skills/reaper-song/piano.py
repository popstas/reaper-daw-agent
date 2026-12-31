# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Партия пианино по аккордам и фактическим долям гитары (без метронома).

  uv run piano.py <guitar.wav> --bpm 172                       доли и ноты гитары по аккордам - сверить аккорды и форму
  uv run piano.py <guitar.wav> --bpm 172 --song song.txt -o notes.tsv     партия для piano.sh

--bpm - темп долей, из которых складывается аккорд (--beats на аккорд, по умолчанию 4); --first - время первого аккорда,
без него фаза берётся по смене гармонии. Время везде - время файла дубля.

song.txt, строка на часть, аккордов подряд сколько нужно, `x4` в конце - повторить:
  # комментарий
  rest   0: Am Am Em7 Em7
  hold  46: Dm7 Dm7 Am Am
  half  58: C G E7 Am x4
  arp   50: Am Am
  full  68: C G E7 Am x4
  end   50: Am
Стили: rest - молчит; hold - выдержанный аккорд, на повторе того же аккорда только правая рука тише; half - бас и аккорд,
в середине правая рука ещё раз; arp - бас, потом ноты аккорда по долям; full - half с басом в октаву и перебором между;
end - последний аккорд, звучит --tail секунд. Число - громкость нажатия (velocity).
"""
import argparse, random, re, sys
import librosa
import numpy as np
from scipy.signal import butter, sosfiltfilt

NOTES = 'C C# D D# E F F# G G# A A# B'.split()
QUAL = {'': (0, 4, 7), 'm': (0, 3, 7), '7': (0, 4, 7, 10), 'm7': (0, 3, 7, 10), 'maj7': (0, 4, 7, 11), 'sus4': (0, 5, 7),
        'sus2': (0, 2, 7), '7sus4': (0, 5, 7, 10), '6': (0, 4, 7, 9), 'm6': (0, 3, 7, 9), 'dim': (0, 3, 6), 'add9': (0, 2, 4, 7)}
HOP = 256


def parse_chord(name):
    m = re.fullmatch(r'([A-GH])([#b]?)(maj7|m7|m6|m|7sus4|7|6|sus4|sus2|dim|add9|)(?:/([A-GH])([#b]?))?', name)
    if not m:
        sys.exit(f'не понял аккорд {name}')
    pc = lambda l, a: (NOTES.index({'H': 'B'}.get(l, l)) + {'#': 1, 'b': -1, '': 0}[a or '']) % 12
    root = pc(m[1], m[2])
    return root, [(root + i) % 12 for i in QUAL[m[3]]], pc(m[4], m[5]) if m[4] else root


def right_hand(root, pcs, prev):
    """Три ноты правой руки в G3-A4, ближайшие к прошлому аккорду; у септаккордов без тоники (она в басу)."""
    use = [p for p in pcs if p != root] if len(pcs) > 3 else pcs
    best = None
    for lo in range(55, 65):
        if lo % 12 not in use:
            continue
        v = [lo]
        while len(v) < 3:
            v.append(next(n for n in range(v[-1] + 1, v[-1] + 13) if n % 12 in use and n % 12 not in {x % 12 for x in v}))
        cost = sum(abs(a - b) for a, b in zip(v, prev)) if prev else abs(sum(v) / 3 - 63)
        if v[-1] <= 69 and (best is None or cost < best[0]):
            best = (cost, v)
    return best[1]


def bass(pc, low):
    """Бас E2-D#3, для low - на октаву ниже, но не ниже A1."""
    n = 40 + (pc - 40) % 12
    return n - 12 if low and n - 12 >= 33 else n


def grid(y, sr, bpm, beats, first):
    on = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    _, b = librosa.beat.beat_track(onset_envelope=on, sr=sr, hop_length=HOP, start_bpm=bpm, tightness=200)
    chroma = librosa.feature.chroma_cqt(y=librosa.effects.harmonic(y), sr=sr, hop_length=HOP, fmin=librosa.note_to_hz('E2'), n_octaves=5)
    bt = librosa.frames_to_time(b, sr=sr, hop_length=HOP)
    if first is not None:
        p = int(np.argmin(abs(bt - first)))
    else:
        s = librosa.util.sync(chroma, b, aggregate=np.median)[:, 1:]     # колонка i - от доли i до i+1
        s = s / (np.linalg.norm(s, axis=0) + 1e-9)
        ch = np.r_[0, 1 - (s[:, :-1] * s[:, 1:]).sum(0)]                  # смена гармонии на доле i
        p = int(np.argmax([ch[k::beats].mean() for k in range(beats)]))
    return b[p:], bt[p:], chroma


def snap(y, sr, t, win=0.05):
    """Атака удара рядом с долей: самый резкий подъём верхов (выше 2 кГц) за 5 мс; нет удара - сама доля."""
    a = max(0, int((t - win - 0.03) * sr)); seg = y[a:int((t + win + 0.03) * sr)]
    n = int(sr * 0.001)
    env = np.sqrt(np.convolve(seg ** 2, np.ones(3 * n) / (3 * n), 'same'))[::n] + 1e-5
    d = 20 * np.log10(env[5:] / env[:-5])
    tt = a / sr + np.arange(len(d)) * n / sr
    ok = abs(tt - t) <= win
    if not ok.any() or d[ok].max() < 6:
        return t, False
    return float(tt[ok][np.argmax(d[ok])]) + 0.002, True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('wav'); ap.add_argument('--bpm', type=float, required=True); ap.add_argument('--beats', type=int, default=4)
    ap.add_argument('--first', type=float); ap.add_argument('--song'); ap.add_argument('-o'); ap.add_argument('--tail', type=float, default=4)
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    b, bt, chroma = grid(y, sr, a.bpm, a.beats, a.first)
    fmt = lambda t: f'{int(t // 60)}:{t % 60:05.2f}'
    nslots = (len(b) - 1) // a.beats
    print(f'доля {np.median(np.diff(bt)):.3f} с (темп {60 / np.median(np.diff(bt)):.0f}), аккордов {nslots}, первый на {fmt(bt[0])}')
    if not a.song:
        for k in range(nslots):
            c = chroma[:, b[k * a.beats]:b[(k + 1) * a.beats]].mean(1); c = c / c.max()
            print(f'{k:3d} {fmt(bt[k * a.beats])}  ' + ' '.join(f'{NOTES[j]}{c[j]:.1f}' for j in np.argsort(-c)[:6]))
        return
    slots = []
    for line in open(a.song, encoding='utf-8'):
        line = line.split('#')[0].strip() if line.lstrip().startswith('#') else line.strip()
        if not line:
            continue
        m = re.fullmatch(r'(rest|hold|half|arp|full|end)\s+(\d+):\s*(.+?)(?:\s+x(\d+))?', line)
        if not m:
            sys.exit(f'не понял строку: {line}')
        slots += [(m[1], int(m[2]), c) for c in m[3].split()] * int(m[4] or 1)
    if len(slots) > nslots:
        sys.exit(f'в песне {len(slots)} аккордов, в записи {nslots}')

    hp = sosfiltfilt(butter(4, 2000, 'high', fs=sr, output='sos'), y)
    T, hit = [], 0
    for i in range(len(slots) * a.beats + 1):
        t, ok = snap(hp, sr, bt[i]) if i < len(bt) else (bt[-1] + (i - len(bt) + 1) * float(np.median(np.diff(bt))), False)
        T.append(t); hit += ok
    rnd, prev, pn, notes = random.Random(1), None, None, []
    def add(t0, t1, n, v):
        notes.append((t0, max(t1, t0 + 0.05), n, max(1, min(127, v + rnd.randint(-3, 3)))))
    for k, (st, v, name) in enumerate(slots):
        q = T[k * a.beats:(k + 1) * a.beats + 1]; t0, t1 = q[0], q[-1]
        if st == 'rest':
            pn = None; continue
        root, pcs, bs = parse_chord(name)
        rh = prev if pn == name else right_hand(root, pcs, prev); mid = q[a.beats // 2]
        if st in ('hold', 'end'):
            e = t0 + a.tail if st == 'end' else t1
            if pn != name or st == 'end': add(t0, e, bass(bs, False), v)
            for j, n in enumerate(rh): add(t0 + 0.006 * j, e, n, v - 6 - (6 if pn == name else 0))
        elif st == 'arp':
            add(t0, t1, bass(bs, False), v)
            for j in range(1, a.beats): add(q[j], t1, rh[(j - 1) % 3], v - 6)
        else:
            low = st == 'full'
            add(t0, t1, bass(bs, False), v)
            if low and bass(bs, True) != bass(bs, False): add(t0, t1, bass(bs, True), v - 4)
            for j, n in enumerate(rh):
                add(t0 + 0.006 * j, mid - 0.02, n, v - 4); add(mid + 0.006 * j, t1 - 0.02, n, v - 12)
            if low: add(q[a.beats - 1], t1, rh[1] + 12, v - 14)
        prev, pn = rh, name
    print(f'аккордов {len(slots)} из {nslots}, нот {len(notes)}, долей на атаке гитары {hit} из {len(T)}, '
          f'сдвиг к атаке: медиана {1000 * np.median([x - z for x, z in zip(T, bt)]):+.0f} мс')
    if a.o:
        with open(a.o, 'w') as f:
            for n in sorted(notes): f.write('%.4f\t%.4f\t%d\t%d\n' % n)


main()
