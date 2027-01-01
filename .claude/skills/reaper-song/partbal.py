# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "scipy", "soundfile", "pyloudnorm"]
# ///
"""Баланс и порог лимитера для песни с партиями - по стемам, без новых рендеров (render.sh --stems со всеми дорожками).

  uv run partbal.py <папка>/<имя> [--before <папка>/<имя_before> --limiter -10.2] [--mute "piano слабая"] "guitar-1.5 mic+2.5 piano+1" ...

<имя> - то же, что у render.sh: файлы <имя>_<дорожка>.mp3. Вариант - поправки к фейдерам в dB, пробел в имени дорожки - `_`;
пустой вариант "" - как отрендерено. Голос (mic) против суммы инструментов по окнам 15 с, пока поёт (норма 4-6 LU); бэки - отдельно.
--limiter - порог MGA_JSLimiterST в проекте «до»: печатает порог, при котором громкость останется как у «до».
"""
import argparse, glob, os, re, sys, warnings
import numpy as np, pyloudnorm as pyln, soundfile as sf
warnings.filterwarnings('ignore')
BACK = ('бэк', 'хор', 'back')


def load(prefix):
    out = {}
    for f in sorted(glob.glob(glob.escape(prefix) + '_*.*')):
        x, sr = sf.read(f, always_2d=True); out[os.path.basename(f)[len(os.path.basename(prefix)) + 1:].rsplit('.', 1)[0]] = x
    if 'mic' not in out:
        sys.exit(f'нет стемов {prefix}_*.mp3 (нужен mic)')
    n = max(map(len, out.values()))
    return {k: np.pad(x, ((0, n - len(x)), (0, 0))) for k, x in out.items()}, sr


def parse(v, names):
    g = {}
    for w in v.split():
        m = re.fullmatch(r'(.+?)([+-]\d+(?:\.\d+)?)', w)
        if not m or m[1] not in names:
            sys.exit(f'не понял «{w}», дорожки: {", ".join(names)}')
        g[m[1]] = float(m[2])
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('prefix'); ap.add_argument('variants', nargs='+'); ap.add_argument('--before'); ap.add_argument('--limiter', type=float)
    ap.add_argument('--mute', action='append', default=[]); ap.add_argument('--win', type=float, default=15)
    a = ap.parse_args()
    X, sr = load(a.prefix); m = pyln.Meter(sr)
    for n in a.mute: X.pop(n.replace(' ', '_'))
    I = lambda x: m.integrated_loudness(x)
    ref = I(sum(load(a.before)[0].values())) if a.before else None
    w = int(a.win * sr); L = len(X['mic']); top = I(X['mic'])
    wins = [i for i in range(0, L - w // 2, w) if I(X['mic'][i:i + w]) > top - 6]
    print('окна: ' + ' '.join(f'{i // sr // 60}:{i // sr % 60:02d}' for i in wins))
    for v in a.variants:
        g = parse(v, X); s = {n: x * 10 ** (g.get(n, 0) / 20) for n, x in X.items()}
        ins = sum(x for n, x in s.items() if n != 'mic' and not n.startswith(BACK)); tot = sum(s.values()); i = I(tot)
        f = np.abs(np.fft.rfft(tot.mean(1))) ** 2; h = np.fft.rfftfreq(len(tot), 1 / sr)
        low = 10 * np.log10(f[(h > 40) & (h < 100)].sum() / f[h > 40].sum())
        thr = f', порог {a.limiter + i - ref:.1f}' if ref is not None and a.limiter is not None else ''
        print(f'[{v}] сумма {i:.1f}{thr}, 40-100 Гц {low:.0f} dB')
        print('  голос - инструменты: ' + ' '.join(f'{I(s["mic"][k:k + w]) - I(ins[k:k + w]):+.1f}' for k in wins))
        for n in s:
            if n != 'mic': print(f'  {n:14s} {I(s[n]):.1f}' + (f'  к голосу {I(s[n]) - I(s["mic"]):+.1f}' if n.startswith(BACK) else ''))


if __name__ == '__main__':
    main()
