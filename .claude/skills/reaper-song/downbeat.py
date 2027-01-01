# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Стоит ли начало такта на настоящей доле. hitcheck.py этого не видит: он сверяет попадание в любую восьмую.

  uv run downbeat.py <имя> piano.tsv|grid.txt guitar.wav mic.wav

Печатает силу начал звука гитары и голоса по восьмым (/8) и по шестым (/6, вальс) от начала каждого аккорда. Норма: на 0 гитара 85-100.
Сбито: на 0 гитара слабая (меньше 60), а голос сильнее на нечётных восьмых, чем на чётных (чёт/нечет меньше 0.8). «Дерево»
01.01.2027: 0 - 43, чёт/нечет 0.66 - гитара берёт аккорд затактом на восьмую раньше доли, и сетка приняла затакт за начало такта.
"""
import sys, numpy as np, librosa
if len(sys.argv) != 5:
    sys.exit(__doc__)
name, part, g, m = sys.argv[1:5]; sr = 22050; h = 128
y = librosa.load(g, sr=sr)[0]; v = librosa.load(m, sr=sr)[0]
d = np.loadtxt(part, ndmin=2)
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
