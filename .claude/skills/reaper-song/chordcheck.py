# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Сверка аккордов песни с гитарой: какой из аккордов файла слышно в каждом. Делать до вставки партий.

  uv run chordcheck.py <guitar.wav> --chord 2.066 --beats 4 --first 0.57 --song song.txt

Печатает расхождения: время, аккорд из файла и тот, что ближе к звуку. Квинта (си и фа-диез без терции) считается за свой аккорд.
Сравниваются только аккорды, названные в файле: чужой, не названный вовсе, видно по низкой близости у всех (меньше 0.6).
"""
import argparse
import numpy as np


def templates(names, parse_chord):
    out = {}
    for n in names:
        root, pcs, _ = parse_chord(n)
        v = np.zeros(12); v[list(pcs)] = 1; out[n] = [v / np.linalg.norm(v)]
        if (root + 7) % 12 in pcs:
            p = np.zeros(12); p[[root, (root + 7) % 12]] = 1; out[n].append(p / np.linalg.norm(p))
    return out


def closeness(chroma, tpl):
    q = chroma / (np.linalg.norm(chroma) + 1e-9)
    return {n: max(float(q @ v) for v in vs) for n, vs in tpl.items()}


def main():
    import librosa
    from bass import read_song
    from piano import HOP, chord_starts, parse_chord
    ap = argparse.ArgumentParser()
    ap.add_argument('wav'); ap.add_argument('--chord', type=float); ap.add_argument('--grid', help='свои начала аккордов, см. piano.py'); ap.add_argument('--second', type=int, default=4)
    ap.add_argument('--first', type=float); ap.add_argument('--beats', type=int); ap.add_argument('--song', required=True)
    a = ap.parse_args()
    names = read_song(a.song, lambda c: (c, [c], c), None, by_root=True)
    names = [n[2][0] for n in names]
    y, sr = librosa.load(a.wav, sr=22050, mono=True)
    t = chord_starts(y, sr, a.chord, a.second, a.first, a.beats, a.grid)[0]
    t = np.r_[t, min(len(y) / sr, t[-1] + np.median(np.diff(t)))]
    C = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP, fmin=librosa.note_to_hz('E2'), n_octaves=4)
    tpl, bad = templates(sorted(set(names)), parse_chord), 0
    for k, c in enumerate(names[:len(t) - 1]):
        s = closeness(C[:, int((t[k] + .05) * sr / HOP):int((t[k] + .8 * (t[k + 1] - t[k])) * sr / HOP) + 1].mean(1), tpl)
        w = max(s, key=s.get)
        if w != c or s[w] < 0.6:
            bad += 1
            print(f'{k:3d} {int(t[k] // 60)}:{t[k] % 60:04.1f} в файле {c}, слышно {w}: ' + ' '.join(f'{n} {v:.2f}' for n, v in s.items()))
    print(f'аккордов {len(names)}, расхождений {bad}')


if __name__ == '__main__':
    main()
