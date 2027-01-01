# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Партия барабанов по той же сетке сильных ударов гитары, что piano.py. Ноты - раскладка MT-PowerDrumKit (GM).

  uv run drums.py <guitar.wav> --chord 1.43 --first 3.4 --song drums.txt -o drums.tsv   (или --grid bars.txt - свои начала тактов)
  bash piano.sh "<проект>.rpp" drums.tsv --track drums --fx "VSTi: MT-PowerDrumKit (MANDA AUDIO) (16 out)"

drums.txt - `стиль громкость: сколько аккордов`, `+` после стиля - тарелка на первом аккорде:
  rest 0: 18
  light 60: 16
  beat8+ 72: 15
  fill 74: 1
`/4`, `/6` после стиля - в этом такте столько восьмых: укороченный такт, такт 3/4 (waltz/6, waltzkit/6).
backlight, back, backride, backfill - такт из четырёх четвертей, гитара акцентирует 2-ю и 4-ю («Ершалаим»: удары на 0 4 6 7 9 12 14 шестнадцатых,
на третьей четверти пусто): малый на 2 и 4. В остальных стилях малый один, на третьей четверти, то есть в пустоте такого боя.
Аккорд - 8 восьмых; аккорд на полтакта - дать --grid с началами тактов. Удары стиля - в STYLES: нота, восьмые, громкость относительно заданной.
Доли сглажены: барабаны держат ровный шаг, а не повторяют каждое дрожание гитары.
"""
import argparse, random, re, sys
import librosa
import numpy as np
from piano import chord_starts, smooth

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
    'waltz': [(KICK, (1,), 0), (STICK, (3, 5), -8), (HAT, (1, 3, 5), -16)],
    'waltzkit': [(KICK, (1,), 4), (SNARE, (3, 5), -6), (HAT, (1, 3, 5), -8), (HAT, (2, 4, 6), -22)],
    'backlight': [(KICK, (1,), 2), (STICK, (3, 7), 0), (HAT, Q, -14), (HAT, (8,), -22)],
    'back': [(KICK, (1,), 4), (KICK, (5,), -4), (SNARE, (3, 7), 0), (HAT, Q, -10), (HAT, (4, 8), -18)],
    'backride': [(KICK, (1,), 4), (KICK, (5, 8), -5), (SNARE, (3, 7), 3), (RIDE, Q, -8)],
    'backfill': [(KICK, (1,), 4), (SNARE, (3,), 0), (HAT, (1, 3), -10), (KICK, (5,), -4), (TOM1, (6,), -4), (SNARE, (7,), 2), (TOM2, (7.5,), -2), (TOM3, (8,), 2)],
    'end': [(KICK, (1,), 0), (CRASH, (1,), -6)],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('wav'); ap.add_argument('--chord', type=float); ap.add_argument('--grid', help='файл с началами тактов, вместо --chord'); ap.add_argument('--second', type=int, default=4)
    ap.add_argument('--first', type=float); ap.add_argument('--song', required=True); ap.add_argument('-o', required=True)
    ap.add_argument('--beats', type=int, help='4 - аккорд на такт, см. piano.py')
    ap.add_argument('--shift', type=float, default=0, help='сдвиг в восьмых: -1 - вариант в слабую долю')
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    if not (a.chord or a.grid):
        sys.exit('нужен --chord или --grid')
    t, _, _ = chord_starts(y, sr, a.chord, a.second, a.first, a.beats, grid=a.grid)
    s = t if a.grid else smooth(t)    # своя сетка - как есть
    s = np.r_[s, s[-1] + np.median(np.diff(s))]
    slots = []
    for line in open(a.song, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        m = re.fullmatch(r'([a-z]+\d?)(?:/(\d+))?(\+?)\s+(\d+):\s*(\d+)', line)
        if not m or m[1] not in STYLES:
            sys.exit(f'не понял строку: {line}')
        slots += [(m[1], int(m[4]), bool(m[3]) and k == 0, int(m[2] or 8)) for k in range(int(m[5]))]
    if len(slots) > len(s) - 1:
        sys.exit(f'в партии {len(slots)} аккордов, в записи {len(s) - 1}')
    rnd, notes = random.Random(2), []
    for k, (st, v, crash, size) in enumerate(slots):
        step = (s[k + 1] - s[k]) / size
        hits = [(n, p, d) for n, ps, d in STYLES[st] for p in ps if p <= size] + ([(CRASH, 1, -4)] if crash else [])
        for n, p, d in hits:
            x = s[k] + (p - 1 + a.shift) * step
            notes.append((x, x + (1.5 if n == CRASH else 0.12), n, max(1, min(127, v + d + rnd.randint(-3, 3)))))
    print(f'аккордов {len(slots)} из {len(s) - 1}, ударов {len(notes)}, сглаживание долей до {1000 * abs(s[:-1] - t).max():.0f} мс')
    with open(a.o, 'w') as f:
        for n in sorted(notes):
            f.write('%.4f\t%.4f\t%d\t%d\n' % n)


if __name__ == '__main__':
    main()
