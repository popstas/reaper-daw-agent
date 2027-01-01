# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["numpy", "scipy", "librosa", "numba>=0.61"]
# ///
"""Такты гитары, бьющей синкопой (3+3+3+3+4 шестнадцатых и подобное): цикл держится строго, темп плавный.

  uv run pulse.py guitar.wav [--cycle 3,3,3,3,4] [--unit 0.130-0.160] [--from 0.5] [--to 105] [--grid grid.txt] [-o pulse.txt]

Жадный поиск ближайшего сильного удара путает начало такта на шестнадцатую (0.14 с): обе точки - удары гитары, и
rhythmcheck.py показывает 100 %. Здесь такт всегда из одних и тех же долей цикла, поэтому ошибка видна по длине такта.
--grid - сверить с сеткой: «<<<» - начало такта расходится больше чем на 0.06 с.
-o - «время номер_удара_в_цикле», 0 - начало такта.
"""
import argparse
import sys

import numpy as np

SR, HOP = 22050, 128
FR = SR / HOP
FAR = .06


def track(f, cycle, units, start, end, fr=FR):
    """f - сила удара по кадрам; цепочка (время, номер в цикле) с наибольшей суммой. Начало такта - в первой секунде от start."""
    n, c, u = len(f), len(cycle), np.asarray(units)
    a, b = int(start * fr), min(n, int(end * fr))
    score, back = np.full((n, c, len(u)), -1e9), np.full((n, c, len(u), 2), -1, int)
    score[a:a + int(fr), 0, :] = f[a:a + int(fr), None]
    tempo = -np.abs(u[:, None] - u[None, :]) / .002 * .10
    for i in range(a + int(min(cycle) * u[0] * fr) - 5, b):
        for p in range(c):
            q = (p - 1) % c
            for k in range(len(u)):
                j = int(round(i - cycle[q] * u[k] * fr))
                js = np.arange(max(0, j - 5), min(i, j + 6))
                if not len(js):
                    continue
                v = score[js, q, :] + tempo[k] - .045 * np.abs(js - j)[:, None]
                m = int(v.argmax())
                if v.flat[m] > max(-1e8, score[i, p, k] - f[i]):
                    score[i, p, k] = v.flat[m] + f[i]
                    back[i, p, k] = js[m // len(u)], m % len(u)
    tail = max(a, b - int(max(cycle) * u[-1] * fr))
    i, p, k = np.unravel_index(score[tail:b].argmax(), score[tail:b].shape)
    i, out = i + tail, []
    while True:
        out.append((i / fr, int(p)))
        j, k2 = back[i, p, k]
        if j < 0:
            return out[::-1]
        i, p, k = j, (p - 1) % c, k2


def strength(y):
    import librosa
    from scipy.ndimage import maximum_filter1d as mx
    on = lambda **k: librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, **k)
    o, hi, lo = on(n_fft=1024), on(n_fft=512, fmin=2000, n_mels=20), on(n_fft=2048, fmin=60, fmax=250, n_mels=16)
    n = min(map(len, (o, hi, lo)))
    s = lambda a: np.minimum(1.5, a[:n] / (np.percentile(mx(a, 31), 80) + 1e-9))
    r = np.roll(librosa.feature.rms(y=y, frame_length=1024, hop_length=HOP)[0][:n], -8)
    loud = np.clip(1 + 20 * np.log10(r / (mx(r, 401) + 1e-9) + 1e-6) / 9, 0, 1)   # звук после удара: слабый подхват тише
    hit = mx(s(o), 5)
    return .8 * hit + .3 * mx(s(hi), 7) + .3 * mx(s(lo), 9) + loud * (hit > .25)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wav")
    ap.add_argument("--cycle", default="3,3,3,3,4")
    ap.add_argument("--unit", default="0.130-0.160")
    ap.add_argument("--from", dest="a", type=float, default=.5)
    ap.add_argument("--to", dest="b", type=float, default=1e9)
    ap.add_argument("--grid")
    ap.add_argument("-o", dest="out")
    a = ap.parse_args()
    import librosa
    lo, hi = map(float, a.unit.split("-"))
    y = librosa.load(a.wav, sr=SR)[0]
    ch = track(strength(y), [int(x) for x in a.cycle.split(",")], np.arange(lo, hi, .002), a.a, a.b)
    t = np.array([x for x, p in ch if p == 0])
    g = np.loadtxt(a.grid, usecols=0, ndmin=1) if a.grid else None
    bad = 0
    for x, d in zip(t, np.r_[np.diff(t), np.nan]):
        s = f"{int(x // 60)}:{x % 60:05.2f} такт {d:.2f}"
        if g is not None:
            e = g[np.abs(g - x).argmin()] - x
            bad += abs(e) > FAR
            s += f" сетка {e:+.2f}" + (" <<<" if abs(e) > FAR else "")
        print(s)
    if g is not None:
        print(f"начал такта мимо: {bad} из {len(t)}")
    if a.out:
        np.savetxt(a.out, ch, fmt="%.4f %d")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
