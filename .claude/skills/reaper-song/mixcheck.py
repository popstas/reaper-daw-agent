# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Ударные в готовом рендере стоят там же, где в нотах? Сдвиг партий на начало айтема (arrange.sh без --timeline) в нотах не виден.

  uv run mixcheck.py <имя>_kit.mp3 <имя>_light.mp3 <имя>_before.mp3 guitar.wav drums_kit.tsv drums_light.tsv [с какой секунды]

Разность kit - light - одни ударные, их атаки против нот; before против guitar.wav. Норма - до 0.03 с при чёткости от 5.
"""
import sys, numpy as np, librosa
k, l, b, g, tk, tl = sys.argv[1:7]; sr = 22050; H = 128
L = lambda f: librosa.load(f, sr=sr, mono=True)[0]
k, l, b, g = map(L, (k, l, b, g)); n = min(len(k), len(l)); d = k[:n] - l[:n]
on = lambda y: librosa.onset.onset_strength(y=y, sr=sr, hop_length=H)
def lag(a, c, m=6):
    a = (a - a.mean()) / a.std(); c = (c - c.mean()) / c.std(); N = 2 ** int(np.ceil(np.log2(len(a) + len(c)))); r = np.fft.irfft(np.fft.rfft(a, N) * np.conj(np.fft.rfft(c, N)), N)
    w = int(m * sr / H); r = np.r_[r[-w:], r[:w + 1]]; i = r.argmax(); return (i - w) * H / sr, r[i] / np.median(np.abs(r))
def train(ts, n):
    o = np.zeros(n); [o.__setitem__(slice(max(0, int(t * sr / H) - 1), int(t * sr / H) + 3), 1) for t in ts if t * sr / H < n - 4]; return o
cut = float(sys.argv[7]) if len(sys.argv) > 7 else 0
t = np.r_[np.loadtxt(tk)[:, 0], np.loadtxt(tl)[:, 0]]; e = on(d); e[:int(cut * sr / H)] = 0; t = t[t >= cut]
print('ударные в рендере относительно нот: %+.3f с (чёткость %.0f)' % lag(e, train(t, len(e))))
print('гитара в рендере относительно guitar.wav: %+.3f с (чёткость %.0f)' % lag(on(b), on(g)))
