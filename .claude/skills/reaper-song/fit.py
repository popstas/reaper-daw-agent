"""Раскладка хода аккордов по записи гитары (Витерби по цветности). Зовёт chordsheet.py."""
import librosa
import numpy as np

HOP = 2048
SR = 22050


def features(path):
    y, _ = librosa.load(path, sr=SR, mono=True)
    tune = librosa.estimate_tuning(y=y, sr=SR)
    c = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=librosa.note_to_hz('C2'), n_bins=60, tuning=tune))
    full = c.reshape(5, 12, -1).sum(0); low = c[:24].reshape(2, 12, -1).sum(0)   # 130 Гц и ниже - бас гитары
    rms = librosa.amplitude_to_db(np.sqrt((c ** 2).sum(0)) + 1e-9, ref=np.max)
    unit = lambda m: m / (np.linalg.norm(m, axis=0) + 1e-9)
    return unit(full), unit(low), rms, tune


def templates(chords, qual):
    f, b = [], []
    for root, q in chords:
        v = np.full(12, 0.0)
        for p in qual[q]:
            v[(root + p) % 12] = 1.0 if p in (0, 7) else 0.8
        f.append(v / np.linalg.norm(v)); w = np.zeros(12); w[root] = 1; w[(root + 7) % 12] = .5; b.append(w / np.linalg.norm(w))
    return np.array(f), np.array(b)


def viterbi(score, edges, stay, known, foreign):
    n, T = score.shape[0], score.shape[1]
    trans = np.full((n, n), -foreign); trans[edges] = -known; np.fill_diagonal(trans, 0)
    d = score[:, 0].copy(); back = np.zeros((T, n), int)
    for t in range(1, T):
        m = d[:, None] + trans; back[t] = m.argmax(0); d = m.max(0) + score[:, t]
    p = [int(d.argmax())]
    for t in range(T - 1, 0, -1):
        p.append(back[t][p[-1]])
    return np.array(p[::-1]), float(d.max()) / T


def run(rows, a, name, qual):
    full, low, rms, tune = features(a.wav)
    chords = sorted({c for r in rows for c in r}); idx = {c: i for i, c in enumerate(chords)}
    seq = [idx[c] for r in rows for c in r]; edges = np.zeros((len(chords),) * 2, bool)
    for x, y in zip(seq, seq[1:] + seq[:1]):
        edges[x, y] = True
    for r in rows:
        edges[idx[r[-1]], idx[r[0]]] = True        # строка повторяется
    f, b = templates(chords, qual); best = []
    play = rms > -35
    for s in ([a.shift % 12] if a.shift is not None else range(12)):
        sc = 0.65 * np.roll(f, s, 1) @ full + 0.35 * np.roll(b, s, 1) @ low
        path, val = viterbi(sc, edges, 0, 0.9, 1.8); best.append((val, s, path, sc))
    best.sort(key=lambda r: -r[0] - .015 * (r[1] == 0))    # строй базы вероятнее: пишут как поют
    val, s, path, sc = best[0]
    sec = lambda i: i * HOP / SR
    mm = lambda t: f'{int(t // 60)}:{t % 60:04.1f}'
    print(f'сдвиг {s if s < 7 else s - 12:+d} полутонов, близость {val:.3f}' + (f' (следующий сдвиг {best[1][1]:+d}: {best[1][0]:.3f})' if len(best) > 1 else '') + f', строй гитары {tune * 100:+.0f} центов')
    cuts = np.r_[0, np.where(np.diff(path))[0] + 1, len(path)]
    segs = [(sec(i), sec(j), path[i]) for i, j in zip(cuts, cuts[1:]) if play[i:j].mean() > .3]
    for k in range(0, len(segs), 8):
        print('  ' + '  '.join(f'{mm(x)} {name(chords[c], s)} {y - x:.1f}' for x, y, c in segs[k:k + 8]))
    if a.tsv:
        open(a.tsv, 'w').writelines(f'{x:.3f}\t{name(chords[c], s)}\n' for x, y, c in segs)
    if a.piano:
        check(a.piano, segs, chords, s, qual, name, mm)


def check(path, segs, chords, s, qual, name, mm):
    notes = np.array([[float(x) for x in l.split('\t')[:3]] for l in open(path) if l.strip() and not l.startswith('#')])
    starts = np.array([x for x, _, _ in segs]); bad = []; total = 0
    for x, y, c in segs:
        root, q = chords[c]; pcs = {(root + s + p) % 12 for p in qual[q]}
        in_ = notes[(notes[:, 0] >= x - .05) & (notes[:, 0] < y - .25)]
        if len(in_) < 2:
            continue
        total += 1; off = np.mean([int(n) % 12 not in pcs for n in in_[:, 2]])
        if off > .34:
            bad.append(f'{mm(x)} {name(chords[c], s)}: мимо {off:.0%}')
    print(f'партия: аккордов {total}, не сходится {len(bad)}'); print('  ' + '; '.join(bad[:60]))
