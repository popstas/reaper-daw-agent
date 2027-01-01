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
from scipy.fft import next_fast_len, rfft
warnings.filterwarnings('ignore')
BACK = ('бэк', 'хор', 'back')


def kweight(x, sr):
    """K-взвешивание дорожки. Фильтры линейны, поэтому фейдеры и суммы считаются уже по взвешенному сигналу."""
    for f in pyln.Meter(sr)._filters.values(): x = np.stack([f.apply_filter(x[:, c]) for c in range(x.shape[1])], 1)
    return x.astype('float32')


def files(prefix, skip=()):
    b = os.path.basename(prefix); out = {}
    for f in sorted(glob.glob(glob.escape(prefix) + '_*.*')):
        n = os.path.basename(f)[len(b) + 1:].rsplit('.', 1)[0]
        if n not in skip and n != 'weak' and not n.startswith('weak_'): out[n] = f   # <имя>_full_weak.mp3 - второй рендер, не стем
    if 'mic' not in out:
        sys.exit(f'нет стемов {prefix}_*.mp3 (нужен mic)')
    return out


class Stems:
    """Стемы как попарные произведения по блокам 0.1 с: громкость любой смеси - сумма по парам, без самого звука."""
    def __init__(self, paths):
        K, F = {}, {}
        for n, p in paths.items():
            x, sr = sf.read(p, always_2d=True, dtype='float32'); self.sr = sr
            m = x.mean(1); m = m[:len(m) // 16 * 16].reshape(-1, 16).mean(1)        # до 3 кГц / 2: хватает для низа
            F[n] = m; K[n] = kweight(x, sr)
        self.names = list(K); self.h = h = int(.1 * sr); nb = min(len(x) for x in K.values()) // h
        N = len(self.names); self.G = np.zeros((nb, N, N)); self.low = np.zeros((N, N))
        nf = next_fast_len(max(map(len, F.values())), real=True); hz = np.fft.rfftfreq(nf, 16 / sr); w = (hz > 40) & (hz < 100)
        L = [rfft(F[n], nf)[w] for n in self.names]
        for a in range(N):
            for b in range(a, N):
                g = (K[self.names[a]][:nb * h] * K[self.names[b]][:nb * h]).sum(1).reshape(nb, h).sum(1)
                self.G[:, a, b] = self.G[:, b, a] = g; self.low[a, b] = self.low[b, a] = np.real(np.vdot(L[a], L[b]))

    def vec(self, gains, only=None):
        return np.array([10 ** (gains.get(n, 0) / 20) if only is None or n in only else 0. for n in self.names])

    def lufs(self, v, a=0, z=None):
        """Громкость смеси с порогами BS.1770: окна 0.4 с, шаг 0.1. a, z - блоки по 0.1 с."""
        e = np.einsum('kij,i,j->k', self.G[a:z], v, v)
        if len(e) < 4: return float('-inf')
        q = np.convolve(e, np.ones(4), 'valid') / (4 * self.h); q = q[q > 10 ** ((-70 + .691) / 10)]
        if not len(q): return float('-inf')
        q = q[q > q.mean() / 10]; return float(-.691 + 10 * np.log10(q.mean()))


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
    X = Stems(files(a.prefix, {n.replace(' ', '_') for n in a.mute})); I = X.lufs
    if a.before:
        B = Stems(files(a.before)); ref = B.lufs(B.vec({})); refl = B.low.sum()
    w, top = int(a.win * 10), I(X.vec({}, ['mic']))
    wins = [i for i in range(0, len(X.G) - w // 2, w) if I(X.vec({}, ['mic']), i, i + w) > top - 6]
    print('окна: ' + ' '.join(f'{i // 600}:{i // 10 % 60:02d}' for i in wins))
    back = [n for n in X.names if n.startswith(BACK)]; inst = [n for n in X.names if n != 'mic' and n not in back]
    for v in a.variants:
        g = parse(v, X.names); tot, m, ins = X.vec(g), X.vec(g, ['mic']), X.vec(g, inst); i = I(tot)
        thr = f', порог {a.limiter + i - ref:.1f}' if a.before and a.limiter is not None else ''
        low = f', 40-100 Гц {10 * np.log10(tot @ X.low @ tot / refl) - i + ref:+.1f} dB к «до» при той же громкости' if a.before else ''
        print(f'[{v}] сумма {i:.1f}{thr}{low}')
        print('  голос - инструменты: ' + ' '.join(f'{I(m, k, k + w) - I(ins, k, k + w):+.1f}' for k in wins))
        for n in inst + back:
            l = I(X.vec(g, [n])); print(f'  {n:14s} {l:.1f}' + (f'  к голосу {l - I(m):+.1f}' if n in back else ''))


if __name__ == '__main__':
    main()
