# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Стоит ли начало такта на настоящей доле. hitcheck.py этого не видит: он сверяет попадание в любую восьмую.

  uv run downbeat.py <имя> piano.tsv|grid.txt guitar.wav mic.wav

Печатает силу начал звука гитары и голоса по восьмым (/8) и по шестым (/6, вальс) от начала каждого аккорда. Норма: на 0 гитара 85-100.
Сбито: на 0 гитара слабая (меньше 60), а голос сильнее на нечётных восьмых, чем на чётных (чёт/нечет меньше 0.8). «Дерево»
01.01.2027: 0 - 43, чёт/нечет 0.66 - гитара берёт аккорд затактом на восьмую раньше доли, и сетка приняла затакт за начало такта.

Ниже - смена аккорда: в скольких сменах гитара уже играет новый аккорд на каждой восьмой от начала (по басу 70-250 Гц и по верху).
Норма на 0 - от 88 % (11 песен 01.01.2027). «Начинай» по тактам ударных: на 0 - 43 %, 100 % только на +2: всё стояло на две восьмые раньше.
Бас гитары ведёт мелодию («Круговороты») - смотреть верх. Лучше всего подавать grid.txt: начала тактов, а не удары пианино.
"""
import sys, numpy as np, librosa
if len(sys.argv) != 5:
    sys.exit(__doc__)
name, part, g, m = sys.argv[1:5]; sr = 22050; h = 128
y = librosa.load(g, sr=sr)[0]; v = librosa.load(m, sr=sr)[0]
part_notes = d = np.loadtxt(part, ndmin=2)
if d.shape[1] == 1: b = d[:, 0]      # grid.txt: одни начала тактов
else:
    t = np.sort(d[:, 0]); st = [t[0]]; cnt = [0]
    for a in t:
        if a - st[-1] > .06: st.append(a); cnt.append(0)
        cnt[-1] += 1
    b = np.array([a for a, c in zip(st, cnt) if c >= 3])
d = np.diff(b); L = np.median(d); ok = np.abs(d / L - 1) < .15
e = lambda a, f0: librosa.onset.onset_strength(y=a, sr=sr, hop_length=h, n_fft=1024, fmin=f0)
G, V = e(y, 20), e(v, 1500)
print(f'== {name}: аккордов {len(b)}, обычный такт {L:.3f} с, таких {ok.sum()}')
for N in (6, 8):
    for nm, a in (('гитара', G), ('голос', V)):
        o = np.array([[a[max(0, (c := int((p + .018 + dd * i / N) * sr / h)) - 7):c + 8].max(initial=0) for i in range(N)] for p, dd, k in zip(b, d, ok) if k]); u = o.mean(0)
        r = f' чёт/нечет {u[::2].mean() / u[1::2].mean():.2f}'; print(f'  /{N} {nm:6}', ' '.join(f'{100 * x / u.max():4.0f}' for x in u), r)


def changes(y, sr, b, lo, hi, M=4096, skip=.75):
    """доли смен, где на восьмой -3..+3 от начала звук ближе к новому аккорду, чем к прежнему; число смен"""
    f = np.fft.rfftfreq(4 * M, 1 / sr); W = np.hanning(M); ok = (f > lo) & (f < hi); pc = np.round(12 * np.log2(f[ok] / 440)).astype(int) % 12
    def ch(t):
        s = y[max(0, int(t * sr)):int(t * sr) + M]; o = np.zeros(12)
        if len(s) == M: np.add.at(o, pc, np.abs(np.fft.rfft(s * W, 4 * M))[ok] ** 2)
        return np.sqrt(o / (o.sum() + 1e-12))
    R = []
    for p, q, n in zip(b, b[1:], b[2:]):
        L0, L = q - p, n - q
        if abs(L / L0 - 1) > .35: continue
        O, Z = (np.mean([ch(a + d * i / 8) for i in (3, 4, 5)], 0) for a, d in ((p, L0), (q, L)))
        if O @ Z / (np.linalg.norm(O) * np.linalg.norm(Z) + 1e-9) < skip:
            R.append([ch(q + .01 + L * i / 8) @ (Z - O) > 0 for i in range(-3, 4)])
    return np.array(R).reshape(-1, 7).mean(0) if R else None, len(R)


if part_notes.shape[1] > 1:      # из партии пианино - только смены аккорда
    keep, last = [], None
    for a in b:
        c = frozenset(int(x) % 12 for x in part_notes[np.abs(part_notes[:, 0] - a) < .05, 2])
        if c != last: keep.append(a); last = c
    b = np.array(keep)
for nm, lo, hi in (('бас', 70, 250), ('верх', 250, 1500)):
    u, k = changes(y, sr, b, lo, hi)
    print(f'  {nm}: смен {k}' + ('' if u is None else '; новый аккорд на восьмой ' + '  '.join(f'{i:+d}:{100 * v:.0f}%' for i, v in zip(range(-3, 4), u))) + ('' if k >= 15 else ' (мало смен)'))
