# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Партия баса по аккордам на той же сетке, что piano.py и drums.py (доли сглажены, как у барабанов: бас вместе с бочкой).

  uv run bass.py <guitar.wav> --chord 1.43 --first 3.4 --song bass.txt -o bass.tsv
  bash piano.sh "<проект>.rpp" bass.tsv --track bass --fx bass --vol -10

bass.txt - как song.txt у piano.py: `стиль громкость: аккорды`, `x4` в конце - повторить.
Стили (восьмые аккорда 1-8, бой гитары 3-3-2):
  rest  - молчит
  long  - тоника на весь аккорд
  two   - тоника на 1 и короче на 4
  pulse - тоника на 1, 4, 7
  walk  - тоника на 1, квинта на 4, на 7 подход к тонике следующего аккорда; на повторе аккорда вместо подхода октава
  end   - последняя тоника, звучит --tail секунд
Одна нота за раз, диапазон E1-A2 (четыре струны).
"""
import argparse, random, re, sys
import numpy as np

LOW, HIGH = 28, 46
STYLES = ('rest', 'long', 'two', 'pulse', 'walk', 'end')


def low_root(pc):
    """Тоника в E1-D#2."""
    return LOW + (pc - LOW) % 12


def approach(root, nxt, pcs, scale):
    """Нота перед тоникой nxt: в пределах тона от неё, из гаммы песни, лучше из текущего аккорда и со стороны текущей тоники."""
    side = 1 if root > nxt else -1
    c = [n for n in (nxt - 2, nxt - 1, nxt + 1, nxt + 2) if LOW <= n <= HIGH and n % 12 in scale]
    if not c:
        return root
    return min(c, key=lambda n: (n % 12 not in pcs, (n - nxt) * side < 0, abs(n - nxt)))


def bar(style, cur, nxt, scale):
    """Ноты аккорда: (начало, конец в восьмых с нуля, нота, поправка громкости). cur, nxt - (тоника баса, ноты аккорда)."""
    root = low_root(cur[0])
    if style == 'rest':
        return []
    if style in ('long', 'end'):
        return [(0, 7.8, root, 0)]
    if style == 'two':
        return [(0, 2.8, root, 0), (3, 7.7, root, -8)]
    if style == 'pulse':
        return [(0, 2.8, root, 0), (3, 5.8, root, -6), (6, 7.8, root, -8)]
    fifth = next((root + i for i in (7, 6, 8) if (root + i) % 12 in cur[1] and root + i <= HIGH), root)
    if nxt is None or low_root(nxt[0]) == root:
        last = root + 12 if root + 12 <= HIGH else fifth
    else:
        last = approach(root, low_root(nxt[0]), cur[1], scale)
    return [(0, 2.8, root, 0), (3, 5.8, fifth, -6), (6, 7.9, last, -7)]


def read_song(path, parse_chord, styles=STYLES, by_root=False):
    """Строки `стиль громкость: аккорды` -> (стиль, громкость, (бас, ноты)); by_root - тоника вместо баса, styles=None - любые."""
    slots = []
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        m = re.fullmatch(r'(\w+)\s+(\d+):\s*(.+?)(?:\s+x(\d+))?', line)
        if not m or (styles and m[1] not in styles):
            sys.exit(f'не понял строку: {line}')
        row = []
        for c in m[3].split():
            root, pcs, bs = parse_chord(c)
            row.append((m[1], int(m[2]), (root, set(pcs)) if by_root else (bs, set(pcs) | {bs})))
        slots += row * int(m[4] or 1)
    return slots


def main():
    import librosa
    from piano import downbeats, parse_chord
    ap = argparse.ArgumentParser()
    ap.add_argument('wav'); ap.add_argument('--chord', type=float, required=True); ap.add_argument('--second', type=int, default=4)
    ap.add_argument('--first', type=float); ap.add_argument('--song', required=True); ap.add_argument('-o', required=True)
    ap.add_argument('--shift', type=float, default=0, help='сдвиг в восьмых: -1 - вариант в слабую долю')
    ap.add_argument('--tail', type=float, default=4)
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    t, _, _ = downbeats(y, sr, a.chord, a.second)
    if a.first is not None:
        t = t[int(np.argmin(abs(t - a.first))):]
    s = t.copy(); s[1:-1] = 0.5 * t[1:-1] + 0.25 * (t[:-2] + t[2:])
    s = np.r_[s, s[-1] + np.median(np.diff(s))]
    slots = read_song(a.song, parse_chord)
    if len(slots) > len(s) - 1:
        sys.exit(f'в партии {len(slots)} аккордов, в записи {len(s) - 1}')
    scale = set().union(*(c[1] for _, _, c in slots))
    rnd, notes = random.Random(3), []
    for k, (st, v, cur) in enumerate(slots):
        step = (s[k + 1] - s[k]) / 8
        nxt = slots[k + 1][2] if k + 1 < len(slots) and slots[k + 1][0] != 'rest' else None
        for p, e, n, d in bar(st, cur, nxt, scale):
            x = s[k] + (p + a.shift) * step
            z = x + a.tail if st == 'end' else s[k] + (e + a.shift) * step
            notes.append((x, z, n, max(1, min(127, v + d + rnd.randint(-3, 3)))))
    print(f'аккордов {len(slots)} из {len(s) - 1}, нот {len(notes)}, от {min(n[2] for n in notes)} до {max(n[2] for n in notes)}')
    with open(a.o, 'w') as f:
        for n in notes:
            f.write('%.4f\t%.4f\t%d\t%d\n' % n)


if __name__ == '__main__':
    main()
