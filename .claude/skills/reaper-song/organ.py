# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Партия органа по аккордам на сетке ударных и баса.

  uv run organ.py <guitar.wav> --chord 1.43 --first 3.4 --song organ.txt -o organ.tsv
  bash piano.sh "<проект>.rpp" organ.tsv --track organ --fx organ-soft --vol -14

organ.txt - как song.txt у piano.py: `стиль громкость: аккорды`, `x4` в конце - повторить. Стили:
  rest - молчит
  one  - одна тянущаяся нота (верхняя из аккорда): для куплета под голосом
  pad  - три ноты, общие с соседним аккордом не перебираются, а тянутся
  push - три ноты и верхняя октава, аккорд берётся заново на 1 и на втором акценте гитары (--accents, по умолчанию 4-я восьмая)
  end  - последний аккорд, звучит --tail секунд
"""
import argparse, random, sys
import numpy as np
from bass import read_song
from piano import right_hand

STYLES = ('rest', 'one', 'pad', 'push', 'end')
MAXTIE = 7.5   # сэмпл 9 с, дальше перебрать


def voicing(cur, prev):
    """Три ноты в C4-A4: ближайшие к прошлому аккорду, поверх пианино (оно в G3-A4)."""
    root, pcs = cur
    return [n + 5 for n in right_hand((root - 5) % 12, [(p - 5) % 12 for p in sorted(pcs)], [n - 5 for n in prev] if prev else None)]


def part(slots, s, tail, seed=4, second=3):
    rnd, notes, prev, held = random.Random(seed), [], None, {}

    def stop(n, x):
        t0, v = held.pop(n); notes.append((t0, x, n, v))

    for k, (st, v, cur) in enumerate(slots):
        t0, t1 = s[k], s[k + 1]
        if st == 'rest':
            for n in list(held): stop(n, t0)
            prev = None; continue
        ch = voicing(cur, prev); prev = ch
        want = {'one': ch[-1:], 'pad': ch, 'push': ch + [ch[0] + 12], 'end': ch}[st]
        for n in list(held):
            if n not in want or st in ('push', 'end') or t1 - held[n][0] > MAXTIE: stop(n, t0)
        for n in want:
            if n not in held: held[n] = (t0, max(1, min(127, v + rnd.randint(-2, 2))))
        if st == 'push':
            m = t0 + second * (t1 - t0) / 8
            for n in want: stop(n, m - 0.04); held[n] = (m, max(1, v - 6))
        if st == 'end':
            for n in list(held): stop(n, t0 + tail)
    for n in list(held): stop(n, s[len(slots)])
    return sorted(notes)


def main():
    import librosa
    from piano import parse_chord
    ap = argparse.ArgumentParser()
    ap.add_argument('wav'); ap.add_argument('--chord', type=float); ap.add_argument('--grid', help='свои начала аккордов, см. piano.py'); ap.add_argument('--second', type=int, default=4)
    ap.add_argument('--first', type=float); ap.add_argument('--song', required=True); ap.add_argument('-o', required=True)
    ap.add_argument('--tail', type=float, default=4); ap.add_argument('--beats', type=int, help='4 - аккорд на такт, 2 - на полтакта, см. piano.py')
    ap.add_argument('--accents', default='1,4,7')
    a = ap.parse_args()
    s = grid(a.wav, a.chord, a.second, a.first, a.beats, a.grid)
    slots = read_song(a.song, parse_chord, STYLES, by_root=True)
    if len(slots) > len(s) - 1:
        sys.exit(f'в партии {len(slots)} аккордов, в записи {len(s) - 1}')
    notes = part(slots, s, a.tail, second=int(a.accents.split(',')[1]) - 1)
    print(f'аккордов {len(slots)} из {len(s) - 1}, нот {len(notes)}, от {min(n[2] for n in notes)} до {max(n[2] for n in notes)}')
    with open(a.o, 'w') as f:
        for n in notes:
            f.write('%.4f\t%.4f\t%d\t%d\n' % n)


def grid(wav, chord, second, first, beats=None, file=None):
    """Сглаженные начала аккордов, как у ударных и баса, плюс конец последнего."""
    import librosa
    from piano import chord_starts, smooth
    y, sr = librosa.load(wav, sr=22050, mono=True)
    t, _, _ = chord_starts(y, sr, chord, second, first, beats, file)
    s = t if file else smooth(t)
    return np.r_[s, s[-1] + np.median(np.diff(s))]


if __name__ == '__main__':
    main()
