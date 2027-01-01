# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile", "numba>=0.61"]
# ///
"""Ритм партий против гитары - перед каждым рендером с ударными. Код 1, если что-то ниже нормы.

  uv run rhythmcheck.py <guitar.wav> <папка партий> [--grid grid.txt] [--bars 1:00-1:20]

Ловит три причины, по которым пользователь 01.01.2027 забраковал пять песен из семи (hitcheck.py и downbeat.py их пропустили):
  доля   - аккорд на гитаре меняется не там, где начало такта («Цепочка»: такт позже на 0.3-0.4 с, «бас не в ту долю»);
  бой    - гитара бьёт группами (3+3+3+3+4, 3+3+2), а хэт, бас или малый идут ровными восьмыми («Будем были»: хэт 60 % на ударах);
  сетка  - такт или темп сменился посреди песни («Метель»: припев медленнее куплета, бочка 48 %).
grid.txt - начала тактов, bass.txt - аккорд на такт сетки, drums_*.tsv, bass.tsv, piano.tsv - что есть в папке.
Норма: смена аккорда до 0.2 с от начала такта у 85 % смен, каждый инструмент от 85 % нот на ударах гитары.
Ниже нормы допустимо, если гитара там тянет, а не бьёт, или малый честно стоит в паузе боя: назвать место и причину.
Ноты, поставленные по этим же ударам (groove.py), дают высокий процент сами собой: тогда решают смена аккордов и слух.
«На слабом подхвате» - предупреждение: гитара бьёт парами, нота стоит на слабом из пары и спешит на 0.13 с («Будем были»: 19-23 %, после
правки 0). «Метель» с 16-20 % пользователь принял, поэтому на код выхода не влияет - слушать названные места.
Все ноты на ударах - ещё не верная доля: «Цепочка» прошла с 94-100 %, а припев стоял мимо долей. Долю искать по басовым ударам и ударным слогам.
Пик атаки отстаёт от щипка на 12-31 мс. Голос в той же записи (Zoom) даёт лишние удары.
"""
import argparse, collections, os, re, sys
import numpy as np

SR, HOP, NEAR, SHIFT, NORM, PICKUP = 22050, 128, .04, .2, 85, 15
DRUMS = (('бочка', (35, 36)), ('малый', (37, 38, 40)), ('хэт/райд', (42, 44, 46, 51, 53, 59)))
NOTE = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def sec(s):
    m, x = s.split(':'); return int(m) * 60 + float(x)


def mmss(t): return f'{int(t // 60)}:{t % 60:05.2f}'


def strokes(y, sr=SR):
    """Времена ударов гитары и их сила."""
    import librosa
    o = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    p = librosa.util.peak_pick(o, pre_max=8, post_max=8, pre_avg=40, post_avg=40, delta=o.max() * .05, wait=12)
    return p * HOP / sr, o[p]


def accents(y, hits, sr=SR):
    """Сила удара с верхом: у слабого подхвата пары верх в разы тише, чем у сильного удара следом."""
    import librosa
    def at(**k):
        e = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP, **k); i = (hits * sr / HOP).round().astype(int)
        v = np.array([e[max(0, j - 6):j + 7].max() for j in i]); return v / (np.percentile(v, 90) + 1e-9)
    return np.minimum(1.5, at()) + np.minimum(1.6, at(fmin=2000, n_mels=20))


def pickups(notes, hits, acc, gap=(.08, .19), ratio=1.25):
    """Ноты на слабом подхвате: сильный удар стоит через 0.08-0.19 с. True - нота спешит."""
    out = []
    for t in notes:
        k = int(np.argmin(np.abs(hits - t))); n = k + 1
        out.append(abs(hits[k] - t) <= NEAR and n < len(hits) and gap[0] <= hits[n] - hits[k] <= gap[1] and acc[n] > ratio * acc[k])
    return np.array(out, bool)


def chords(lines):
    """bass.txt или song.txt: аккорд на каждый такт; «стиль сила: D Gm x2»."""
    out = []
    for l in lines:
        l = l.strip()
        if ':' not in l or l.startswith('#'): continue
        b = l.split(':', 1)[1].split(); k = 1
        if b and re.fullmatch(r'x\d+', b[-1]): k = int(b.pop()[1:])
        out += [c for c in b if re.match(r'[A-G]', c)] * k
    return out


def template(c):
    m = re.match(r'([A-G])([#b]?)(m(?!aj))?', c); r = NOTE[m[1]] + (m[2] == '#') - (m[2] == 'b')
    v = np.zeros(12); v[[r % 12, (r + (3 if m[3] else 4)) % 12, (r + 7) % 12]] = 1 / 3
    return v


def change_at(chroma, rate, t, bar, old, new):
    """Сдвиг смены аккорда от t, с: ступень, лучше всего делящая «прежний» и «новый»."""
    a, b = max(0, int((t - bar * .85) * rate)), int((t + bar * .85) * rate)
    x = (template(new) - template(old)) @ chroma[:, a:b]; x = x - np.median(x)
    return (a + int(np.argmin(np.cumsum(x)))) / rate - t


