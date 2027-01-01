# /// script
# requires-python = ">=3.10"
# dependencies = ["praat-parselmouth", "librosa", "numpy", "scipy", "soundfile"]
# ///
"""Бэк-вокал из голоса самого певца: сдвиг высоты без сдвига тембра (PSOLA), интервал - по гамме и аккорду.

  uv run backvocal.py <guitar.wav> <mic.wav> --chord 1.43 --first 3.4 --song bass.txt --plan bv.txt -o back.wav
  bash addtake.sh "<проект>.rpp" back.wav --track back --ref mic --vol -12

--song - любой файл аккордов баса (стили не важны). Время везде - время файла дубля, wav на выходе той же длины, что mic.
bv.txt - `голоса: сколько аккордов`: rest - молчит; 3 и -3 - терция сверху и снизу; 8 и -8 - октава; через запятую - вместе:
  rest: 34
  3: 16
  3,8: 16
--key - тональность (Bm): ступени, которых нет в названных аккордах, иначе уедут на соседнюю ноту.
Терция звучит дважды, слева и справа, с разной задержкой и расстройкой; октава - ближе к середине.
Согласные и паузы приглушены: свистящие в бэке раздваиваются, а в паузах микрофон слышит гитару.
"""
import argparse, re, sys
from collections import Counter
import numpy as np

SCALE_MIN = 60          # короче 60 мс нота - скольжение, интервал не меняем


def interval(pc, voice, chord, scale):
    """Сдвиг в полутонах для ноты pc: терция по гамме, поправленная до ноты аккорда, если рядом с ней полутон."""
    if abs(voice) == 8:
        return 12 if voice > 0 else -12
    d = 1 if voice > 0 else -1
    c = [i for i in (3, 4) if (pc + d * i) % 12 in scale] or [3]
    ok = [i for i in c if (pc + d * i) % 12 in chord]
    if ok:
        return d * ok[0]
    clash = lambda i: any((pc + d * i + s) % 12 in chord for s in (1, -1))
    if clash(c[0]):
        alt = [i for i in (3, 4, 5) if (pc + d * i) % 12 in chord]
        if alt:
            return d * alt[0]
    return d * c[0]


def read_plan(path):
    out = []
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        m = re.fullmatch(r'(rest|-?[38](?:,-?[38])*):\s*(\d+)', line)
        if not m:
            sys.exit(f'не понял строку: {line}')
        out += [() if m[1] == 'rest' else tuple(int(x) for x in m[1].split(','))] * int(m[2])
    return out


def shifts(midi, slot_of, voice, chords, scale):
    """Сдвиг на каждый кадр высоты (nan - без голоса). Нота - медиана за 90 мс, короткие ноты берут сдвиг соседа."""
    n = len(midi); out = np.full(n, np.nan)
    for i in range(n):
        w = midi[max(0, i - 4):i + 5]; w = w[~np.isnan(w)]
        k = slot_of[i]
        if np.isnan(midi[i]) or not len(w) or k < 0 or k >= len(chords):
            continue
        m = np.median(w); near = min((q for q in range(int(m) - 2, int(m) + 4) if q % 12 in scale), key=lambda q: abs(q - m))
        out[i] = interval(near % 12, voice, chords[k], scale)
    i, last = 0, np.nan
    while i < n:
        j = i
        while j < n and (out[j] == out[i] or (np.isnan(out[j]) and np.isnan(out[i]))): j += 1
        if not np.isnan(out[i]) and (j - i) * 10 < SCALE_MIN and not np.isnan(last): out[i:j] = last
        if not np.isnan(out[i]): last = out[i]
        i = j
    return out


