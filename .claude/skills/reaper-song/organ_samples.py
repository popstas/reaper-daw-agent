# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "soundfile"]
# ///
"""Сэмплы электрооргана для ReaSamplOmatic5000: регистры (синусы 16', 8', 5 1/3'...), щелчок клавиши, медленный Лесли в стерео.

  uv run organ_samples.py <папка> soft|bright        organ_soft_57.wav ... , 48 кГц, 24 бит, стерео, 9 с

soft - мягкий подклад (три нижних регистра и чуть верха), bright - с верхними регистрами и лёгкой перегрузкой.
Вращение у всех нот начинается с одной фазы, поэтому аккорд качается целиком.
"""
import sys
from pathlib import Path
import numpy as np
import soundfile as sf

SR, LEN = 48000, 9.0
ZONES = tuple(range(57, 82, 3))
RATIO = (0.5, 1.5, 1, 2, 3, 4, 5, 6, 8)
BARS = {'soft': (5, 3, 8, 4, 0, 2, 0, 0, 0), 'bright': (6, 5, 8, 7, 5, 5, 2, 2, 3)}


def note(midi, kind):
    f0 = 440 * 2 ** ((midi - 69) / 12)
    t = np.arange(int(SR * LEN)) / SR
    rate, depth = (0.8, 0.10) if kind == 'soft' else (0.9, 0.14)
    out = []
    for side in (0, np.pi * 0.7):
        rot = np.sin(2 * np.pi * rate * t + side)
        # эффект Доплера: +-4 цента, громкость верхних регистров качается сильнее нижних
        ph = t + 0.0023 / (2 * np.pi * rate) * -np.cos(2 * np.pi * rate * t + side)
        x = np.zeros_like(t)
        for r, b in zip(RATIO, BARS[kind]):
            if b and r * f0 < 7000:
                x += 10 ** (-(8 - b) * 3 / 20) * (1 + depth * min(r, 3) / 1.5 * rot) * np.sin(2 * np.pi * r * f0 * ph + r)
        out.append(x)
    y = np.stack(out, 1)
    y /= abs(y).max()
    if kind == 'bright':
        y = np.tanh(1.8 * y)
    a = 0.012 if kind == 'soft' else 0.004
    y *= (1 - np.exp(-t / a))[:, None]
    n = np.random.default_rng(midi).standard_normal(len(t)) * np.exp(-t / 0.002)
    y += (0.01 if kind == 'soft' else 0.03) * n[:, None]
    fade = int(0.2 * SR); y[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return 0.5 * y / abs(y).max()


if __name__ == '__main__':
    out, kind = Path(sys.argv[1]), sys.argv[2]; out.mkdir(parents=True, exist_ok=True)
    for m in ZONES:
        sf.write(out / f'organ_{kind}_{m}.wav', note(m, kind), SR, subtype='PCM_24')
    print('записано', len(ZONES), 'в', out)
