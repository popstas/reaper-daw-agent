# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "soundfile"]
# ///
"""Сэмплы бас-гитары для ReaSamplOmatic5000: басового VSTi на nb нет, чужих библиотек не надо.

  uv run bass_samples.py <папка>        bass_28.wav ... bass_46.wav, 48 кГц, 24 бит, моно

Щипок пальцем считается суммой гармоник: место щипка и датчика гасит часть из них, верхние затухают быстрее нижних,
лёгкая перегрузка добавляет вторую гармонику - без неё на маленьких динамиках баса не слышно.
Нота на файл, сэмплер тянет её на два полутона вверх (зоны - bass-zones в piano.sh).
"""
import sys
from pathlib import Path
import numpy as np
import soundfile as sf

SR, LEN = 48000, 6.0
ZONES = (28, 31, 34, 37, 40, 43, 46)


def note(midi):
    f0 = 440 * 2 ** ((midi - 69) / 12)
    t = np.arange(int(SR * LEN)) / SR
    rnd = np.random.default_rng(midi)
    x = np.zeros_like(t)
    for n in range(1, 60):
        f = n * f0 * np.sqrt(1 + 6e-5 * n * n)
        if f > 5000:
            break
        amp = abs(np.sin(np.pi * n * 0.21)) / n * (0.25 + abs(np.sin(np.pi * n * 0.11))) / (1 + (f / 900) ** 2) ** 0.75
        t60 = 7.0 * (41.2 / f0) ** 0.4 / (1 + (f / 330) ** 1.1)
        # две скорости затухания: быстрый удар и долгий хвост
        env = 0.45 * 10 ** (-3 * t / (0.35 * t60)) + 0.55 * 10 ** (-3 * t / t60)
        x += amp * env * np.sin(2 * np.pi * f * t + rnd.uniform(-0.3, 0.3))
    x *= 1 - np.exp(-t / 0.0025)
    # касание пальца: глухой щелчок 10 мс
    k = np.convolve(rnd.standard_normal(len(t)), np.hanning(60) / 30, 'same') * np.exp(-t / 0.006)
    x = x / abs(x).max() + 0.05 * k
    x = np.tanh(1.3 * x + 0.12) - np.tanh(0.12)
    x -= np.convolve(x, np.ones(4801) / 4801, 'same')
    fade = int(0.3 * SR); x[-fade:] *= np.linspace(1, 0, fade)
    x[:24] *= np.linspace(0, 1, 24)
    return 0.7 * x / abs(x).max()


if __name__ == '__main__':
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    for m in ZONES:
        sf.write(out / f'bass_{m}.wav', note(m), SR, subtype='PCM_24')
    print('записано', len(ZONES), 'в', out)
