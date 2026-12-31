# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Партия барабанов по той же сетке сильных ударов гитары, что piano.py. Ноты - раскладка MT-PowerDrumKit (GM).

  uv run drums.py <guitar.wav> --chord 1.43 --first 3.4 --song drums.txt -o drums.tsv
  bash piano.sh "<проект>.rpp" drums.tsv --track drums --fx "VSTi: MT-PowerDrumKit (MANDA AUDIO) (16 out)"

drums.txt - `стиль громкость: сколько аккордов`, `+` после стиля - тарелка на первом аккорде:
  rest 0: 18
  light 60: 16
  beat8+ 72: 15
  fill 74: 1
Аккорд - 8 восьмых. Удары стиля - в STYLES: нота, восьмые, громкость относительно заданной.
Доли сглажены: барабаны держат ровный шаг, а не повторяют каждое дрожание гитары.
"""
import argparse, random, re, sys
import librosa
import numpy as np
from piano import chord_starts

KICK, STICK, SNARE, HAT, OPEN, TOM1, TOM2, TOM3, CRASH, RIDE = 36, 37, 38, 42, 46, 48, 45, 41, 49, 51
Q, E = (1, 3, 5, 7), (2, 4, 6, 8)
STYLES = {
    'rest': [],
    'hat': [(HAT, Q, -12)],
    'light': [(KICK, (1,), 0), (STICK, (5,), -4), (HAT, Q, -16)],
    'light8': [(KICK, (1,), 2), (KICK, (4,), -10), (STICK, (5,), 0), (HAT, Q, -14), (HAT, E, -24)],
    'beat': [(KICK, (1,), 2), (KICK, (4,), -8), (SNARE, (5,), -6), (HAT, Q, -12)],
    'beat8': [(KICK, (1,), 4), (KICK, (4,), -4), (SNARE, (5,), 2), (HAT, Q, -8), (HAT, E, -20)],
    'ride': [(KICK, (1,), 4), (KICK, (4, 7), -4), (SNARE, (5,), 4), (RIDE, Q, -8)],
    'fill': [(KICK, (1,), 4), (SNARE, (5,), -4), (SNARE, (6,), -10), (TOM1, (7,), 0), (TOM2, (8,), 4), (HAT, (1, 3), -10)],
    'end': [(KICK, (1,), 0), (CRASH, (1,), -6)],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('wav'); ap.add_argument('--chord', type=float, required=True); ap.add_argument('--second', type=int, default=4)
    ap.add_argument('--first', type=float); ap.add_argument('--song', required=True); ap.add_argument('-o', required=True)
    ap.add_argument('--beats', type=int, help='4 - аккорд на такт, см. piano.py')
    ap.add_argument('--shift', type=float, default=0, help='сдвиг в восьмых: -1 - вариант в слабую долю')
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    t, _, _ = chord_starts(y, sr, a.chord, a.second, a.first, a.beats)
    s = t.copy(); s[1:-1] = 0.5 * t[1:-1] + 0.25 * (t[:-2] + t[2:])
    s = np.r_[s, s[-1] + np.median(np.diff(s))]
    slots = []
    for line in open(a.song, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        m = re.fullmatch(r'(\w+)(\+?)\s+(\d+):\s*(\d+)', line)
        if not m or m[1] not in STYLES:
            sys.exit(f'не понял строку: {line}')
        slots += [(m[1], int(m[3]), bool(m[2]) and k == 0) for k in range(int(m[4]))]
    if len(slots) > len(s) - 1:
        sys.exit(f'в партии {len(slots)} аккордов, в записи {len(s) - 1}')
    rnd, notes = random.Random(2), []
    for k, (st, v, crash) in enumerate(slots):
        step = (s[k + 1] - s[k]) / 8
        hits = [(n, p, d) for n, ps, d in STYLES[st] for p in ps] + ([(CRASH, 1, -4)] if crash else [])
        for n, p, d in hits:
            x = s[k] + (p - 1 + a.shift) * step
            notes.append((x, x + (1.5 if n == CRASH else 0.12), n, max(1, min(127, v + d + rnd.randint(-3, 3)))))
    print(f'аккордов {len(slots)} из {len(s) - 1}, ударов {len(notes)}, сглаживание долей до {1000 * abs(s[:-1] - t).max():.0f} мс')
    with open(a.o, 'w') as f:
        for n in sorted(notes):
            f.write('%.4f\t%.4f\t%d\t%d\n' % n)


if __name__ == '__main__':
    main()
