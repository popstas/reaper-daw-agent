# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa", "numpy", "scipy", "soundfile"]
# ///
"""Аккорды и структура песни из базы chords-data (github popstas/chords-data), разложенные по записи гитары.

  python3 chordsheet.py "Ольга - Дерево"                    показать песню из базы (часть названия, регистр не важен)
  uv run chordsheet.py "Ольга - Дерево" guitar.wav          найти каподастр и время каждого аккорда
  uv run chordsheet.py "..." guitar.wav --piano piano.tsv   ещё и сверить с готовой партией: аккорд и доля

База - https://raw.githubusercontent.com/popstas/chords-data/master/chords.json, копия в ~/.cache/reaper-song/chords.json на сутки.
Сетка тактов не нужна: аккорды ищутся по звуку, переходы - как в базе (чужой переход дороже). Запись может быть в другом
строе - сдвиг (каподастр) подбирается по звуку. Печатает сдвиг, близость (0..1) и ход: время, аккорд, длина.
Сверять с текстом: в базе аккорды часто стоят только над первым куплетом, песню могли сыграть иначе.
"""
import argparse, json, os, re, subprocess, sys, time

URL = 'https://raw.githubusercontent.com/popstas/chords-data/master/chords.json'
CACHE = os.path.expanduser('~/.cache/reaper-song/chords.json')
ROOT = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'H': 11, 'B': 11}
NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'Bb', 'B']
QUAL = [('maj7', (0, 4, 7, 11)), ('maj', (0, 4, 7)), ('dim', (0, 3, 6)), ('sus2', (0, 2, 7)), ('sus4', (0, 5, 7)), ('sus', (0, 5, 7)),
        ('m7', (0, 3, 7, 10)), ('m6', (0, 3, 7, 9)), ('m', (0, 3, 7)), ('7', (0, 4, 7, 10)), ('6', (0, 4, 7, 9)), ('5', (0, 7)), ('', (0, 4, 7))]
CHORD = re.compile(r'([A-H])([#b]?)(maj7?|dim|m(?!aj)|min)?([2-9]|1[13])?(sus[24]?)?(?:\(.*?\))?(?:/[A-H][#b]?)?')


def load(path=CACHE):
    if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 86400:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f'{path}.{os.getpid()}'
        r = subprocess.run(['curl', '-fsSL', '--max-time', '60', '-o', tmp, URL])
        if r.returncode == 0:
            os.replace(tmp, path)
        elif not os.path.exists(path):
            sys.exit('база аккордов не скачалась')
    return json.load(open(path, encoding='utf-8'))


def chord(word, german=True):
    """слово -> (тоника, вид) или None; H - си, B - си (в базе пишут и Hm, и Bm), Bb - си-бемоль"""
    w = re.sub(r'\((?:[IVX]+|#?\d)\)', '', word.strip('.,|[]'))
    m = CHORD.fullmatch(w)
    if not m:
        return None
    root = (ROOT[m[1]] + {'#': 1, 'b': -1}.get(m[2], 0)) % 12
    kind = {'min': 'm', 'maj': ''}.get(m[3] or '', m[3] or '')
    tail = ('sus2' if m[5] == 'sus2' else 'sus4') if m[5] else (m[4] if m[4] in ('5', '6', '7') else '')
    q = tail if tail.startswith('sus') else kind + tail
    return root, q if q in dict(QUAL) else kind


def sheet(text):
    """строки с аккордами -> [[аккорд, ...], ...]"""
    rows = []
    for line in text.replace('\xa0', ' ').split('\n'):
        line = re.sub(r'^\s*"?\[?[А-Яа-яё ]+\d*"?\]?\s*:', '', line)
        words = [w for w in re.sub(r'\(?[xх]\s?\d\)?', ' ', line).replace('-', ' ').split() if w not in '|/']
        got = [chord(w) for w in words]
        if got and all(got):
            rows.append(got)
    return rows


def name(c, shift=0):
    return NAMES[(c[0] + shift) % 12] + c[1]


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    ap.add_argument('song'); ap.add_argument('wav', nargs='?')
    ap.add_argument('--chords', help='свой ход вместо базы: "Dm Am F C G"'); ap.add_argument('--shift', type=int, help='сдвиг в полутонах, если известен')
    ap.add_argument('--piano', help='готовая партия .tsv - сверить'); ap.add_argument('--tsv', help='записать ход: время, аккорд')
    a = ap.parse_args()
    hits = [s for s in load() if all(w in s['title'].lower() for w in a.song.lower().split())]
    if not a.chords:
        if not hits:
            sys.exit(f'в базе нет «{a.song}»')
        if len(hits) > 1:
            sys.exit('в базе несколько, уточнить: ' + ' | '.join(h['title'] for h in hits[:8]))
        print(hits[0]['title'])
    rows = [[chord(w) for w in a.chords.split()]] if a.chords else sheet(hits[0]['text'])
    if not a.wav:
        print(hits[0]['text'] if hits else rows); return
    if not rows:
        sys.exit('в тексте нет строк с аккордами - задать --chords')
    import fit
    fit.run(rows, a, name, dict(QUAL))


if __name__ == '__main__':
    main()
