# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile", "numba>=0.61"]
# ///
"""Посадить партии на удары гитары: бой группами (3+3+3+3+4, 3+3+2), а drums.py, bass.py и piano.py ставят восьмые.

  uv run groove.py <guitar.wav> <grid.txt> <партия.tsv> [<партия.tsv> ...] -o <папка>

Сначала верная сетка (rhythmcheck.py, строка «доля»), потом groove.py: по неверной он разнесёт ноты по чужим ударам.
Ноты одной атаки (ближе 30 мс) двигаются вместе: на удар в 70 мс, иначе на ближайший в пределах шестнадцатой.
Удара рядом нет: хэт и райд убираются, бочка, малый, бас и пианино остаются на месте и печатаются.
"""
import argparse, os
import numpy as np
from rhythmcheck import SR, mmss, strokes

HAT = {42, 44, 46, 51, 53, 59}


def nearest(t, hits, step, close=.07):
    d = hits - t; k = int(np.argmin(np.abs(d)))
    return float(hits[k]) if abs(d[k]) <= max(close, step * 1.05) else None


def seat(notes, hits, grid):
    """(новые ноты, сдвинуто дальше 70 мс, убрано, атаки без удара рядом)."""
    notes = notes[np.lexsort((notes[:, 2], notes[:, 0]))]; out, moved, gone, lone, i = {}, 0, 0, [], 0
    while i < len(notes):
        j = i
        while j < len(notes) and notes[j, 0] - notes[i, 0] <= .03: j += 1
        t = notes[i, 0]; b = int(np.clip(np.searchsorted(grid, t + .05) - 1, 0, len(grid) - 2)); step = (grid[b + 1] - grid[b]) / 16
        q = nearest(t, hits, step)
        for n in notes[i:j]:
            if q is None and int(n[2]) in HAT: gone += 1; continue
            d = 0 if q is None else q - t; r = n.copy(); r[0] += d; r[1] += d; key = (round(r[0], 2), int(r[2]))
            if key in out: gone += 1
            out[key] = r if key not in out or r[3] > out[key][3] else out[key]
        if q is None: lone.append(t)
        elif abs(q - t) > .07: moved += 1
        i = j
    r = np.array(sorted(out.values(), key=lambda n: (n[0], n[2])))
    for p in np.unique(r[:, 2]):      # та же высота: прежняя нота кончается до новой
        k = np.where(r[:, 2] == p)[0]; r[k[:-1], 1] = np.maximum(r[k[:-1], 0] + .03, np.minimum(r[k[:-1], 1], r[k[1:], 0] - .01))
    return r, moved, gone, lone


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('guitar'); ap.add_argument('grid'); ap.add_argument('tsv', nargs='+'); ap.add_argument('-o', required=True)
    a = ap.parse_args()
    import librosa
    hits, _ = strokes(librosa.load(a.guitar, sr=SR)[0]); grid = np.loadtxt(a.grid, ndmin=2)[:, 0]; os.makedirs(a.o, exist_ok=True)
    for f in a.tsv:
        o = os.path.join(a.o, os.path.basename(f))
        if os.path.abspath(o) == os.path.abspath(f): ap.error('-o - другая папка: исходная партия нужна для повтора')
        n = np.loadtxt(f, ndmin=2); r, moved, gone, lone = seat(n, hits, grid)
        np.savetxt(o, r, fmt=['%.4f', '%.4f', '%d', '%d'], delimiter='\t')
        print(f'{os.path.basename(f)}: нот {len(n)} -> {len(r)}, атак перенесено {moved}, нот убрано {gone}, атаки без удара рядом {len(lone)}:', ' '.join(map(mmss, lone[:15])))


if __name__ == '__main__': main()