def on_strokes(notes, hits, near=NEAR):
    return np.array([np.abs(hits - t).min() <= near for t in notes]) if len(notes) else np.zeros(0, bool)


def slots(notes, ok, grid, n=16):
    """Доля попаданий по шестнадцатым такта: {номер: (процент, нот)}."""
    c = collections.defaultdict(list)
    for t, e in zip(notes, ok):
        i = np.searchsorted(grid, t + .05) - 1
        if 0 <= i < len(grid) - 1: c[int(round((t - grid[i]) / (grid[i + 1] - grid[i]) * n)) % n].append(e)
    return {k: (100 * np.mean(v), len(v)) for k, v in sorted(c.items())}


def parts(folder):
    out = []
    for v in ('light', 'kit'):
        f = os.path.join(folder, f'drums_{v}.tsv')
        if os.path.exists(f):
            r = np.loadtxt(f, ndmin=2)
            out += [(f'{v} {nm}', np.sort(r[np.isin(r[:, 2], ps), 0])) for nm, ps in DRUMS]
    for v in ('bass', 'piano'):
        f = os.path.join(folder, f'{v}.tsv')
        if os.path.exists(f): out.append((v, np.unique(np.loadtxt(f, ndmin=2)[:, 0].round(2))))
    return [(n, t) for n, t in out if len(t)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('guitar'); ap.add_argument('parts'); ap.add_argument('--grid'); ap.add_argument('--bars')
    a = ap.parse_args()
    import librosa
    y, _ = librosa.load(a.guitar, sr=SR); hits, power = strokes(y); top = np.percentile(power, 95)
    grid = np.loadtxt(a.grid or os.path.join(a.parts, 'grid.txt'), ndmin=2)[:, 0]; P = parts(a.parts); bad = []
    if a.bars:
        lo, hi = map(sec, a.bars.split('-')); print('такт: удары гитары в шестнадцатых (* - сильный) | ноты')
        for s, e in zip(grid, grid[1:]):
            if not lo <= s < hi: continue
            q = lambda t: (t - s) / (e - s) * 16
            g = ' '.join(f"{q(t):.1f}{'*' if v > .7 * top else ''}" for t, v in zip(hits, power) if s - .04 <= t < e - .04)
            print(f'{mmss(s)} {e - s:.2f} | {g} |', '; '.join(f"{n}: {' '.join(f'{q(t):.0f}' for t in ts if s - .04 <= t < e - .04)}" for n, ts in P))
        return
    f = os.path.join(a.parts, 'bass.txt'); ch = chords(open(f, encoding='utf-8')) if os.path.exists(f) else []
    if ch and abs(len(ch) - len(grid)) <= 2:
        h = 256; C = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=h, fmin=librosa.midi_to_hz(38), n_octaves=4); C = C / (C.sum(0) + 1e-9)
        D = [(grid[i], change_at(C, SR / h, grid[i], grid[i + 1] - grid[i], ch[i - 1], ch[i])) for i in range(1, min(len(ch), len(grid) - 1)) if ch[i] != ch[i - 1]]
        far = [(t, d) for t, d in D if abs(d) > SHIFT]; p = 100 * (1 - len(far) / max(1, len(D)))
        print(f'доля: смен {len(D)}, в {SHIFT} с от начала такта {p:.0f}%' + (f", медиана {np.median([d for _, d in D]):+.2f} с" if D else ''))
        if far: print('  мимо:', ' '.join(f'{mmss(t)}({d:+.2f})' for t, d in far[:25]))
        if p < NORM: bad.append('доля')
    else:
        print(f'доля: не проверена - в bass.txt аккордов {len(ch)}, тактов в сетке {len(grid)}'); bad.append('доля не проверена')
    rng = np.random.default_rng(0)
    for n, t in P:
        ok = on_strokes(t, hits); p = 100 * ok.mean(); r = 100 * np.mean([on_strokes(t + s, hits).mean() for s in rng.uniform(.3, 3, 20)])
        print(f"{n}: {len(t)}, на ударе {p:.0f}% (случайно {r:.0f}%){' <<<' if p < NORM else ''} |", ' '.join(f'{k}:{v:.0f}%/{c}' for k, (v, c) in slots(t, ok, grid).items() if c > 3))
        if p < NORM: bad.append(n)
    A = accents(y, hits)
    for n, t in P:
        if 'бочка' not in n and 'малый' not in n and n != 'bass': continue
        w = pickups(t, hits, A); p = 100 * w.mean()
        if p > PICKUP: print(f"{n}: {p:.0f}% нот на слабом подхвате, сильный удар через 0.1-0.2 с <<< |", ' '.join(mmss(x) for x in t[w][:15]))
    print('ниже нормы: ' + ', '.join(bad) + ' - смотреть --bars' if bad else 'ритм в норме'); sys.exit(bool(bad))


if __name__ == '__main__': main()
