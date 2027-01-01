# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Ритм гитары и ударные поверх него.

  uv run hitcheck.py <guitar.wav>                       ровно ли играет гитара: промежутки между ударами по участкам
  uv run hitcheck.py <guitar.wav> --strokes 1:30-1:45   все удары участка, строка рвётся на длинном промежутке
  uv run hitcheck.py <guitar.wav> drums.tsv             удары гитары мимо сетки ударных, по 10 с: больше трети - рисунок другой

Удар - атака громче --thr от самой сильной в соседних 8 с. Слабые атаки не считаются: до них «близко» что угодно
(«Берегись» 01.01.2027: медиана 7 мс до любой атаки, а до заметных удары промахивались на 100-200 мс, пользователь услышал).
Рисунок меняется посреди песни: ровные восьмые 0.27 с переходят в 0.41 0.41 0.41 0.41 0.55 - такт 3+3+3+3+4 шестнадцатых,
начало такта - после длинного промежутка. Ровный бит поверх такого спорит с гитарой.
"""
import argparse, sys
import numpy as np

HOP = 128


def mmss(t):
    return f'{int(t // 60)}:{t % 60:05.2f}'


def sec(v):
    m, _, s = v.rpartition(':'); return int(m or 0) * 60 + float(s)


def strokes(y, sr, thr=.25):
    """(время, сила 0..1) заметных атак; сила - относительно самой громкой в окне ±4 с"""
    import librosa
    from scipy.ndimage import maximum_filter1d
    o = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP); w = int(8 * sr / HOP)
    o = o / (np.maximum(maximum_filter1d(o, w), o.max() * .1) + 1e-9)
    k = librosa.util.peak_pick(o, pre_max=20, post_max=20, pre_avg=40, post_avg=40, delta=.08, wait=24)
    k = k[o[k] > thr]
    return k * HOP / sr, o[k]


def pattern(x, a, b):
    """самый частый промежуток между ударами на участке, с"""
    g = np.diff(x[(x >= a) & (x < b)]); g = g[(g > .09) & (g < 1.2)]
    if len(g) < 6:
        return None
    h = np.array([(np.abs(g - c) < .035).sum() for c in g]); c = g[h.argmax()]
    return float(np.median(g[np.abs(g - c) < .035]))


def grid(hits, eighth=.30):
    """сетка по всем ударам партии, вместе с хэтом: промежуток длиннее восьмой делится ровно; шаг свой в каждом месте"""
    u = np.unique(np.round(hits, 3)); u = u[np.r_[True, np.diff(u) > .06]]; out = []
    for a, d in zip(u, np.diff(u)):
        n = int(np.ceil(d / eighth)) if d < 2.5 else 1       # длиннее - ударные молчат, сетки нет
        out += list(a + d * np.arange(n) / n)
    return np.array(out + [u[-1]]), .27


def misses(x, hits, tol=.045):
    """удары гитары x внутри партии, до сетки которых дальше tol: (время, отклонение); тишина ударных не считается"""
    g, e = grid(hits); d = np.array([g[np.abs(g - t).argmin()] - t for t in x])
    near = np.abs(d) < .75 * e
    d = d - np.median(d[near & (np.abs(d) < .05)]) if (near & (np.abs(d) < .05)).sum() > 8 else d    # общий сдвиг замера атаки
    return [(float(t), float(-v)) for t, v, n in zip(x, d, near) if n and abs(v) > tol], x[near]


def between(bad, hits, tol=.035):
    """сколько промахов - ровно посередине между соседними восьмыми (шестнадцатая): синкопа, а не сбитая сетка"""
    g, _ = grid(hits); m = (g[1:] + g[:-1]) / 2; m = m[np.diff(g) < .35]
    return [(t, d) for t, d in bad if len(m) and np.abs(m - t).min() < tol]


def reverse(x, hits, tol=.04):
    """доля ударов партии рядом с ударом гитары и та же доля при случайном сдвиге"""
    x = np.asarray(x) - .023; near = lambda s: float(np.mean([np.abs(x - a - s).min() < tol for a in hits]))
    return near(0), float(np.mean([near(s) for s in (-.17, -.13, .13, .17, .23)]))


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    ap.add_argument('wav'); ap.add_argument('drums', nargs='?'); ap.add_argument('--strokes'); ap.add_argument('--thr', type=float, default=.25)
    a = ap.parse_args()
    import librosa
    y, sr = librosa.load(a.wav, sr=22050, mono=True); x, s = strokes(y, sr, a.thr)
    if a.strokes:
        lo, hi = map(sec, a.strokes.split('-')); k = (x >= lo) & (x < hi); x, s = x[k], s[k]; g = np.diff(x); line = ''
        for t, v, d in zip(x, s, g):
            line += f'{mmss(t)}({v:.1f}) {d:.2f}  '
            if d > 1.25 * np.median(g):
                print(line); line = ''
        print(line + (mmss(x[-1]) if len(x) else '')); return
    if not a.drums:
        last = None
        for t in np.arange(0, len(y) / sr, 8):
            p = pattern(x, t, t + 8)
            if p and (last is None or abs(p / last - 1) > .15):
                print(f'{mmss(t)}  промежуток {p:.2f} с' + (f'  <- был {last:.2f}' if last else ''))
            last = p or last
        return
    hits = np.atleast_2d(np.loadtxt(a.drums))[:, 0]
    bad, near = misses(x, hits); print(f'ударов гитары под ударные {len(near)}, мимо сетки {len(bad)} ({len(bad) / max(1, len(near)):.0%})')
    mid = set(between(bad, hits)); bad = [b for b in bad if b not in mid]
    print(f'  из них на шестнадцатой между восьмыми {len(mid)} (синкопа), остальные {len(bad)} ({len(bad) / max(1, len(near)):.0%}) - ниже по местам')
    notes = np.atleast_2d(np.loadtxt(a.drums)); every, _ = strokes(y, sr, .12)
    for nm, ps in (('бочка', (35, 36)), ('малый/обод', (37, 38, 40))):
        h = np.unique(notes[np.isin(notes[:, 2], ps), 0])
        if len(h) > 5:
            p, q = reverse(every, h); print(f'  {nm}: {len(h)}, на ударе гитары {p:.0%}, при случайном сдвиге {q:.0%}' + ('  <<< не лучше случайного: пауза гитары или чужой такт, проверить downbeat.py' if p < q + .1 else ''))
    for t in np.arange(0, hits.max() + 10, 10):
        n = ((near >= t) & (near < t + 10)).sum(); b = [m for m in bad if t <= m[0] < t + 10]
        if n:
            print(f'  {mmss(t)[:-3]}  {len(b)} из {n}' + ('  <<< рисунок гитары другой' if len(b) > n / 3 and n > 5 else '') + '  ' + ' '.join(f'{mmss(v)} {d * 1000:+.0f}' for v, d in b[:6]))


if __name__ == '__main__':
    main()
