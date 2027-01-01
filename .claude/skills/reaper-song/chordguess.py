# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Темп, такт и аккорды песни, которую никто не разобрал: черновик song.txt для piano.py. Проверять chordcheck.py.

  uv run chordguess.py <guitar.wav>                                         периоды повтора атак: шестнадцатая, четверть, полутакт, такт
  uv run chordguess.py <guitar.wav> --chord 1.033                           аккорд в каждом шаге, с серединой шага
  uv run chordguess.py <guitar.wav> --chord 2.066 --beats 4 --first 0.57    то же по тактам

Колонки: номер, время, аккорд, близость первой и второй половины шага к своему лучшему аккорду, бас. Половины разные - аккорд меняется
внутри шага: сетка сдвинута (--beats 4 и другой --first) или шаг вдвое длиннее нужного. `5` после аккорда - квинта без терции:
мажор или минор взять из тональности, соседних аккордов и голоса.
"""
import argparse
import numpy as np


def periods(y, sr):
    import librosa
    o = librosa.onset.onset_strength(y=y, sr=sr, hop_length=128); fr = sr / 128
    o = o - o.mean(); n = len(o)
    f = np.fft.rfft(o, 2 * n); ac = np.fft.irfft(f * np.conj(f))[:n]; ac /= ac[0]
    lo, hi = int(.12 * fr), int(6 * fr)
    pk = [i for i in range(lo, hi) if ac[i] == ac[max(0, i - 8):i + 9].max()]
    return [(i / fr, ac[i]) for i in sorted(sorted(pk, key=lambda i: -ac[i])[:14])]


def guess(c, bass, parse_chord, names):
    q = c / (np.linalg.norm(c) + 1e-9); best = []
    for n in names:
        root, pcs, _ = parse_chord(n.rstrip('5'))
        if n.endswith('5'): pcs = [root, (root + 7) % 12]
        v = np.zeros(12); v[list(pcs)] = 1
        best.append((float(q @ v) / np.sqrt(len(pcs)) + (.06 if root == bass else 0) - (.04 if len(pcs) == 4 else 0) - (.03 if n.endswith('5') else 0), n))
    return max(best)


def main():
    import librosa
    from piano import HOP, NOTES, chord_starts, parse_chord
    ap = argparse.ArgumentParser()
    ap.add_argument('wav'); ap.add_argument('--chord', type=float); ap.add_argument('--second', type=int, default=4)
    ap.add_argument('--first', type=float); ap.add_argument('--beats', type=int)
    a = ap.parse_args()
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    if not a.chord:
        print('период, с: сила повтора'); print('\n'.join(f'{p:.3f}: {v:.2f}' for p, v in periods(y, sr))); return
    t, acc, dt = chord_starts(y, sr, a.chord, a.second, a.first, a.beats); d = np.diff(t)
    prof = [np.mean([acc[max(0, int((x + k * w / 8) / dt) - 3):int((x + k * w / 8) / dt) + 4].max(initial=0) for x, w in zip(t, d)]) for k in range(8)]
    print(f'шагов {len(d)}, длина {np.median(d):.3f} ({d.min():.2f}-{d.max():.2f}); акценты по восьмым: ' + ' '.join(f'{k + 1}:{v:.2f}' for k, v in enumerate(prof)))
    E = librosa.note_to_hz('E2')
    C = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP, fmin=E, n_octaves=4)
    B = np.abs(librosa.cqt(y, sr=sr, hop_length=HOP, fmin=E, n_bins=17))
    names = [n + q for n in NOTES for q in ('', 'm', '5', '7', 'm7')]
    part = lambda x, z: slice(int(x * sr / HOP), max(int(z * sr / HOP), int(x * sr / HOP) + 1))
    tot, seq = np.zeros(12), []
    for k in range(len(d)):
        m = (t[k] + t[k + 1]) / 2; r = []
        for x, z in ((t[k] + .04, t[k + 1]), (t[k] + .04, m), (m + .04, t[k + 1])):
            r.append(guess(C[:, part(x, z)].mean(1), (int(np.argmax(B[:, part(x, z)].mean(1))) + 4) % 12, parse_chord, names))
        bs = NOTES[(int(np.argmax(B[:, part(t[k] + .04, m)].mean(1))) + 4) % 12]
        tot += C[:, part(t[k], t[k + 1])].mean(1); seq.append(r[0][1])
        print(f'{k:3d} {int(t[k] // 60)}:{t[k] % 60:04.1f} {r[0][1]:5s} {r[0][0]:.2f} | {r[1][1]:5s} {r[2][1]:5s} {"<> " if r[1][1] != r[2][1] else "   "}| бас {bs}')
    print('по 8: ' + ' | '.join(' '.join(seq[i:i + 8]) for i in range(0, len(seq), 8)))
    print('ноты песни: ' + ' '.join(f'{NOTES[j]}{tot[j] / tot.max():.1f}' for j in np.argsort(-tot)))


if __name__ == '__main__':
    main()