def main():
    import parselmouth, soundfile as sf
    from parselmouth.praat import call
    from bass import read_song
    from organ import grid
    from piano import key_scale, parse_chord
    ap = argparse.ArgumentParser()
    ap.add_argument('guitar'); ap.add_argument('mic'); ap.add_argument('--chord', type=float); ap.add_argument('--grid', help='свои начала аккордов, см. piano.py')
    ap.add_argument('--second', type=int, default=4); ap.add_argument('--first', type=float)
    ap.add_argument('--song', required=True); ap.add_argument('--plan', required=True); ap.add_argument('--key')
    ap.add_argument('--beats', type=int, help='4 - аккорд на такт, 2 - на полтакта, см. piano.py'); ap.add_argument('-o', required=True)
    a = ap.parse_args()
    g = grid(a.guitar, a.chord, a.second, a.first, a.beats, a.grid)
    chords = [c[2][1] for c in read_song(a.song, parse_chord, None)]
    scale = scale_for({pc for c in chords for pc in c} | (key_scale(a.key) if a.key else set()), chords)
    plan = read_plan(a.plan)
    y, sr = sf.read(a.mic, dtype='float64'); y = y if y.ndim == 1 else y.mean(1)
    out = np.zeros((len(y), 2))
    env = np.sqrt(np.convolve(y ** 2, np.ones(int(sr * .03)) / int(sr * .03), 'same'))
    k = 0
    while k < len(plan):
        e = k
        while e < len(plan) and plan[e] == plan[k]: e += 1
        if plan[k]:
            def quiet(t):   # граница - в самом тихом месте рядом, чтобы не резать слово
                t = min(t, len(y) / sr)   # mic короче гитары, план - до конца
                i0, i1 = int(max(0, t - .5) * sr), int(min(len(y) / sr, t + .4) * sr)
                return i0 + int(np.argmin(env[i0:i1]))
            i0, i1 = quiet(g[k]), quiet(g[min(e, len(g) - 1)])
            seg = y[i0:i1]; snd = parselmouth.Sound(seg, sr)
            pitch = snd.to_pitch_ac(time_step=0.01, pitch_floor=80, pitch_ceiling=500, voicing_threshold=0.5)
            f, pt = pitch.selected_array['frequency'], pitch.xs()
            midi = np.where(f > 0, 69 + 12 * np.log2(np.maximum(f, 1) / 440), np.nan)
            slot = np.searchsorted(g, pt + i0 / sr, side='right') - 1
            lvl = env[i0:i1]; ref = np.percentile(lvl, 85)
            v = np.interp(np.arange(len(seg)) / sr, pt, (f > 0).astype(float))
            gate = (0.2 + 0.8 * v) * np.clip((20 * np.log10(lvl / ref + 1e-9) + 26) / 8, 0, 1)
            gate = np.convolve(gate, np.hanning(int(sr * .03)) / np.hanning(int(sr * .03)).sum(), 'same')
            fd = int(.03 * sr); gate[:fd] *= np.linspace(0, 1, fd); gate[-fd:] *= np.linspace(1, 0, fd)
            for voice in plan[k]:
                sh = shifts(midi, slot, voice, chords, scale)
                ok = ~np.isnan(sh)
                takes = ((-7, .014, .85, .25), (8, .027, .25, .85)) if abs(voice) == 3 else ((-4, .020, .75, .5), (5, .033, .5, .75))
                for cents, delay, gl, gr in takes:
                    man = call(snd, 'To Manipulation', 0.01, 80, 500)
                    tier = call('Create PitchTier', 'p', 0, snd.duration)
                    wob = 6 * np.sin(2 * np.pi * 0.37 * pt + cents)
                    for x, hz, s_ in zip(pt[ok], f[ok], sh[ok]):
                        call(tier, 'Add point', x, hz * 2 ** ((s_ + (cents + wob[int(x * 100) % len(wob)]) / 100) / 12))
                    call([tier, man], 'Replace pitch tier')
                    z = call(man, 'Get resynthesis (overlap-add)').values[0]
                    z = np.r_[z, np.zeros(max(0, len(seg) - len(z)))][:len(seg)] * gate
                    p = i0 + int(delay * sr); z = z[:len(y) - p]; lv = 1 if abs(voice) == 3 else .8
                    out[p:p + len(z), 0] += lv * gl * z; out[p:p + len(z), 1] += lv * gr * z
            uniq = {int(s_): int((sh == s_).sum()) for s_ in np.unique(sh[ok])}
            print(f'аккорды {k}-{e - 1}, {i0 / sr:.2f}-{i1 / sr:.2f} с, голоса {plan[k]}, сдвиги последнего (кадров): {uniq}')
        k = e
    pk = abs(out).max(); out *= min(1, 0.7 / pk)
    sf.write(a.o, out, sr, subtype='PCM_24'); print(f'пик {20 * np.log10(abs(out).max()):.1f} dBFS, {len(out) / sr:.2f} с')


def scale_for(scale, chords):
    """Гамма без вводного тона: нота, у которой оба соседних полутона тоже в гамме, живёт только на своём аккорде (соль-диез в E7)."""
    n = Counter(pc for c in {frozenset(c) for c in chords} for pc in c)
    return {p for p in scale if not ({(p - 1) % 12, (p + 1) % 12} <= scale and n[p] < min(n[(p - 1) % 12], n[(p + 1) % 12]))}


if __name__ == '__main__':
    main()
