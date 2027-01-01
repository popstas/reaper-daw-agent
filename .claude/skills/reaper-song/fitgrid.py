# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Подогнать начала тактов под удары гитары, когда hitcheck.py показывает мимо сетки 50-100 мс.

  uv run fitgrid.py <guitar.wav> grid.txt -o grid_fit.txt [--eighths 8]

grid.txt - начала тактов (как у --grid). Двигает каждое не дальше 120 мс, чтобы заметные удары гитары легли на восьмые такта,
длины соседних тактов держит близкими. Дальше --grid grid_fit.txt у всех партий: свой файл сетки они не сглаживают.
«Дерево» 01.01.2027: мимо сетки было 17 % ударов, стало 2 %. Чужой рисунок (группы 3+3+3+3+4) подгонка не исправит: там --eighths 16.
"""
import argparse
import numpy as np

LAG = .023    # замер атаки librosa позже самой атаки


def fit(b0, x, eighths=8, limit=.12):
    x = x - LAG; b = b0.copy(); typ = np.median(np.diff(b0)); steps = np.arange(-.03, .031, .003)

    def bar(a, z):
        s = x[(x >= a - .04) & (x < z - .04)]; e = (z - a) / eighths
        d = (s - a) - e * np.round((s - a) / e)
        return float(np.sum(np.minimum(np.abs(d), .085) ** 2))

    def cost(c, k):
        lo, hi = max(k - 2, 0), min(k + 2, len(c) - 1); L = np.diff(c[max(lo - 1, 0):hi + 2]); L0 = np.diff(b0[max(lo - 1, 0):hi + 2])
        even = np.abs(L0 / typ - 1) < .2       # укороченный такт к обычной длине не тянуть
        return sum(bar(c[i], c[i + 1]) for i in range(lo, hi)) + .12 * np.sum(np.where(even, L - typ, L - L0) ** 2) + .06 * np.sum((c[lo:hi + 1] - b0[lo:hi + 1]) ** 2)

    for _ in range(30):
        moved = False
        for k in range(1, len(b) - 1):
            now = cost(b, k); best = (now - 1e-5, 0.)
            for d in steps:
                if abs(b[k] + d - b0[k]) <= limit:
                    c = b.copy(); c[k] += d; best = min(best, (cost(c, k), float(d)))
            if abs(best[1]) > 1e-6:
                b[k] += best[1]; moved = True
        if not moved:
            break
    return b


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    ap.add_argument('wav'); ap.add_argument('grid'); ap.add_argument('-o', required=True); ap.add_argument('--eighths', type=int, default=8)
    a = ap.parse_args()
    import librosa
    from hitcheck import mmss, strokes
    from piano import read_grid, smooth
    y, sr = librosa.load(a.wav, sr=22050, mono=True); x, _ = strokes(y, sr)
    b0 = smooth(read_grid(a.grid)); b = fit(b0, x, a.eighths); d = b - b0
    open(a.o, 'w').writelines(f'{v:.3f}\n' for v in b)
    print(f'сдвинуто тактов больше 10 мс: {(np.abs(d) > .01).sum()} из {len(b)}; больше 30 мс: ' + ' '.join(f'{mmss(v)[:-1]} {e * 1000:+.0f}' for v, e in zip(b, d) if abs(e) > .03))


if __name__ == '__main__':
    main()
